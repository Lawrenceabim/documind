"""Keyword search, semantic search, and both combined, on Postgres.

Each class implements `rag.retrieval.Retriever`. Call them inside the tenant's context.
"""

import uuid
from dataclasses import replace
from typing import Any

from django.db import connection

from rag.retrieval import Passage, Retriever, fuse

from .embedder import get_embedder

# plainto_tsquery normalises the words ("refunds" finds "refund") and joins them with
# AND. A question rarely has all its words in one passage, so match any of them and
# let the ranking put passages with more of them first.
_KEYWORD_SEARCH = """
    WITH q AS (
        SELECT replace(plainto_tsquery('english', %(query)s)::text, ' & ', ' | ')::tsquery AS query
    )
    SELECT c.id, c.document_id, d.name, c.position, c.text,
           c.section_path, c.page_start, c.page_end,
           ts_rank(c.search_vector, q.query) AS score
    FROM q, knowledge_chunk c JOIN knowledge_document d ON d.id = c.document_id
    WHERE c.organisation_id = %(org_id)s
      AND c.knowledge_base_id = %(knowledge_base_id)s
      AND c.search_vector @@ q.query
    ORDER BY score DESC, c.document_id, c.position
    LIMIT %(limit)s
"""

# <=> is cosine distance: 0 for the same meaning, 1 for unrelated.
_SEMANTIC_SEARCH = """
    SELECT c.id, c.document_id, d.name, c.position, c.text,
           c.section_path, c.page_start, c.page_end,
           1 - (c.embedding <=> %(embedding)s::vector) AS score
    FROM knowledge_chunk c JOIN knowledge_document d ON d.id = c.document_id
    WHERE c.organisation_id = %(org_id)s
      AND c.knowledge_base_id = %(knowledge_base_id)s
      AND c.embedding <=> %(embedding)s::vector <= %(max_distance)s
    ORDER BY score DESC, c.document_id, c.position
    LIMIT %(limit)s
"""

# Every passage is at some distance from every question, so without a cut-off a
# search for nonsense would return the whole knowledge base. On a sample handbook,
# unrelated questions scored up to 0.11 and most related ones 0.2 to 0.5.
MIN_SIMILARITY = 0.15

# How many passages each search contributes before they are combined.
CANDIDATES = 50


def _run(sql: str, params: dict[str, Any]) -> list[Passage]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [Passage(*row) for row in cursor.fetchall()]


class KeywordRetriever:
    """Finds passages that share words with the query."""

    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        return _run(
            _KEYWORD_SEARCH,
            {
                "query": query,
                "org_id": org_id,
                "knowledge_base_id": knowledge_base_id,
                "limit": limit,
            },
        )


class SemanticRetriever:
    """Finds passages that mean something similar, even with no words in common."""

    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        [embedding] = get_embedder().embed([query])
        return _run(
            _SEMANTIC_SEARCH,
            {
                "embedding": str(embedding),
                "max_distance": 1 - MIN_SIMILARITY,
                "org_id": org_id,
                "knowledge_base_id": knowledge_base_id,
                "limit": limit,
            },
        )


class HybridRetriever:
    """Runs both searches and merges their rankings."""

    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        [embedding] = get_embedder().embed([query])
        # One statement, so both searches see the same moment. As two, a document
        # updated in between would give old passages from one and new from the other.
        sql = f"""
            SELECT 'semantic' AS ranking, s.* FROM ({_SEMANTIC_SEARCH}) s
            UNION ALL
            SELECT 'keyword' AS ranking, k.* FROM ({_KEYWORD_SEARCH}) k
            ORDER BY score DESC, document_id, position
        """  # noqa: S608 - built from constants
        params: dict[str, Any] = {
            "query": query,
            "embedding": str(embedding),
            "max_distance": 1 - MIN_SIMILARITY,
            "org_id": org_id,
            "knowledge_base_id": knowledge_base_id,
            "limit": max(limit, CANDIDATES),
        }
        rankings: dict[str, list[Passage]] = {"semantic": [], "keyword": []}
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            for ranking, *row in cursor.fetchall():
                rankings[ranking].append(Passage(*row))
        best = fuse([rankings["semantic"], rankings["keyword"]], limit=limit)
        ranks = {
            name: {passage.chunk_id: rank for rank, passage in enumerate(ranking, start=1)}
            for name, ranking in rankings.items()
        }
        return [
            replace(
                passage,
                semantic_rank=ranks["semantic"].get(passage.chunk_id),
                keyword_rank=ranks["keyword"].get(passage.chunk_id),
            )
            for passage in best
        ]


RETRIEVERS: dict[str, type[Retriever]] = {
    "hybrid": HybridRetriever,
    "semantic": SemanticRetriever,
    "keyword": KeywordRetriever,
}
