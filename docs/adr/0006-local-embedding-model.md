# ADR 0006: Embed text with a small local model

- Status: Accepted. [ADR 0013](0013-search-in-many-languages.md) replaces the model.
- Date: 2026-12-26

## Context

Search by meaning needs an embedding model, which turns a passage into a list of numbers so that texts with similar meaning end up close together. Every passage is embedded once when it is indexed, and every question once when it is asked. The documents may be confidential, and anyone should be able to run DocuMind without an account or a bill.

## Options

| Option | For | Against |
| --- | --- | --- |
| all-MiniLM-L6-v2 through ONNX Runtime | Free; runs on a CPU; 90 MB; 384 numbers per passage; documents stay on the machine | English only; reads at most 256 tokens; weaker than newer models on public retrieval benchmarks |
| A newer small model (for example bge-small-en-v1.5) | Same size and cost, better published scores | Gain on our documents not measured yet |
| The same models through PyTorch and sentence-transformers | Easiest to swap models | Adds a much larger dependency for the same vectors |
| Hosted API | Strongest models, several languages, nothing to run | Needs a key and costs money per use; sends every document to a third party |

## Decision

Use **all-MiniLM-L6-v2 through ONNX Runtime**, behind the `Embedder` protocol. The Docker build downloads the ONNX export that Chroma publishes and checks it against a pinned SHA-256.

ONNX Runtime sends usage events to Microsoft by default. `rag/embedding.py` turns that off before loading it, and a test checks this.

## Consequences

- Indexing and search work offline, once the image is built.
- The first image build downloads about 80 MB more. The API and each worker process hold their own copy of the model in memory.
- Passages became one paragraph each, up to 600 characters. On a sample handbook with 16 questions, passages of up to 1,000 characters mixed several topics, and their scores were lower and closer together.
- Results below a similarity of 0.15 are dropped, so that a search for nonsense returns nothing. This also drops some weak but correct matches.
- One-word questions are the weakest case. "vacation" finds the sample handbook's holiday section, but ranked sick leave first when that section was cut to a single sentence.
- The passage size and cut-off come from one short document. The evaluation harness must confirm or replace them.
- Changing the model, parser or chunker means raising `INDEX_VERSION`. Starting the stack then re-indexes existing documents. A model with another vector size also needs a migration.

## Revisit when

The evaluation harness can compare models on our own questions, or documents in other languages are needed.
