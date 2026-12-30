import hashlib
import logging
import uuid
from collections.abc import Iterable, Sequence
from typing import Any

from django.conf import settings
from django.core.files.base import File
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.db import connection, transaction
from rest_framework.exceptions import ValidationError

from apps.tenancy.context import tenant_context
from rag.chunking import Chunk as ParsedChunk
from rag.chunking import ParagraphChunker, chunk_document
from rag.parsing import ParseError
from rag.parsing.sandbox import parse_isolated

from .embedder import get_embedder
from .keywords import search_config_for
from .models import Chunk, Document, DocumentVersion, KnowledgeBase

logger = logging.getLogger(__name__)

_chunker = ParagraphChunker()

# Raise this when parsing, chunking or the embedding model changes. Starting the stack
# then re-indexes existing documents.
INDEX_VERSION = 4

_Status = DocumentVersion.Status


class DocumentConflict(Exception):
    """The upload clashes with another document. Only the user knows what was meant."""

    def __init__(self, message: str, document: Document) -> None:
        super().__init__(message)
        self.document = document


# --- Uploading and deleting ---------------------------------------------------
# Callers lock the knowledge base first. Otherwise two uploads of the same file at the
# same moment would not see each other.


def add_document(
    *, knowledge_base: KnowledgeBase, upload: "UploadedFile[Any]"
) -> tuple[Document, bool]:
    """Store a new document and queue it for indexing.

    If the knowledge base already has this exact file, under any name, returns that
    document and False instead.
    """
    name, sha256 = upload.name or "", _sha256(upload)
    if duplicate := _find_duplicate(knowledge_base, sha256):
        _retry_if_failed(duplicate.latest_version, upload)
        return duplicate, False
    _refuse_taken_name(knowledge_base, name)
    _refuse_too_many(knowledge_base)
    document = Document.objects.create(
        organisation_id=knowledge_base.organisation_id, knowledge_base=knowledge_base, name=name
    )
    _add_version(document, 1, upload, sha256)
    return document, True


def update_document(document: Document, upload: "UploadedFile[Any]") -> bool:
    """Store a new version and queue it. The current one stays searchable until it is ready.

    Returns False if the document already has these contents.
    """
    name, sha256 = upload.name or "", _sha256(upload)
    latest = document.latest_version
    # A failed update changed nothing, so compare with what search uses.
    current = document.searchable_version if latest.status == _Status.FAILED else latest
    if current and current.sha256 == sha256:
        return False
    if latest.sha256 == sha256:
        _retry_if_failed(latest, upload)
        return False
    if other := _find_duplicate(document.knowledge_base, sha256, exclude=document):
        raise DocumentConflict("Another document already has exactly these contents.", other)
    _refuse_taken_name(document.knowledge_base, name, exclude=document)
    _add_version(document, latest.number + 1, upload, sha256)
    return True


def delete_document(document: Document) -> None:
    """Delete a document, its versions, its chunks and its stored files."""
    keys = [version.file.name for version in document.versions.all()]
    document.delete()
    _delete_files_after_commit(keys)


def delete_knowledge_base(knowledge_base: KnowledgeBase) -> None:
    """Delete a knowledge base with everything in it, also the stored files."""
    documents = Document.objects.filter(knowledge_base=knowledge_base)
    # Indexing locks a document before it saves passages. Without these locks it could add
    # some to a document that is just being deleted.
    list(documents.select_for_update().order_by("pk").values_list("pk", flat=True))
    versions = DocumentVersion.objects.filter(document__in=documents)
    keys = list(versions.values_list("file", flat=True))
    knowledge_base.delete()
    _delete_files_after_commit(keys)


def _sha256(file: "File[Any]") -> str:
    digest = hashlib.sha256()
    for block in file.chunks():
        digest.update(block)
    return digest.hexdigest()


def _find_duplicate(
    knowledge_base: KnowledgeBase, sha256: str, exclude: Document | None = None
) -> Document | None:
    """A document whose searchable or latest version is this exact file."""
    matches = (
        DocumentVersion.objects.filter(document__knowledge_base=knowledge_base, sha256=sha256)
        .exclude(status=_Status.REPLACED)
        .exclude(document=exclude)
        .select_related("document")
        .order_by("created_at")
    )
    for version in matches:
        document = version.document
        if version in (document.searchable_version, document.latest_version):
            return document
    return None


def _refuse_taken_name(
    knowledge_base: KnowledgeBase, name: str, exclude: Document | None = None
) -> None:
    others = Document.objects.filter(knowledge_base=knowledge_base, name=name)
    if exclude:
        others = others.exclude(pk=exclude.pk)
    if taken := others.order_by("created_at").first():
        raise DocumentConflict(
            f'A document named "{name}" already exists with different contents. Upload the '
            "file as a new version of that document, or give it another name.",
            taken,
        )


def _refuse_too_many(knowledge_base: KnowledgeBase) -> None:
    limit = settings.MAX_DOCUMENTS_PER_ORGANISATION
    documents = Document.objects.filter(organisation_id=knowledge_base.organisation_id)
    if limit and documents.count() >= limit:
        raise ValidationError(
            {"detail": f"You can have {limit} documents here. Delete one to add another."}
        )


def _add_version(document: Document, number: int, upload: "UploadedFile[Any]", sha256: str) -> None:
    version = DocumentVersion.objects.create(
        organisation_id=document.organisation_id,
        document=document,
        number=number,
        name=upload.name or "",
        file=upload,
        size_bytes=upload.size or 0,
        sha256=sha256,
    )
    _queue_after_commit(version)


def _retry_if_failed(version: DocumentVersion, upload: "UploadedFile[Any]") -> None:
    if version.status == _Status.FAILED:
        version.status, version.error = _Status.PENDING, ""
        if not version.file:  # not kept, see _forget_file
            version.file = upload
        version.save(update_fields=["status", "error", "file"])
        _queue_after_commit(version)


def _queue_after_commit(version: DocumentVersion) -> None:
    # After the commit, so the worker cannot look for a row that is not there yet.
    transaction.on_commit(lambda: _queue_indexing(version))


def _queue_indexing(version: DocumentVersion) -> None:
    from .tasks import index_document_task

    try:
        index_document_task.delay(str(version.organisation_id), str(version.id))
    except Exception:
        # The upload is already saved. Without this it would stay pending forever.
        logger.exception("Could not queue document version %s", version.id)
        mark_failed(
            version.organisation_id,
            version.id,
            "Indexing could not start. Upload the file again to retry.",
        )


def _delete_files_after_commit(keys: Iterable[str | None]) -> None:
    for key in filter(None, keys):
        transaction.on_commit(lambda key=key: default_storage.delete(key))  # type: ignore[misc]


# --- Indexing -----------------------------------------------------------------


def index_document_version(org_id: uuid.UUID, version_id: uuid.UUID) -> None:
    """Read a stored file, then make it the version that search uses.

    Safe to run twice, because Celery can deliver a task more than once.
    """
    with tenant_context(org_id):
        version = DocumentVersion.objects.filter(pk=version_id).first()
        if version is None or version.status == _Status.REPLACED:
            logger.info("Document version %s was deleted or replaced before indexing", version_id)
            return
        with version.file.open("rb") as stored:
            data = stored.read()

    # Outside a transaction, because embedding a large file takes minutes. Without a connection
    # too, because hosted databases close one that is quiet for so long.
    if not connection.in_atomic_block:
        connection.close()
    chunks: list[ParsedChunk] = []
    try:
        parsed = parse_isolated(version.name, data, timeout=settings.PARSE_TIMEOUT_SECONDS)
        chunks = chunk_document(parsed, _chunker)
        _refuse_too_long(chunks)
    except ParseError as problem:
        mark_failed(org_id, version_id, str(problem))
        return
    embeddings = get_embedder().embed_passages(
        [chunk.text for chunk in chunks], [chunk.context for chunk in chunks]
    )

    # One transaction, so a search sees the old version or the new one, never a mix.
    with tenant_context(org_id):
        # The lock makes two versions of one document that finish together take turns.
        document = (
            Document.objects.select_for_update(of=("self",)).filter(versions=version_id).first()
        )
        # Read again: a newer version may have become searchable in the meantime.
        version = DocumentVersion.objects.filter(pk=version_id).first()
        if document is None or version is None or version.status == _Status.REPLACED:
            logger.info("Document version %s was deleted or replaced meanwhile", version_id)
            return
        document.chunks.all().delete()
        save_chunks(document, chunks, embeddings)
        _retire_versions_before(version)
        version.status, version.error = _Status.READY, ""
        version.chunk_count = len(chunks)
        version.index_version = INDEX_VERSION
        version.save(update_fields=["status", "error", "chunk_count", "index_version"])
        document.name = version.name
        document.save(update_fields=["name"])
        _forget_file(version)


def _refuse_too_long(chunks: Sequence[ParsedChunk]) -> None:
    limit = settings.MAX_PASSAGES_PER_DOCUMENT
    if limit and len(chunks) > limit:
        raise ParseError(
            f"This document is too long for this site. It can read about {limit // 8} pages."
        )


def _forget_file(version: DocumentVersion) -> None:
    """Delete the uploaded file, on a site that only keeps the passages."""
    if settings.KEEP_UPLOADED_FILES or not version.file:
        return
    _delete_files_after_commit([version.file.name])
    version.file = ""
    version.save(update_fields=["file"])


def save_chunks(
    document: Document, chunks: Sequence[ParsedChunk], embeddings: Sequence[list[float]]
) -> None:
    # Judged on the whole document. A single passage can be too short, or quote another language.
    search_config = search_config_for("\n".join(chunk.text for chunk in chunks))
    Chunk.objects.bulk_create(
        [
            Chunk(
                organisation_id=document.organisation_id,
                document=document,
                knowledge_base_id=document.knowledge_base_id,
                position=position,
                text=chunk.text,
                search_config=search_config,
                context=chunk.context,
                section_path=list(chunk.section_path),
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                embedding=embedding,
            )
            for position, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
        ],
        batch_size=500,
    )


def _retire_versions_before(version: DocumentVersion) -> None:
    """Keep older versions as history, but delete their files. Failed ones stay failed."""
    older = DocumentVersion.objects.filter(
        document_id=version.document_id, number__lt=version.number
    )
    _delete_files_after_commit(list(older.values_list("file", flat=True)))
    older.exclude(status=_Status.FAILED).update(status=_Status.REPLACED)
    older.update(file="")


def mark_failed(org_id: uuid.UUID, version_id: uuid.UUID, error: str) -> None:
    """Record why an upload could not be indexed.

    A version that is already searchable stays that way: old passages beat none.
    """
    logger.warning("Could not index document version %s: %s", version_id, error)
    with tenant_context(org_id):
        DocumentVersion.objects.filter(pk=version_id, status=_Status.PENDING).update(
            status=_Status.FAILED, error=error
        )
        if version := DocumentVersion.objects.filter(pk=version_id, status=_Status.FAILED).first():
            _forget_file(version)


# --- Upgrades -----------------------------------------------------------------
# These look at every organisation, so they only work as the table owner.


def queue_outdated_documents() -> int:
    """Queue documents that older indexing code made searchable. Returns how many.

    They stay searchable by keyword until the worker reaches them.
    """
    from .tasks import index_document_task

    outdated = DocumentVersion.objects.filter(
        status=_Status.READY, index_version__lt=INDEX_VERSION
    ).values_list("organisation_id", "id")
    for org_id, version_id in outdated:
        index_document_task.delay(str(org_id), str(version_id))
    return len(outdated)


def fill_missing_hashes() -> int:
    """Hash files uploaded before duplicate detection existed. Returns how many."""
    count = 0
    for version in DocumentVersion.objects.filter(sha256="").exclude(file=""):
        try:
            with version.file.open("rb") as stored:
                version.sha256 = _sha256(stored)
        except FileNotFoundError:
            logger.warning("The file of document version %s is missing", version.id)
            continue
        version.save(update_fields=["sha256"])
        count += 1
    return count
