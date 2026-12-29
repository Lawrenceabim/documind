"""Keyword search, semantic search, and both combined, on Postgres.

Each class implements `rag.retrieval.Retriever`. Call them inside the tenant's context.
"""

import uuid
from dataclasses import replace
from typing import Any

from django.db import connection

from rag.retrieval import Passage, Retriever, fuse

from .embedder import get_embedder
from .keywords import ANY_LANGUAGE, CONFIGS

# plainto_tsquery normalises the words ("refunds" finds "refund") and joins them with
# AND. A question rarely has all its words in one passage, so match any of them.
#
# The words are normalised once per language, and each passage is compared with the version
# for its own language. So nobody has to say which language a question is in, and one
# knowledge base can hold documents in several.
#
# A word counts for more the fewer passages in that language have it: in an insurance
# policy, "insurance" says little about where the answer is, and "duration" says a lot. The
# weight is the one that BM25 uses. ts_rank alone treats all words the same.
_KEYWORD_SEARCH = """
    WITH passage AS (
        SELECT c.id, c.search_config AS config, c.search_vector FROM knowledge_chunk c
        WHERE c.organisation_id = %(org_id)s
          AND c.knowledge_base_id = %(knowledge_base_id)s
    ), term AS (
        SELECT DISTINCT config, word::tsquery AS query
        FROM unnest(%(configs)s::regconfig[]) AS config,
             regexp_split_to_table(plainto_tsquery(config, %(query)s)::text, ' & ') AS word
        WHERE word <> ''
    ), match AS (
        SELECT p.id, config, t.query, ts_rank(p.search_vector, t.query) AS rank,
               count(*) OVER (PARTITION BY config, t.query) AS found
        FROM term t JOIN passage p USING (config)
        WHERE p.search_vector @@ t.query
    ), size AS (
        SELECT config, count(*) AS total FROM passage GROUP BY config
    ), scored AS (
        -- Always added up in the same order, or rounding would separate equal passages.
        SELECT id, sum(rank * ln(1 + (total - found + 0.5) / (found + 0.5)) ORDER BY query) AS score
        FROM match JOIN size USING (config)
        GROUP BY id
    )
    SELECT c.id, c.document_id, d.name, c.position, c.text,
           c.section_path, c.page_start, c.page_end, scored.score, c.context
    FROM scored
    JOIN knowledge_chunk c ON c.id = scored.id
    JOIN knowledge_document d ON d.id = c.document_id
    ORDER BY score DESC, c.document_id, c.position
    LIMIT %(limit)s
"""

# <=> is cosine distance: 0 for the same meaning, 1 for unrelated.
_SEMANTIC_SEARCH = """
    SELECT c.id, c.document_id, d.name, c.position, c.text,
           c.section_path, c.page_start, c.page_end,
           1 - (c.embedding <=> %(embedding)s::halfvec) AS score, c.context
    FROM knowledge_chunk c JOIN knowledge_document d ON d.id = c.document_id
    WHERE c.organisation_id = %(org_id)s
      AND c.knowledge_base_id = %(knowledge_base_id)s
      AND c.embedding <=> %(embedding)s::halfvec <= %(max_distance)s
    ORDER BY score DESC, c.document_id, c.position
    LIMIT %(limit)s
"""

# Every passage is at some distance from every question, so without a cut-off a
# search for nonsense would return the whole knowledge base. Unrelated questions scored up
# to 0.27 and most of them below 0.2. The best right passage scored above 0.2 for all 152
# test questions, sometimes only just, so a higher cut-off would lose answers.
MIN_SIMILARITY = 0.2

_SEARCH_CONFIGS = sorted({*CONFIGS.values(), ANY_LANGUAGE})

# How much a rank in the keyword list counts, compared with one in the semantic list. Low,
# because keyword search also matches unimportant words. So it decides between passages that
# are about equally close in meaning, and finds exact words when nothing is close.
KEYWORD_WEIGHT = 0.1

# How many passages each search contributes before they are combined. At least as many as
# the API can return.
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
                "configs": _SEARCH_CONFIGS,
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
        embedding = get_embedder().embed_question(query)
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
    """Runs both searches and merges their rankings.

    The best match by keywords always gets a place, the last one if it earns none. Search by
    meaning can miss a form with many short facts, because one vector stands for all of them.
    """

    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        embedding = get_embedder().embed_question(query)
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
            "configs": _SEARCH_CONFIGS,
            "embedding": str(embedding),
            "max_distance": 1 - MIN_SIMILARITY,
            "org_id": org_id,
            "knowledge_base_id": knowledge_base_id,
            "limit": CANDIDATES,  # not `limit`, or a longer list would have another order
        }
        rankings: dict[str, list[Passage]] = {"semantic": [], "keyword": []}
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            for ranking, *row in cursor.fetchall():
                rankings[ranking].append(Passage(*row))
        merged = fuse(
            [(1, rankings["semantic"]), (KEYWORD_WEIGHT, rankings["keyword"])], limit=2 * CANDIDATES
        )
        best = merged[:limit]
        if limit > 1 and rankings["keyword"]:
            exact = rankings["keyword"][0].chunk_id
            best[-1:] = [p for p in merged[limit - 1 :] if p.chunk_id == exact] or best[-1:]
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
