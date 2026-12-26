# ADR 0008: Find duplicates by file hash, and update documents through explicit versions

- Status: Accepted
- Date: 2026-12-26

## Context

The same file often gets uploaded twice, and documents change. Without care, search returns the same passage twice, or answers from last year's policy next to this year's. Replacing a document must not leave a gap in which it cannot be found, and a broken new file must not take down the working old one.

## Options for finding duplicates

| Option | For | Against |
| --- | --- | --- |
| SHA-256 of the file's bytes | Known at upload, so the API can answer at once; needs no parsing | A Word file saved again without changes, or a text file with other line endings, counts as different |
| SHA-256 of the extracted text (suggested in the discovery document) | Also finds the same text in another file | Only known after parsing, which must not happen in the API process (ADR 0007), so the upload is accepted first and withdrawn later; the same text as PDF and as Word differs in pages and sections, and people may want both |
| Similarity of embeddings | Finds near-duplicates | A guess: two contracts that differ in one number look the same |

## Options for a changed file

| Option | For | Against |
| --- | --- | --- |
| Delete the old document, upload the new one | Nothing to build | A gap in search; the document's id changes; a broken new file leaves nothing |
| Same name means new version | No extra step | Two unrelated files called `report.pdf` silently replace each other |
| New version through its own endpoint; refuse a taken name | Nothing is replaced by accident; the id stays the same | The caller must know the document's id, which the refusal contains |

## Decision

**Duplicates:** hash the bytes. Uploading a file that the knowledge base already has returns the existing document with status 200 instead of 201. If that document had failed, it is tried again.

**Changes:** `POST .../documents/{id}/versions/` adds a version. Uploading a changed file as a new document under a name that is taken returns 409 with the existing document's id.

Each upload is a `DocumentVersion` row. The worker prepares a new version next to the old one. In one transaction it then swaps the passages, marks the new version `ready` and the old one `replaced`, and removes the old file after the commit. A partial unique index allows at most one `ready` version per document.

## Consequences

- Search uses the old version until the new one is complete. If the new file cannot be read, the old version stays and the document shows both facts: `status: failed`, `searchable_version: 1`.
- Two updates in quick succession may finish in any order. The higher version number wins, and a late older one is dropped.
- Hybrid search used to run two SQL statements. An update committed between them could mix old and new passages, so both searches now run in one statement.
- Changes to one knowledge base take turns, by locking its row during the upload request. Otherwise two uploads of the same file at the same moment would both be stored. Search and indexing do not wait for this lock.
- Old versions remain as history (name, size, hash, date), but not their files. Going back means uploading the old file again.
- Duplicates are only looked for within one knowledge base. A search never spans two, and telling a user that a file exists somewhere they may not look would leak information.
- Existing uploads became version 1. The `migrate` step hashes their files. Duplicates and shared names from before this change are left alone.

## Revisit when

Users want to restore or compare old versions, connectors re-upload files without tracking ids, or the evaluation harness shows results crowded with the same text from different files.
