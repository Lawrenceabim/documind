# ADR 0005: Store uploads on a shared volume, behind Django's storage interface

- Status: Accepted
- Date: 2026-12-26

## Context

Uploads need a place that both the API and the worker can reach. The plan was S3-compatible object storage, with MinIO for local development, but the `minio/minio` image is no longer on Docker Hub. DocuMind runs on one machine, and nothing downloads files yet: the worker is the only reader.

## Options

| Option | For | Against |
| --- | --- | --- |
| Shared Docker volume through Django's storage interface | Nothing extra to run, secure or pay for; works offline; the interface has S3 implementations | API and worker must share a disk; no presigned URLs |
| Self-hosted S3-compatible server (for example SeaweedFS or Garage) | Same protocol as production; presigned URLs | Another stateful service with its own credentials and setup, for one writer and one reader |
| Hosted object storage (S3, Cloudflare R2) | No operations; scales | Needs an account and credentials before the app can start locally |
| Files in Postgres | Covered by row-level security and transactions | Large values bloat the database and its backups |

## Decision

Use a **Docker volume mounted in the API and worker**, accessed only through Django's storage interface. Object storage remains the plan for a deployment with more than one machine; it is then a settings change plus copying the files.

Keys are `organisations/<id>/knowledge-bases/<id>/<document id>`. The uploaded file name is stored in the database and never used in a path.

## Consequences

- `docker compose up` needs no new service or account.
- Row-level security does not cover files. No URL serves them, and the worker finds a file only through its `Document` row, which row-level security does cover.
- The presigned URLs in ADR 0004 have to wait for object storage. A download endpoint before then must check membership and stream the file itself.
- Backups must include the `files` volume as well as Postgres.
- A file and its database row cannot be saved atomically. The row is authoritative: at worst a crash leaves an unused file behind.

## Revisit when

The API and worker run on different machines, or users need to download originals at volume.
