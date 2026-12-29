"""Runs a golden set against the real search code and database, and leaves no trace.

Everything happens for a temporary organisation, in one transaction that is always
rolled back. Other organisations' documents are neither read nor changed.
"""

import hashlib
import logging
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any

from django.db import connection, transaction

from apps.tenancy.context import tenant_context
from apps.tenancy.models import Organisation
from rag.chunking import Chunk, Chunker, ParagraphChunker, TokenWindowChunker, chunk_document
from rag.evaluation import (
    DEPTH,
    FORMAT_VERSION,
    RUN_FORMAT,
    GoldenSet,
    GoldenSetError,
    Question,
    average,
    chunks_with,
    find_quote,
    score,
)
from rag.parsing import ParsedDocument
from rag.parsing.sandbox import parse_isolated
from rag.retrieval import RRF_K

from .embedder import get_embedder
from .models import Document, KnowledgeBase
from .retrieval import CANDIDATES, KEYWORD_WEIGHT, MIN_SIMILARITY, RETRIEVERS
from .services import save_chunks

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Index:
    """The documents, split in one way."""

    chunks: dict[str, list[Chunk]]  # by document name
    embeddings: dict[str, list[list[float]]]


def chunkers() -> dict[str, tuple[Chunker, dict[str, Any]]]:
    """The ways of splitting text to compare, with the settings to put in the report."""
    paragraph = ParagraphChunker()
    window = TokenWindowChunker(get_embedder().count_tokens)
    return {
        "paragraph": (
            paragraph,
            {"max_chars": paragraph.max_chars, "overlap_chars": paragraph.overlap},
        ),
        "window": (
            window,
            {"max_tokens": window.max_tokens, "overlap_tokens": window.overlap},
        ),
    }


def evaluate(golden_set: GoldenSet, *folders: Path) -> dict[str, Any]:
    """Score every chunker with every search mode. Returns a run (docs/evaluation.md).

    The documents of all folders are searched together.
    """
    files = _read(folders)
    if missing := set(golden_set.documents) - set(files):
        places = " or ".join(map(str, folders))
        raise GoldenSetError(f"These documents are not in {places}: {', '.join(sorted(missing))}")
    documents = {name: parse_isolated(name, data) for name, data in files.items()}
    spans = {
        question.id: [
            [(quote.document, find_quote(documents[quote.document], quote)) for quote in fact]
            for fact in question.facts
        ]
        for question in golden_set.questions
    }

    configs = []
    for chunker_name, (chunker, settings) in chunkers().items():
        # Before the transaction starts, because this is the slow part.
        index = build_index(documents, chunker)
        logger.info("Split the documents with %s", chunker_name)
        relevant = {
            question_id: _relevant_chunks(index, evidence)
            for question_id, evidence in spans.items()
        }
        with transaction.atomic():
            org_id, knowledge_base_id = uuid.uuid4(), uuid.uuid4()
            with tenant_context(org_id):
                store_index(index, org_id, knowledge_base_id)
                for mode in RETRIEVERS:
                    results = [
                        _ask(question, mode, org_id, knowledge_base_id, relevant[question.id])
                        for question in golden_set.questions
                    ]
                    configs.append(
                        {
                            "name": f"{chunker_name}/{mode}",
                            "chunker": {"name": chunker_name, **settings},
                            "retriever": {"mode": mode, **_retriever_settings(mode)},
                            "chunk_count": sum(map(len, index.chunks.values())),
                            **_summarise(golden_set.questions, results),
                            "results": results,
                        }
                    )
            transaction.set_rollback(True)

    return {
        "format": RUN_FORMAT,
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "golden_set": {
            "name": golden_set.name,
            "version": golden_set.version,
            "sha256": golden_set.sha256,
            "question_count": len(golden_set.questions),
        },
        "corpus": [
            {"document": name, "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in files.items()
        ],
        "depth": DEPTH,
        "configs": configs,
    }


def _read(folders: Sequence[Path]) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(path for folder in folders for path in folder.iterdir() if path.is_file()):
        # Quotes name a document by its file name alone.
        if path.name in files:
            raise GoldenSetError(f"Two folders have a document called {path.name}.")
        files[path.name] = path.read_bytes()
    return files


def build_index(documents: dict[str, ParsedDocument], chunker: Chunker) -> Index:
    chunks = {name: chunk_document(document, chunker) for name, document in documents.items()}
    embedder = get_embedder()
    return Index(
        chunks,
        {
            name: embedder.embed_passages([c.text for c in cs], [c.context for c in cs])
            for name, cs in chunks.items()
        },
    )


def _relevant_chunks(
    index: Index, facts: Sequence[Sequence[tuple[str, tuple[int, int]]]]
) -> dict[tuple[str, int], set[int]]:
    """Which facts each relevant chunk states. The key is its document and position."""
    relevant: dict[tuple[str, int], set[int]] = {}
    for number, quotes in enumerate(facts):
        for document, span in quotes:
            for position in chunks_with(span, index.chunks[document]):
                relevant.setdefault((document, position), set()).add(number)
    return relevant


def store_index(index: Index, org_id: uuid.UUID, knowledge_base_id: uuid.UUID) -> None:
    organisation = Organisation(id=org_id, name="Evaluation")
    organisation.save(force_insert=True)
    knowledge_base = KnowledgeBase.objects.create(
        id=knowledge_base_id, organisation=organisation, name="Evaluation"
    )
    for name, chunks in index.chunks.items():
        document = Document.objects.create(
            # Search breaks ties by document id. The usual random id would give slightly
            # different scores in every run.
            id=uuid.uuid5(uuid.NAMESPACE_URL, f"documind:evaluation/{name}"),
            organisation=organisation,
            knowledge_base=knowledge_base,
            name=name,
        )
        save_chunks(document, chunks, index.embeddings[name])
    # Autovacuum cannot see these rows yet and may record the table as empty. Postgres then
    # picks a plan for a handful of rows, which once kept a single search busy for 15 minutes.
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE knowledge_chunk")


def _ask(
    question: Question,
    mode: str,
    org_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    relevant: dict[tuple[str, int], set[int]],
) -> dict[str, Any]:
    started = time.perf_counter()
    passages = RETRIEVERS[mode]().search(
        org_id=org_id, knowledge_base_id=knowledge_base_id, query=question.question, limit=DEPTH
    )
    latency = time.perf_counter() - started
    facts = [relevant.get((p.document_name, p.position), set()) for p in passages]
    return {
        "question_id": question.id,
        "metrics": score(facts, list(relevant.values()), len(question.facts)),
        "latency_ms": round(latency * 1000, 1),
        "passages": [
            {
                "document": passage.document_name,
                "position": passage.position,
                "page_start": passage.page_start,
                "page_end": passage.page_end,
                "score": round(passage.score, 6),
                "facts": sorted(found),
            }
            for passage, found in zip(passages, facts, strict=True)
        ],
    }


def _retriever_settings(mode: str) -> dict[str, Any]:
    settings: dict[str, Any] = {}
    if mode != "keyword":
        settings |= {"embedding_model": get_embedder().name, "min_similarity": MIN_SIMILARITY}
    if mode == "hybrid":
        settings |= {"fusion": "rrf", "rrf_k": RRF_K, "candidates": CANDIDATES}
        settings["keyword_weight"] = KEYWORD_WEIGHT
    return settings


def _summarise(questions: Sequence[Question], results: list[dict[str, Any]]) -> dict[str, Any]:
    kinds = sorted({question.kind for question in questions})
    return {
        "metrics": average([r["metrics"] for r in results]),
        "metrics_by_kind": {
            kind: average(
                [r["metrics"] for q, r in zip(questions, results, strict=True) if q.kind == kind]
            )
            for kind in kinds
        },
        "median_latency_ms": median(r["latency_ms"] for r in results),
    }
