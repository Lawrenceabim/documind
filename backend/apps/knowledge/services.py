import logging
import uuid
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from apps.tenancy.context import tenant_context
from rag.chunking import Chunk as ParsedChunk
from rag.chunking import ParagraphChunker, chunk_document
from rag.parsing import ParseError
from rag.parsing.sandbox import parse_isolated

from .embedder import get_embedder
from .models import Chunk, Document, KnowledgeBase

logger = logging.getLogger(__name__)

_chunker = ParagraphChunker()

# Raise this when parsing, chunking or the embedding model changes. Starting the stack
# then re-indexes existing documents.
INDEX_VERSION = 1


def add_document(*, knowledge_base: KnowledgeBase, upload: "UploadedFile[Any]") -> Document:
    """Store an uploaded file and queue it for indexing."""
    document = Document.objects.create(
        organisation_id=knowledge_base.organisation_id,
        knowledge_base=knowledge_base,
        name=upload.name or "",
        file=upload,
        size_bytes=upload.size or 0,
    )
    # After the commit, so the worker cannot look for a row that is not there yet.
    transaction.on_commit(lambda: _queue_indexing(document))
    return document


def _queue_indexing(document: Document) -> None:
    from .tasks import index_document_task

    try:
        index_document_task.delay(str(document.organisation_id), str(document.id))
    except Exception:
        # The upload is already saved. Without this it would stay pending forever.
        logger.exception("Could not queue document %s", document.id)
        mark_failed(
            document.organisation_id, document.id, "Indexing could not start. Upload it again."
        )


def delete_document(document: Document) -> None:
    """Delete a document, its chunks and its stored file."""
    storage, key = document.file.storage, document.file.name
    document.delete()
    if key:
        transaction.on_commit(lambda: storage.delete(key))


def index_document(org_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Read a stored file and replace its chunks.

    Safe to run twice, because Celery can deliver a task more than once.
    """
    with tenant_context(org_id):
        document = Document.objects.filter(pk=document_id).first()
        if document is None:
            logger.info("Document %s was deleted before it was indexed", document_id)
            return
        with document.file.open("rb") as stored:
            data = stored.read()

    # Outside a transaction, because embedding a large file takes minutes.
    chunks: list[ParsedChunk] = []
    status, error = Document.Status.READY, ""
    try:
        chunks = chunk_document(parse_isolated(document.name, data), _chunker)
    except ParseError as problem:
        status, error = Document.Status.FAILED, str(problem)
    embeddings = get_embedder().embed([chunk.text for chunk in chunks])

    # One transaction, so a search sees the old chunks or the new ones, never a mix.
    with tenant_context(org_id):
        document = Document.objects.select_for_update().filter(pk=document_id).first()
        if document is None:
            logger.info("Document %s was deleted while it was indexed", document_id)
            return
        document.chunks.all().delete()
        Chunk.objects.bulk_create(
            [
                Chunk(
                    organisation_id=org_id,
                    document=document,
                    knowledge_base_id=document.knowledge_base_id,
                    position=position,
                    text=chunk.text,
                    section_path=list(chunk.section_path),
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    embedding=embedding,
                )
                for position, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
            ],
            batch_size=500,
        )
        document.status, document.error = status, error
        document.chunk_count = len(chunks)
        document.index_version = INDEX_VERSION
        document.save(update_fields=["status", "error", "chunk_count", "index_version"])


def queue_outdated_documents() -> int:
    """Queue documents that older indexing code made searchable. Returns how many.

    They stay searchable by keyword until the worker reaches them. This looks at every
    organisation, so it only works as the table owner.
    """
    from .tasks import index_document_task

    outdated = Document.objects.filter(
        status=Document.Status.READY, index_version__lt=INDEX_VERSION
    ).values_list("organisation_id", "id")
    for org_id, document_id in outdated:
        index_document_task.delay(str(org_id), str(document_id))
    return len(outdated)


def mark_failed(org_id: uuid.UUID, document_id: uuid.UUID, error: str) -> None:
    with tenant_context(org_id):
        Document.objects.filter(pk=document_id).update(status=Document.Status.FAILED, error=error)
