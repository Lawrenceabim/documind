# ADR 0004: Shared-schema tenancy enforced by Postgres row-level security

- Status: Accepted
- Date: 2026-12-11

## Context

DocuMind is multi-tenant. The most damaging failure is a cross-tenant retrieval leak: one organisation's chunks appearing in another's search results, answers, citations or evaluation runs. Similarity search scans many rows in one query, so a single missing filter in application code can leak data.

## Options

| Option | For | Against |
| --- | --- | --- |
| Database per tenant | Strongest isolation | Operationally heavy; migrations and connections multiply |
| Schema per tenant | Strong isolation | Migration and index management per schema; awkward with pgvector indexes at many tenants |
| Shared schema, application filtering only | Simple | One forgotten filter leaks data |
| Shared schema, application checks **plus** row-level security | Defence in depth; the database refuses cross-tenant rows even when app code is wrong | Session variable must be set on every request and task; policies need tests |

## Decision

Use a **shared schema** where every tenant-owned table carries `org_id`. Enforce isolation in two layers:

1. **Application:** tenant-scoped querysets and DRF permission checks on every request.
2. **Database:** Postgres row-level security policies on all tenant-owned tables, keyed on a per-request (and per-Celery-task) session setting. The application connects as a role that does not own the tables, so policies cannot be bypassed.

Object storage keys are prefixed by organisation and knowledge base, and files are served only through short-lived presigned URLs after an authorisation check.

## Consequences

- A leak-test suite seeds two organisations with near-identical documents and asserts that nothing from one is ever visible to the other, through search, answers, citations, evaluation data, pagination cursors or file URLs. It runs on every pull request.
- Migrations run as the table owner; the app runs as a restricted role.
- Document-level permissions (Phase 5) will be added as an additional pre-filter inside the same SQL, never as post-filtering in Python.

## Implementation notes (2026-12-23)

- The settings are `app.current_org_id` and `app.current_user_id`. They last for one transaction, so a pooled connection cannot carry one request's tenant into the next. The cost is that each tenant request runs in one transaction; the streaming answer endpoint will need short explicit transactions instead.
- With no organisation set, policies match no rows. A forgotten context shows an empty page, not someone else's data.
- The user setting exists only so people can list their own memberships before choosing an organisation. It never grants writes.
- User accounts are global and have no policy, because sign-in happens before a tenant is known. Member emails are exposed only through an organisation's membership list.
- Row-level security is not a defence against SQL injection, because injected SQL could change the settings. Parameterised queries remain the control for that.

## Revisit when

A tenant needs physical isolation for compliance, at which point a dedicated database for that tenant can be offered.
