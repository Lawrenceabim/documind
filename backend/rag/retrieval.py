"""The search interface. Implementations live next to their data store."""

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    position: int
    text: str
    score: float


class Retriever(Protocol):
    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        """Return the best passages in one knowledge base, best first."""
        ...
