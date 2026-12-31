# Local development

## Prerequisites

- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) if you want to run tools outside Docker

## Start the stack

```bash
cp .env.example .env          # Windows: copy .env.example .env
docker compose up --build
```

The first run downloads the images and the embedding model, and takes a few minutes. The embedding model is about 220 MB. The language model for answers (2.7 GB) downloads in the background after that. The app is ready when the log shows `Uvicorn running on http://0.0.0.0:8000`. The `migrate` container exiting with code 0 is expected: it prepares the database once and stops.

| Service | URL |
| --- | --- |
| Website | http://localhost:3000/ |
| API liveness | http://localhost:8000/api/v1/health/live/ |
| API readiness (checks Postgres and Redis) | http://localhost:8000/api/v1/health/ready/ |
| Interactive API docs | http://localhost:8000/api/docs/ |
| Admin (user accounts) | http://localhost:8000/admin/ |
| Test inbox (emails that DocuMind sends) | http://localhost:8025/ |

Create an account in a second terminal:

```bash
docker compose exec api python manage.py createsuperuser
```

Sign in with it at http://localhost:3000/. The site asks for an organisation and a knowledge base first, then you can upload documents, search them and ask questions.

To try the API directly, stay signed in and use "Try it out" in the interactive docs:

1. `POST /organisations/` and copy the `id` from the response. This is the `org_id`.
2. `POST .../knowledge-bases/` with that `org_id`. The `id` in the response is the `kb_id`.
3. `POST .../documents/` with both ids and a `.pdf`, `.docx`, `.md` or `.txt` file of up to 25 MB. There are small samples in `backend/tests/data/`.
4. `GET .../search/` with both ids and a question in `q`. It searches by meaning and by keyword. Set `mode` to `semantic` or `keyword` to see one of them alone. Each result has a `section_path`, and for PDF files a `page_start` and `page_end`.
5. `POST .../answers/` with both ids and `{"question": "How many days of holiday do I get?"}`. Each `[1]` in the answer belongs to the citation with that number, which has the exact quote and its passage. If the documents do not contain the answer, `answered` is false. Expect 10 to 60 seconds. For a follow-up such as "And how many can I carry over?", add `earlier` with the last questions and answers ([ADR 0020](adr/0020-follow-up-questions.md)).

Uploading the same file again returns the existing document (200 instead of 201). To replace a document with a changed file, use `POST .../documents/{document_id}/versions/`. Search uses the old version until the new one is ready. While `searchable_version` is lower than `version`, the newest upload is still being indexed or has failed ([ADR 0008](adr/0008-duplicates-and-versions.md)).

To call the API from a script instead, create an API key ([guide](api-keys.md)).

Indexing runs in the worker, one document at a time. A few pages take a second or two, and a hundred pages about a minute. If search finds nothing, check the document's `status` with `GET .../documents/`. A `failed` document says why in `error`.

If `answers/` returns 503, the language model is still downloading or loading. `docker compose logs llm-download llm` shows how far it is. A download that broke off continues when you start the stack again.

If a page does not open, look at `docker compose ps --all` and `docker compose logs migrate api`. If your database is older than the custom user model, migrations stop with `InconsistentMigrationHistory`. Reset it with `docker compose down --volumes`, which deletes your local data.

Each file is parsed in a separate process with limits on memory and time ([ADR 0007](adr/0007-parsing-untrusted-files.md)). This needs Linux or macOS, so on Windows run the worker and the tests in Docker or WSL.

Uploaded files live in the `files` Docker volume ([ADR 0005](adr/0005-file-storage.md)). `docker compose down --volumes` deletes them along with the database.

When parsing, chunking or the embedding model changes, raise `INDEX_VERSION` in `apps/knowledge/services.py`. The `migrate` step then queues every older document for indexing again. A document that cannot be read again keeps its old passages.

The worker does not reload code by itself. After changing a task, or anything it imports, run `docker compose restart worker`.

## Forgotten passwords

"Forgot your password?" on the sign-in page emails a link ([ADR 0015](adr/0015-forgotten-passwords.md)). Until you set up real email, every email arrives in the test inbox at http://localhost:8025/. To send real ones, fill in `EMAIL_HOST` and the lines below it in `.env`, set `SITE_URL` to the address of the site, and run `docker compose up -d`.

You can also set a password from a terminal. This asks for it twice and shows nothing while you type:

```bash
docker compose exec api python manage.py changepassword you@example.com
```

Write the email in lowercase.

## Measure search quality

```bash
docker compose exec api python manage.py evaluate_retrieval
```

This does not touch your documents. [evaluation.md](evaluation.md) explains the results. Run it before and after changing how text is parsed, split, embedded or ranked. If a change is kept, save the new runs as `backend/evaluation/baseline.json`, `baseline-de.json`, `baseline-de-en.json` and `baseline-demo.json`, and update the tables.

For German, name the questions and the documents:

```bash
docker compose exec api python manage.py evaluate_retrieval --golden-set evaluation/golden-set-de.json --corpus evaluation/corpus-de
docker compose exec api python manage.py evaluate_retrieval --golden-set evaluation/golden-set-de-en.json
```

The first asks German questions about German documents, and the second German questions about the English ones.

For the documents of the public demo, search both folders:

```bash
docker compose exec api python manage.py evaluate_retrieval --golden-set evaluation/golden-set-demo.json --corpus evaluation/corpus evaluation/corpus-demo
```

## Choose the language model

`LLM_MODEL` in `.env` picks the model ([ADR 0010](adr/0010-answers-with-checked-citations.md)). Run `docker compose up --build` after changing it.

| `LLM_MODEL` | Download | Free memory needed | |
| --- | --- | --- | --- |
| `qwen3.5-4b` | 2.7 GB | about 4 GB | The default |
| `qwen3.5-2b` | 1.3 GB | about 2 GB | Faster, but answers more questions it should refuse |

On Windows, Docker Desktop can use half of the computer's memory by default. If the `llm` container stops with exit code 137, it ran out of memory: use the smaller model.

To use another server with the OpenAI-style chat API, set `LLM_BASE_URL`, `LLM_MODEL` and, if it needs one, `LLM_API_KEY`. A hosted service then receives your questions and the passages that search finds. The `llm-download` container will say that it does not know the model, which does no harm.

## Measure answers

```bash
docker compose exec api python manage.py evaluate_answers
```

This asks the language model the questions in `backend/evaluation/answer-questions.json` about the sample documents, and prints every answer with its quotes. It does not touch your documents, and takes about 15 minutes. Add `--set "made-up company"` for the short documents only, or `--questions evaluation/answer-questions-de.json` for German questions. `--questions evaluation/answer-questions-follow-up.json` asks follow-ups, and also prints how each one was understood.

`--language pt` asks for the answers in Portuguese. Use it with `--questions evaluation/answer-questions-any-language.json`, because the other files expect English or German words.

## Run checks without Docker

With Postgres and Redis reachable on localhost (for example `docker compose up db redis`):

```bash
cd backend
uv sync
uv run python -m rag.model_download models   # once, about 220 MB
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest
```

Tests use `config.settings_test`, which supplies a throwaway secret key. The normal settings refuse to start without `DJANGO_SECRET_KEY` unless `DJANGO_DEBUG=true`.

## Work on the website

With the stack running and Node 22 or newer:

```bash
cd frontend
npm ci
npm run dev          # http://localhost:5173, updates as you edit
npm run check        # lint, format and types
npm test             # small tests without a browser
npm run api-types    # after changing the API; needs uv
```

`npm run dev` uses the API on port 8000. The site on port 3000 is a finished build, so it changes only after `docker compose up --build`.

`npm run test:browser` signs in, uploads and searches in a real browser. It needs `npx playwright install chromium` once, and an account in `SITE_EMAIL` and `SITE_PASSWORD`. It leaves its knowledge bases behind, so use a test account.

## Adding a tenant-owned table

1. Inherit from `TenantOwnedModel` and use `TenantQuerySet` as the manager.
2. Add `enable_rls("<table>")` from `apps.tenancy.rls` to a migration. The test suite fails without it.
3. Build the endpoint on `OrganisationScopedView`, and filter with `for_org(...)`. API keys are refused unless the view sets `allows_api_keys = True`.
   To limit a costly endpoint, extend its `throttle_classes` ([ADR 0011](adr/0011-api-keys-and-usage-limits.md)).
4. In a Celery task, wrap the queries in `tenant_context(organisation_id)`.

Migrations run as the table owner, which row-level security does not apply to, so data migrations see every tenant. The API and worker connect as `APP_DB_USER`. If the API is ever connected as the owner, the readiness endpoint reports `unsafe role` and returns 503.

## Layout

```
backend/
  config/          Django project: settings, URLs, ASGI, Celery app
  apps/core/       Health checks and shared plumbing
  apps/accounts/   Users, who sign in by email
  apps/tenancy/    Organisations, memberships, roles, API keys, usage limits and row-level security
  apps/knowledge/  Knowledge bases, documents, indexing, search and answers
  evaluation/      Test questions, documents and the published baseline
  rag/             Parsing, chunking, embedding, rank fusion, answering and metrics, without Django
  tests/           pytest suite
frontend/
  src/api/         Calls to the API, and types generated from its schema
  src/pages/       Sign in, documents, search and ask
  src/components/  The frame around the pages, and shared parts
  e2e/             Test in a real browser
  nginx.conf       Serves the built site and passes /api/ to the API
docker-compose.yml   Website, API, worker, language model, one-off migrate step, Postgres + pgvector, Redis
```
