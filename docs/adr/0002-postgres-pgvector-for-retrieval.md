# ADR 0002: Postgres with pgvector and full-text search for retrieval

- Status: Accepted
- Date: 2026-12-11

## Context

DocuMind needs dense vector search, keyword search, metadata filtering (organisation, knowledge base, document), and atomic replacement of a document's chunks when it is re-indexed. The MVP target is up to about one million chunks. Tenant isolation is a primary requirement (see ADR 0004).

## Options

| Option | For | Against |
| --- | --- | --- |
| Postgres + pgvector + built-in full-text search | One database; vectors, text and metadata in the same rows and transactions; row-level security covers vectors too; pgvector 0.8 iterative index scans address over-filtering on filtered queries | Hybrid fusion must be written by hand; true BM25 needs an extension; less headroom at hundreds of millions of vectors |
| Dedicated vector DB (Qdrant, Weaviate, Milvus) | Excellent filtered ANN search and built-in hybrid search; scales further | Second stateful service to run, back up and secure; isolation enforced only in application code; two-system consistency on re-index |
| Managed vector service (Pinecone, turbopuffer) | No operations | External dependency and cost; namespaces enforced only in application code |

## Decision

Use **Postgres with pgvector (HNSW indexes) and Postgres full-text search (`tsvector`)**, fused with **Reciprocal Rank Fusion** in our own code. All retrieval goes through a `Retriever` protocol so the store can be swapped.

## Consequences

- One database to operate, back up and secure.
- Re-indexing a document is a single transaction: old chunks never mix with new ones in results.
- Writing fusion ourselves is extra work, but it is also code we want to own and measure.
- Keyword ranking uses `ts_rank_cd`, not BM25. A BM25 extension (for example ParadeDB `pg_search`) is a candidate experiment in Phase 4, adopted only if the evaluation harness shows a gain.

## Implementation notes (2026-12-26)

- Keyword search came first, as part of the walking skeleton. Vector search and Reciprocal Rank Fusion followed the same day.
- **No GIN index on the `tsvector` column.** Under row-level security, Postgres applies the policy before any operator not marked leakproof, and full-text matching is not. With 100,000 chunks in two organisations, the table owner's query used a GIN index and the app role's did not. Search therefore narrows to the organisation first and checks each of its chunks: 26 ms for 50,000 short chunks on a development machine. Large tenants will need this revisited.
- A query matches passages containing **any** of its words, because a question rarely has all its words in one passage. Ranking uses `ts_rank` instead of `ts_rank_cd`: with any-word matching, `ts_rank_cd` rewards repeating one word over covering several. The evaluation harness should confirm or overturn this.
- The text search configuration is English. Since [ADR 0013](0013-search-in-many-languages.md) it follows the language of each document.
- **No HNSW index yet.** Search compares the question with every passage in the organisation, which is exact. With 100,000 random vectors in two organisations, that took 72 ms for one organisation's 50,000 on a development machine. An HNSW index did work under row-level security, but only brought it to 28 to 51 ms, gives approximate results and slows down indexing. Add one when an organisation outgrows the exact search.

## Revisit when

The corpus approaches roughly 5 to 10 million vectors, or filtered-query p95 latency exceeds the non-functional target despite tuning.
