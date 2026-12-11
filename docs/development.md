# Local development

## Prerequisites

- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) if you want to run tools outside Docker

## Start the stack

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL |
| --- | --- |
| API liveness | http://localhost:8000/api/v1/health/live/ |
| API readiness (checks Postgres and Redis) | http://localhost:8000/api/v1/health/ready/ |
| Interactive API docs | http://localhost:8000/api/docs/ |
| MinIO console | http://localhost:9001/ |

## Run checks without Docker

With Postgres and Redis reachable on localhost (for example `docker compose up db redis`):

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest
```

Tests use `config.settings_test`, which supplies a throwaway secret key. The normal settings refuse to start without `DJANGO_SECRET_KEY` unless `DJANGO_DEBUG=true`.

## Layout

```
backend/
  config/        Django project: settings, URLs, ASGI, Celery app
  apps/core/     Health checks and shared plumbing
  tests/         pytest suite
docker-compose.yml   API, worker, Postgres + pgvector, Redis, MinIO
```
