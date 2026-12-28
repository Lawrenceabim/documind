# DocuMind

**An API-first RAG platform whose retrieval quality is measured, not claimed, and whose tenant isolation is enforced in the database and proven by tests.**

DocuMind ingests PDF, DOCX, TXT and Markdown documents into knowledge bases, retrieves relevant passages with hybrid (semantic + keyword) search, and answers questions with verifiable, page-level citations. It says so when the documents do not contain the answer.

> Status: **Phase 3a, retrieval core.** Upload a PDF, Word, Markdown or text file to a knowledge base and search it by meaning and by keyword. Results say which page and section they came from. Organisations are isolated from each other in the database. The embedding model runs locally, so documents stay on your machine. Uploading the same file twice changes nothing, and a changed file replaces the old one without a gap in search. Programs can use the API with [their own keys](docs/api-keys.md), and usage limits stop any one caller from overloading it. Search quality is [measured](#search-quality-so-far) on 63 test questions. Choosing the way of splitting text per knowledge base comes next. See the [roadmap](#roadmap) and [how to run it](docs/development.md).

## Why another RAG project?

"Chat with your PDF" is a solved demo. DocuMind focuses on the parts most RAG apps hand-wave:

- **Retrieval you can measure.** A built-in evaluation harness reports Precision@K, Recall@K, MRR and nDCG for each retrieval configuration. CI will fail on regressions once that check is added.
- **Citations you can verify.** Every citation must point to a passage the model was actually given; invalid citations are rejected, not rendered.
- **Isolation you can prove.** Organisations are isolated by Postgres row-level security underneath the application checks, and a dedicated leak-test suite runs on every pull request.
- **Honest about prompt injection.** Retrieved text is treated as untrusted data, and the answer path has no tools or side effects, so a successful injection has little to gain.

## Search quality so far

Average nDCG@10 on 63 questions about the GDPR, NIS2 and two NIST publications. 1 is perfect.

| Text split by | Hybrid | Semantic | Keyword |
| --- | --- | --- | --- |
| Paragraph (the default) | 0.602 | 0.599 | 0.465 |
| Fixed window of 254 tokens | 0.630 | 0.665 | 0.501 |

Hybrid search does not beat semantic search yet. It helps when a question names an article or identifier, and hurts when a question uses everyday words. An AI wrote the questions and no person has checked them yet. [Full results, method and limits](docs/evaluation.md).

## Planned architecture

A modular Django monolith with a Celery worker, one Postgres database doing relational, vector (pgvector) and full-text work, Redis as broker and cache, and files on a shared volume that can move to S3-compatible object storage ([why](docs/adr/0005-file-storage.md)).

```
React website / external apps / eval runner
                 │  HTTPS (REST, SSE)
                 ▼
     Django + DRF API ──jobs──▶ Celery worker ──▶ model APIs
                 │                    │
                 ▼                    ▼
      Postgres + pgvector      Redis · file storage
      (row-level security)
```

The [website](docs/adr/0012-website.md) lets people sign in, upload documents, search them and ask questions. It uses the same public API as any other program.

The reasoning behind each major choice is recorded in [docs/adr](docs/adr/).

## Roadmap

| Phase | Weeks | Outcome |
| --- | --- | --- |
| 1. Discovery | 0 | Requirements, MVP scope, architecture decisions |
| 2. Walking skeleton | 1 to 2 | Docker Compose stack, CI, row-level security, a TXT file searchable end to end |
| 3a. Retrieval core | 3 to 5 | Parsers, two chunkers, hybrid search with RRF, baseline retrieval metrics |
| 3b. Grounded answers | 6 to 8 | Validated citations, abstention, API keys, OpenAPI docs |
| 3c. UI and demo | 9 to 10 | Three-screen UI and a public demo. **MVP gate.** |
| 4. Quality depth | 11 to 16 | Reranking, faithfulness evaluation, config comparison, injection eval |
| 5. Enterprise features | 17 to 22 | Document-level ACLs with leak tests, audit log, webhooks |
| 6. Integration | 23+ | EvalForge integration, generated SDKs |

## Licence

[MIT](LICENSE). The test documents in `backend/evaluation/corpus` have [their own terms](backend/evaluation/corpus-sources.md).
