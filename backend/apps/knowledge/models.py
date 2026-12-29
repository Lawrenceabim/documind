from typing import Any, ClassVar

from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from pgvector.django import HalfVectorField

from apps.tenancy.models import TenantOwnedModel, TenantQuerySet

from .keywords import ANY_LANGUAGE


class KnowledgeBase(TenantOwnedModel):
    """A named collection of documents that is searched together."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    objects = TenantQuerySet["KnowledgeBase"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "name"], name="knowledge_base_name_unique_in_org"
            ),
        ]

    def __str__(self) -> str:
        return self.name


def document_path(version: "DocumentVersion", filename: str) -> str:
    """Storage key, prefixed by tenant. The uploaded name is never used in a path."""
    return (
        f"organisations/{version.organisation_id}"
        f"/knowledge-bases/{version.document.knowledge_base_id}/{version.id}"
    )


class Document(TenantOwnedModel):
    """A document people search and update. Each uploaded file is a `DocumentVersion`."""

    knowledge_base = models.ForeignKey(
        KnowledgeBase, on_delete=models.CASCADE, related_name="documents"
    )
    # The file name of the searchable version, or of the first one until then.
    name = models.CharField(max_length=255)

    objects = TenantQuerySet["Document"].as_manager()

    def __str__(self) -> str:
        return self.name

    # Both look through `versions.all()` so that a list of documents can prefetch it.

    @property
    def latest_version(self) -> "DocumentVersion":
        return max(self.versions.all(), key=lambda version: version.number)

    @property
    def searchable_version(self) -> "DocumentVersion | None":
        ready = DocumentVersion.Status.READY
        return next((v for v in self.versions.all() if v.status == ready), None)


class DocumentVersion(TenantOwnedModel):
    """One uploaded file. The document's `ready` version is the one search uses."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"
        REPLACED = "replaced", "Replaced"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    name = models.CharField(max_length=255)
    # Empty once a newer version is searchable, because the old file is then deleted.
    file = models.FileField(upload_to=document_path, max_length=255, blank=True)
    size_bytes = models.PositiveBigIntegerField()
    # Of the file's bytes. Empty only for uploads from before duplicate detection,
    # until the `migrate` step has filled it in.
    sha256 = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=255, blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    # Which version of the indexing code made the chunks. 0 is before semantic search.
    index_version = models.PositiveIntegerField(default=0)

    objects = TenantQuerySet["DocumentVersion"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["document", "number"], name="version_number_unique_in_document"
            ),
            models.UniqueConstraint(
                fields=["document"],
                condition=models.Q(status="ready"),
                name="one_ready_version_per_document",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "ready", "failed", "replaced"]),
                name="document_version_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.number}"


class SearchConfigField(models.TextField):
    """The name of a Postgres text search configuration, such as "german".

    Not a text column, because Postgres only lets a generated column use the real type.
    """

    def db_type(self, connection: Any) -> str:
        return "regconfig"


class Chunk(TenantOwnedModel):
    """A passage of a document's searchable version: the unit that search returns."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    # Copied from the document so that search can filter by index without a join.
    knowledge_base = models.ForeignKey(KnowledgeBase, on_delete=models.CASCADE, related_name="+")
    position = models.PositiveIntegerField()
    text = models.TextField()
    # Headings above the passage, outermost first. Empty when the file has none.
    section_path = ArrayField(models.TextField(), default=list)
    # Counted from 1. Null for formats without fixed pages: Word, Markdown and text.
    page_start = models.PositiveIntegerField(null=True)
    page_end = models.PositiveIntegerField(null=True)
    # Headings and what the page's header and footer say. Search reads it with the text.
    context = models.TextField(default="", blank=True)
    # The rules for word endings in the document's language.
    search_config = SearchConfigField(default=ANY_LANGUAGE)
    # Postgres keeps this up to date. It has no GIN index because row-level security
    # would stop Postgres from using it (see the notes in ADR 0002).
    search_vector = models.GeneratedField(
        expression=SearchVector("context", "text", config=models.F("search_config")),
        output_field=SearchVectorField(),
        db_persist=True,
    )
    # Null only until a document indexed before semantic search has been re-indexed.
    # It has no HNSW index for now (see the notes in ADR 0002).
    # Half precision, because full vectors would be too long to store next to the text, and
    # search would have to fetch each one from elsewhere.
    embedding = HalfVectorField(dimensions=768, null=True)

    objects = TenantQuerySet["Chunk"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["document", "position"], name="chunk_position_unique_in_document"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.document_id} #{self.position}"
