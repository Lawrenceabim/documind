import json
import re
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from statistics import median
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.knowledge.answers import (
    answer_question,
    find_passages,
    full_question,
    get_chat_model,
)
from apps.knowledge.evaluation import build_index, store_index
from apps.knowledge.languages import LANGUAGES
from apps.knowledge.models import KnowledgeBase
from apps.tenancy.context import tenant_context
from rag.answering import ModelUnavailable, NoAnswerReason
from rag.chunking import ParagraphChunker
from rag.follow_up import Turn
from rag.parsing.sandbox import parse_isolated
from rag.retrieval import Passage

_BASE = Path(settings.BASE_DIR)


class Command(BaseCommand):
    help = (
        "Ask the language model questions that the test documents do and do not answer. "
        "Stored documents are neither used nor changed."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--questions", type=Path, default=_BASE / "evaluation" / "answer-questions.json"
        )
        parser.add_argument("--set", help="Only run the set with this name.")
        parser.add_argument(
            "--language",
            choices=LANGUAGES,
            help="Ask for answers in this language.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        sets = json.loads(options["questions"].read_text(encoding="utf-8"))["sets"]
        sets = [s for s in sets if options["set"] in (None, s["name"])]
        if not sets:
            raise CommandError(f"There is no set named {options['set']}.")
        self.stdout.write(f"Model: {get_chat_model().name}")
        try:
            tables = [self._run(s, options["language"]) for s in sets]
        except ModelUnavailable as error:
            raise CommandError(str(error)) from error
        for table in tables:
            self.stdout.write(table)

    def _run(self, question_set: dict[str, Any], language: str | None) -> str:
        questions = question_set["questions"]
        asked = [
            full_question(q["question"], [Turn(**turn) for turn in q.get("earlier", [])])
            for q in questions
        ]
        found = _search(_BASE / question_set["corpus"], asked)
        outcomes: Counter[str] = Counter()
        seconds = []
        for question, full, passages in zip(questions, asked, found, strict=True):
            started = time.perf_counter()
            answer = answer_question(full, passages, language)
            seconds.append(time.perf_counter() - started)
            outcome = judge(question["expect"], answer)
            outcomes[outcome] += 1
            self.stdout.write(f"\n{outcome.upper()}: {question['question']}")
            if full != question["question"]:
                self.stdout.write(f"  Understood as: {full}")
            self.stdout.write(f"  {answer['answer']}")
            for citation in answer["citations"]:
                self.stdout.write(f'  [{citation.number}] "{citation.quote}"')

        answerable = sum(1 for q in questions if q["expect"])
        return (
            f"\n{question_set['name']}\n"
            f"  {answerable} questions with an answer: {outcomes['right']} right, "
            f"{outcomes['wrong']} wrong, {outcomes['missed']} not answered\n"
            f"  {len(questions) - answerable} without: {outcomes['refused']} refused, "
            f"{outcomes['invented']} answered anyway\n"
            f"  {outcomes['rejected']} thrown away because a quote was not in the document\n"
            f"  Median time {median(seconds):.0f} s, longest {max(seconds):.0f} s"
        )


def judge(expect: Sequence[str] | None, answer: dict[str, Any]) -> str:
    """Compare with patterns that a right answer has to contain. None means no answer exists.

    Patterns are a rough check, so read the printed answers as well.
    """
    if answer["no_answer_reason"] == NoAnswerReason.FAILED_CHECKS:
        return "rejected"
    if expect is None:
        return "invented" if answer["answered"] else "refused"
    if not answer["answered"]:
        return "missed"
    text = answer["answer"]
    return "right" if all(re.search(p, text, re.IGNORECASE) for p in expect) else "wrong"


def _search(corpus: Path, questions: Sequence[str]) -> list[list[Passage]]:
    """Index the documents in a temporary organisation, search them, and undo it all."""
    documents = {
        path.name: parse_isolated(path.name, path.read_bytes())
        for path in sorted(corpus.iterdir())
        if path.is_file()
    }
    index = build_index(documents, ParagraphChunker())
    with transaction.atomic():
        org_id, knowledge_base_id = uuid.uuid4(), uuid.uuid4()
        with tenant_context(org_id):
            store_index(index, org_id, knowledge_base_id)
            knowledge_base = KnowledgeBase.objects.get(pk=knowledge_base_id)
            found = [find_passages(knowledge_base, question) for question in questions]
        transaction.set_rollback(True)
    return found
