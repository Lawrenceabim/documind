# ADR 0001: Django + DRF modular monolith with a Celery worker

- Status: Accepted
- Date: 2026-12-11

## Context

DocuMind needs authentication, organisations and roles, an admin interface, database migrations, a documented REST API, and long-running background work (parsing, chunking, embedding). One developer builds it part-time, and the maintainer already knows Django, React and TypeScript well. The only latency-sensitive async path is streaming answer tokens to the client.

## Options

| Option | For | Against |
| --- | --- | --- |
| Django + DRF | Auth, ORM, migrations, admin and permissions are built in and battle-tested; existing skill; drf-spectacular gives OpenAPI 3 | DRF itself is synchronous; streaming needs a Django async view under ASGI |
| FastAPI + SQLAlchemy | Native async and excellent OpenAPI | Auth, admin, migrations and permissions must be assembled by hand; new framework to learn |
| Microservices (separate ingestion, retrieval, API services) | Independent scaling | Operational cost far beyond what one developer and one VM need; distributed consistency problems on re-index |

## Decision

A **modular monolith** in Django + DRF, served under ASGI (uvicorn), plus a separate **Celery worker** process for ingestion. Retrieval, chunking, parsing and embedding live in plain Python packages that do not import Django, so they can be unit-tested in isolation and reused directly by the evaluation runner.

## Consequences

- Two deployable processes (API, worker) from one codebase.
- Heavy CPU and network work never blocks request handling.
- The answer-streaming endpoint is a Django async view returning server-sent events, outside DRF.
- Module boundaries are enforced by convention and import checks, not by network calls.

## Revisit when

Streaming or concurrency requirements outgrow Django's async support. Because the core is framework-free, a FastAPI front end over the same packages would then be a contained change.
