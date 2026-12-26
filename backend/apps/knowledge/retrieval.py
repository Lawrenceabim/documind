"""Keyword search on Postgres full-text search. Vector search joins it in Phase 3a."""

import uuid

from django.db import connection

from rag.retrieval import Passage

# plainto_tsquery normalises the words ("refunds" finds "refund") and joins them with
# AND. A question rarely has all its words in one passage, so match any of them and
# let the ranking put passages with more of them first.
_SEARCH = """
    WITH q AS (
        SELECT replace(plainto_tsquery('english', %(query)s)::text, ' & ', ' | ')::tsquery AS query
    )
    SELECT c.id, c.document_id, d.name, c.position, c.text,
           ts_rank(c.search_vector, q.query) AS score
    FROM q, knowledge_chunk c JOIN knowledge_document d ON d.id = c.document_id
    WHERE c.organisation_id = %(org_id)s
      AND c.knowledge_base_id = %(knowledge_base_id)s
      AND c.search_vector @@ q.query
    ORDER BY score DESC, c.document_id, c.position
    LIMIT %(limit)s
"""


class KeywordRetriever:
    """Implements `rag.retrieval.Retriever`. Call it inside the tenant's context."""

    def search(
        self, *, org_id: uuid.UUID, knowledge_base_id: uuid.UUID, query: str, limit: int
    ) -> list[Passage]:
        with connection.cursor() as cursor:
            cursor.execute(
                _SEARCH,
                {
                    "query": query,
                    "org_id": org_id,
                    "knowledge_base_id": knowledge_base_id,
                    "limit": limit,
                },
            )
            return [Passage(*row) for row in cursor.fetchall()]
