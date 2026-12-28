"""The search interface. Implementations live next to their data store."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    position: int
    text: str
    section_path: list[str]
    page_start: int | None
    page_end: int | None
    score: float
    context: str = ""  # headings, and what the page's header and footer say
    # Place in the list of each search, counted from 1. Only hybrid search fills these in,
    # and None means that this search did not find the passage.
    semantic_rank: int | None = None
    keyword_rank: int | None = None


# How fast points drop with rank in `fuse`. 60 is the value from the original paper.
RRF_K = 60


class Retriever(Protocol):
    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        """Return the best passages in one knowledge base, best first."""
        ...


def fuse(
    rankings: Sequence[tuple[float, Sequence[Passage]]], *, limit: int, k: int = RRF_K
) -> list[Passage]:
    """Merge ranked lists with Reciprocal Rank Fusion. Each list comes with its weight.

    A passage earns weight / (k + rank) from each list it is in. Only ranks count,
    because keyword and vector scores are on different scales. On a tie, the
    earlier list wins.
    """
    scores: defaultdict[uuid.UUID, float] = defaultdict(float)
    passages: dict[uuid.UUID, Passage] = {}
    for weight, ranking in rankings:
        for rank, passage in enumerate(ranking, start=1):
            scores[passage.chunk_id] += weight / (k + rank)
            passages.setdefault(passage.chunk_id, passage)
    best = sorted(passages.values(), key=lambda p: scores[p.chunk_id], reverse=True)
    return [replace(p, score=scores[p.chunk_id]) for p in best[:limit]]
