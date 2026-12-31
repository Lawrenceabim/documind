<img src="frontend/public/icon.svg" alt="" width="72" height="72">

# DocuMind

**An API-first RAG platform whose retrieval quality is measured, not claimed, and whose tenant isolation is enforced in the database and proven by tests.**

**[Try the live demo](https://documind-jade-seven.vercel.app/)**. No account needed. With a free account you can also try it with your own document. The demo answers questions about eight public documents, such as the GDPR, the NIS2 Directive and the AI Act.

[![The landing page: a laser reads the pages of the GDPR and lifts out the quote that answers the question](docs/images/landing.png)](https://documind-jade-seven.vercel.app/)

DocuMind ingests PDF, DOCX, TXT and Markdown documents into knowledge bases, retrieves relevant passages with hybrid (semantic + keyword) search, and answers questions with verifiable, page-level citations. It says so when the documents do not contain the answer. Follow-up questions work too: DocuMind [remembers the conversation, but only trusts the documents](docs/adr/0020-follow-up-questions.md).

> Status: **Phase 3c, website and public demo.** Upload a PDF, Word, Markdown or text file, search it by meaning and by keyword, and ask questions about it. Each sentence of an answer comes with an exact quote from the documents, which code checks before anyone sees it. If the documents do not contain the answer, DocuMind says so. When you [run it yourself](docs/development.md), the models run locally, so documents stay on your machine. The public demo uses a [hosted model](docs/adr/0017-hosting-the-demo.md) instead. Programs can use the API with [their own keys](docs/api-keys.md), and usage limits stop any one caller from overloading it. Organisations are isolated from each other in the database. [Search](#search-quality-so-far) and [answers](docs/adr/0010-answers-with-checked-citations.md#how-the-model-was-chosen) are measured on test questions. See the [roadmap](#roadmap).

## Why another RAG project?

"Chat with your PDF" is a solved demo. DocuMind focuses on the parts most RAG apps hand-wave:

- **Retrieval you can measure.** A built-in evaluation harness reports Precision@K, Recall@K, MRR and nDCG for each retrieval configuration. CI will fail on regressions once that check is added.
- **Citations you can verify.** The model has to quote the words that support each statement. Code looks the quote up in the passage, and an answer with a quote that is not there is thrown away, not shown.
- **Isolation you can prove.** Organisations are isolated by Postgres row-level security underneath the application checks, and a dedicated leak-test suite runs on every pull request.
- **Honest about prompt injection.** Retrieved text is treated as untrusted data, and the answer path has no tools or side effects, so a successful injection has little to gain.

## Search quality so far

Average nDCG@10 of the default search. 1 is perfect.

| Questions / documents | Score |
| --- | --- |
| 63 English / English (GDPR, NIS2, two NIST publications) | 0.778 |
| 53 German / German (GDPR, NIS2) | 0.667 |
| 36 German / English | 0.816 |

Documents and questions can be in different languages, also within one knowledge base. German and English are measured. The embedding model was trained on more than 100 languages, but the others are untested here.

Answers follow the language of the question, or one that the reader picks: English, German, Portuguese, French, Spanish, Italian or Dutch ([how they were tested](docs/evaluation.md#answers-in-a-chosen-language)).

Combining keyword and semantic search does not beat semantic search alone yet. [Full results, method and limits](docs/evaluation.md), and [how the model was chosen](docs/adr/0013-search-in-many-languages.md).

## Architecture

A modular Django monolith with a Celery worker, one Postgres database doing relational, vector (pgvector) and full-text work, Redis as broker and cache, and files on a shared volume that can move to S3-compatible object storage ([why](docs/adr/0005-file-storage.md)).

```
React website / external apps / eval runner
                 │  HTTPS (REST)
                 ▼
     Django + DRF API ──jobs──▶ Celery worker ──▶ models (local or hosted)
                 │                    │
                 ▼                    ▼
      Postgres + pgvector      Redis · file storage
      (row-level security)
```

The [website](docs/adr/0012-website.md) lets people sign in, upload documents, search them and ask questions. It also shows how good the search is, and manages API keys. It uses the same public API as any other program.

![An answer in the demo, with the steps that led to it and the quote marked in its source](docs/images/answer.png)

![Search results with their document, page, section and score](docs/images/search.png)

![Search quality scores of six configurations](docs/images/search-quality.png)

The pictures show the public demo.

The reasoning behind each major choice is recorded in [docs/adr](docs/adr/).

## Roadmap

| Phase | Weeks | Outcome |
| --- | --- | --- |
| 1. Discovery | 0 | Requirements, MVP scope, architecture decisions |
| 2. Walking skeleton | 1 to 2 | Docker Compose stack, CI, row-level security, a TXT file searchable end to end |
| 3a. Retrieval core | 3 to 5 | Parsers, two chunkers, hybrid search with RRF, baseline retrieval metrics |
| 3b. Grounded answers | 6 to 8 | Validated citations, abstention, API keys, OpenAPI docs |
| 3c. UI and demo | 9 to 10 | Website and a public demo. **MVP gate.** |
| 4. Quality depth | 11 to 16 | Reranking, faithfulness evaluation, config comparison, injection eval |
| 5. Enterprise features | 17 to 22 | Document-level ACLs with leak tests, audit log, webhooks |
| 6. Integration | 23+ | EvalForge integration, generated SDKs |

## Licence

[MIT](LICENSE). The test documents in `backend/evaluation/corpus`, `corpus-de` and `corpus-demo` have [their own terms](backend/evaluation/corpus-sources.md), and so does the embedding model, which is downloaded and not part of this repository ([Gemma terms](https://ai.google.dev/gemma/terms)).
