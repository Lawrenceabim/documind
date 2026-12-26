# ADR 0007: Parse uploads with memory-safe libraries in a separate, limited process

- Status: Accepted
- Date: 2026-12-26

## Context

DocuMind accepts PDF, Word, Markdown and text files from people it does not trust. PDF and Word are complicated formats, and a file can be built to attack the program that reads it: a small ZIP that unpacks to gigabytes, a PDF that makes the parser loop, or XML that asks for a file on the server. One such upload must not stop indexing for every other organisation.

Citations also need to say where a passage came from, so the page and heading must survive parsing.

## Options for reading PDF

| Option | For | Against |
| --- | --- | --- |
| pypdf | Written in Python, so a malformed file cannot corrupt memory; BSD licence; reads bookmarks | Slower; simpler text layout; has had many denial-of-service fixes |
| pypdfium2 (Chromium's PDFium) | Fast, good text | C++ code reading hostile input: a memory bug could run the attacker's code |
| PyMuPDF (suggested in the discovery document) | Fast, good text and positions | AGPL licence does not fit this MIT project; C code |

## Options for containing a bad file

| Option | For | Against |
| --- | --- | --- |
| Parse inside the Celery worker | Simple | One file can use all its memory or block it for hours |
| Celery time limits | Built in | Kill the whole worker process, and do not limit memory |
| A separate process per file, with limits set by the operating system | Limits memory and time; the worker survives; the parser gets no credentials | About 0.1 seconds per file; Linux and macOS only |
| A separate container without network | Strongest | Another service to build and run for one machine |

## Decision

Use **pypdf** for PDF, **python-docx** for Word and **markdown-it-py** for Markdown. Run each parse in **its own process** (`rag/parsing/sandbox.py`) with at most 1 GB of memory, 120 seconds and no ability to write files. It does not receive the worker's environment variables, which hold the database password.

Before that, uploads are limited to 25 MB and PDF and Word files must start with the right signature. Parsers refuse more than 2,000 pages, 10 million characters, or a Word file that unpacks to more than 200 MB. XML entities are not resolved.

A parser returns the text as **one string plus the positions where headings and pages start**. Chunkers only see plain text; `chunk_document` looks up the page and headings of each chunk by position. A chunk never crosses into another section, but it may cross a page.

## Consequences

- A hostile file ends as `failed` with a reason, and the next document is indexed normally.
- The process runs as the same user as the worker, with the same network and read access to files. The limits stop a file from exhausting the machine. They would not contain an attacker who can run code inside the parser, which is why the PDF library is pure Python. python-docx uses lxml, which is C code.
- A crash of the process itself is retried, because the cause may be the machine and not the file.
- PDF sections come from the file's bookmarks. Without bookmarks, passages have a page but no section. A bookmark whose title is not on its page is ignored.
- Word files have no page numbers, because Word decides those when it shows the file. Headers, footers, footnotes and comments are not read.
- Scanned PDFs fail with a clear message. OCR is not planned for the MVP.
- A 100-page PDF took under 10 seconds to parse and embed on a development machine. The target is 2 minutes.

## Revisit when

Uploads are opened to the public, which would justify a container without network access, or the evaluation harness shows that pypdf's text costs retrieval quality.
