"""Connects search and the language model to `rag.answering`."""

from collections.abc import Sequence
from functools import lru_cache
from typing import Any

from django.conf import settings

import rag.answering
from rag.answering import NoAnswerReason
from rag.chat import OpenAiCompatibleModel
from rag.retrieval import Passage

from .models import KnowledgeBase
from .retrieval import HybridRetriever

# More passages find more answers, but a CPU reads only about 80 tokens a second and
# a passage has up to 150.
PASSAGES = 8

_MESSAGES = {
    NoAnswerReason.NOTHING_FOUND: "I don't know. Nothing in these documents matches the question.",
    NoAnswerReason.NOT_IN_PASSAGES: "I don't know. I could not find the answer in these documents.",
    NoAnswerReason.FAILED_CHECKS: (
        "I don't know. I found something, but could not prove it with a quote from the documents. "
        "Try asking in other words."
    ),
}


@lru_cache(maxsize=1)
def get_chat_model() -> OpenAiCompatibleModel:
    return OpenAiCompatibleModel(
        base_url=settings.LLM_BASE_URL,
        name=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        max_tokens=settings.LLM_MAX_TOKENS,
        reasoning_effort=settings.LLM_REASONING_EFFORT,
    )


def find_passages(knowledge_base: KnowledgeBase, question: str) -> list[Passage]:
    """What the model gets to read. Call this inside the tenant's context."""
    return HybridRetriever().search(
        org_id=knowledge_base.organisation_id,
        knowledge_base_id=knowledge_base.id,
        query=question,
        limit=PASSAGES,
    )


def answer_question(question: str, passages: Sequence[Passage]) -> dict[str, Any]:
    """Slow, so call this outside a transaction. Raises ModelUnavailable."""
    model = get_chat_model()
    answer = rag.answering.answer_question(question, passages, model)
    reason = answer.no_answer_reason
    return {
        "answered": reason is None,
        "answer": _MESSAGES[reason] if reason else answer.text,
        "citations": answer.citations,
        "no_answer_reason": reason,
        "model": model.name,
    }
