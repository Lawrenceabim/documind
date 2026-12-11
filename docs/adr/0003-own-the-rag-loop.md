# ADR 0003: Implement retrieval and answering in our own code

- Status: Accepted
- Date: 2026-12-11

## Context

Frameworks such as LangChain and LlamaIndex provide ready-made loaders, splitters, retrievers and query engines. DocuMind's purpose is to demonstrate a deep, measurable understanding of retrieval and grounded generation, and to keep control over citations, abstention and tenant filtering.

## Options

| Option | For | Against |
| --- | --- | --- |
| Build on a RAG framework | Fast to a first demo; many integrations | Retrieval and prompt behaviour hidden behind abstractions; tenant filtering and citation validation still need custom work; frequent breaking changes |
| Own the RAG loop, use small focused libraries | Every step is visible, testable and measurable; no framework lock-in | More code to write and maintain |

## Decision

Implement chunking, retrieval, fusion, reranking, prompt assembly, citation validation and abstention in DocuMind's own packages, behind small protocols (`Parser`, `Chunker`, `Embedder`, `Retriever`, `Answerer`). Use focused libraries where they do one job well: document parsing, provider SDKs, tokenisers.

## Consequences

- More initial code, but each component has unit tests and appears in the evaluation harness.
- Provider independence comes from our own adapters, starting with one hosted and one local embedding model.

## Revisit when

A capability we need (for example a complex parser) is substantially better in a framework component that can be used in isolation.
