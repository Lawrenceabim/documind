# ADR 0009: Judge search by quotes from the documents, inside the real database

- Status: Accepted
- Date: 2026-12-26

## Context

Settings such as passage size, similarity cut-off and fusion were chosen on one short sample. To improve them we need test questions with known answers, and a run that compares configurations fairly. EvalForge should be able to read the results later.

## Options for marking the right answer

| Option | For | Against |
| --- | --- | --- |
| Ids of the right chunks (suggested in the discovery document) | Simple to score | Every new way of splitting text changes the ids, so the answer key has to be redone and chunkers cannot be compared |
| Page numbers (also suggested there) | Independent of the chunker | A page of law holds many topics, so wrong passages count as right; Word, Markdown and text files have no pages |
| Exact quotes, plus the page | Independent of the chunker; precise; code can check that the quote exists; people can look it up | A quote can be cut in two by a chunker, which needs a rule |
| An LLM judges each result | No answer key needed | Costs money or a strong local model; its own mistakes need measuring first |

## Options for running search

| Option | For | Against |
| --- | --- | --- |
| Reimplement search in memory | Fast, no database | Measures a copy, not the product |
| Through the REST API | Tests everything a client uses | Needs an account, leaves data behind, and mixes network time into the results |
| The real retrievers on Postgres, in a transaction that is rolled back | Measures the SQL that users get; leaves nothing behind | Needs a running database |

## Decision

A golden set lists **facts**, each with **exact quotes** and their page. A chunk is relevant if it contains at least half of a quote.

`manage.py evaluate_retrieval` creates a temporary organisation, indexes the documents once per chunker, asks every question in every search mode and **always rolls back**. It connects as the restricted database role, so row-level security applies as in production.

Results are written in a **versioned JSON format** with a schema. The metrics are plain Python in `rag/evaluation.py`, tested against values worked out by hand.

The second chunker, `TokenWindowChunker`, cuts every 254 tokens with an overlap of 50 and ignores paragraphs. It is the common baseline that a smarter chunker has to beat. Like every chunker here, it stays within a section, because citations need one.

## Consequences

- Any new chunker, model or ranking can be compared on the same questions.
- The baseline contradicts the plan's expectation: hybrid search does not beat semantic search on these questions. [The results](../evaluation.md) say where it helps and where it hurts.
- The one-word questions that ADR 0006 calls the weakest case are not. Questions in everyday words are.
- Only the evaluation uses the second chunker so far. Choosing a chunker per knowledge base is a separate change.
- The repository grows by about 5 MB of PDF files.
- A person still has to check the questions.

## Revisit when

A second person has checked the questions, answers are evaluated as well as search, or the test set is too small to tell two good configurations apart.
