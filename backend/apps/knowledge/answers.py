"""Connects search and the language model to `rag.answering`."""

from collections.abc import Sequence
from functools import lru_cache
from typing import Any

from django.conf import settings

import rag.answering
from rag.chat import OpenAiCompatibleModel
from rag.retrieval import Passage

from .languages import LANGUAGES
from .models import KnowledgeBase
from .retrieval import HybridRetriever

# More passages find more answers, but a CPU reads only about 80 tokens a second and
# a passage has up to 150.
PASSAGES = 8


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


def answer_question(
    question: str, passages: Sequence[Passage], language: str | None = None
) -> dict[str, Any]:
    """Slow, so call this outside a transaction. Raises ModelUnavailable.

    `language` is a code from LANGUAGES. None means the language of the question.
    """
    model = get_chat_model()
    answer = rag.answering.answer_question(
        question, passages, model, LANGUAGES[language].english_name if language else None
    )
    reason = answer.no_answer_reason
    return {
        "answered": reason is None,
        "answer": LANGUAGES[language or "en"].message(reason) if reason else answer.text,
        "citations": answer.citations,
        "no_answer_reason": reason,
        "model": model.name,
    }
