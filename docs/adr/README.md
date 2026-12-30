# Architecture decision records

Each ADR records one significant decision: the context, the options considered, what was chosen, and what it costs. ADRs are not rewritten when a decision changes; a new ADR supersedes the old one.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-django-drf-modular-monolith.md) | Django + DRF modular monolith with a Celery worker | Accepted |
| [0002](0002-postgres-pgvector-for-retrieval.md) | Postgres with pgvector and full-text search for retrieval | Accepted |
| [0003](0003-own-the-rag-loop.md) | Implement retrieval and answering in our own code, not a RAG framework | Accepted |
| [0004](0004-tenancy-and-row-level-security.md) | Shared-schema tenancy enforced by Postgres row-level security | Accepted |
| [0005](0005-file-storage.md) | Store uploads on a shared volume, behind Django's storage interface | Accepted |
| [0006](0006-local-embedding-model.md) | Embed text with a small local model | Accepted, model replaced by 0013 |
| [0007](0007-parsing-untrusted-files.md) | Parse uploads with memory-safe libraries in a separate, limited process | Accepted |
| [0008](0008-duplicates-and-versions.md) | Find duplicates by file hash, and update documents through explicit versions | Accepted |
| [0009](0009-retrieval-evaluation.md) | Judge search by quotes from the documents, inside the real database | Accepted |
| [0010](0010-answers-with-checked-citations.md) | Answer with a small local model, and check every quote in code | Accepted |
| [0011](0011-api-keys-and-usage-limits.md) | Hashed, scoped API keys, and usage limits counted in Redis | Accepted |
| [0012](0012-website.md) | A React site on the same address as the API, signed in with a session cookie | Accepted |
| [0013](0013-search-in-many-languages.md) | A multilingual embedding model, and keyword rules by detected language | Accepted |
| [0014](0014-passages-that-know-their-document.md) | Give each passage its context, and always keep the best keyword match | Accepted |
| [0015](0015-forgotten-passwords.md) | Reset a forgotten password with a link by email | Accepted |
| [0016](0016-public-demo.md) | Strangers share one account that can only read | Accepted |
| [0017](0017-hosting-the-demo.md) | Host the demo on Vercel with the same Docker image, and keep the owner's password off it | Accepted |
| [0018](0018-questions-that-name-a-document.md) | Search a document on its own when the question names it | Accepted |
| [0019](0019-sign-up.md) | Let visitors sign up with a confirmed email, and delete accounts after seven days | Accepted |
| [0020](0020-follow-up-questions.md) | Turn a follow-up into a full question, and forget the rest | Accepted |

Template: Context · Options · Decision · Consequences · Revisit when.
