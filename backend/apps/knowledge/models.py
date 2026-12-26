from typing import ClassVar

from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from pgvector.django import VectorField

from apps.tenancy.models import TenantOwnedModel, TenantQuerySet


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


def document_path(document: "Document", filename: str) -> str:
    """Storage key, prefixed by tenant. The uploaded name is never used in a path."""
    return (
        f"organisations/{document.organisation_id}"
        f"/knowledge-bases/{document.knowledge_base_id}/{document.id}"
    )


class Document(TenantOwnedModel):
    """An uploaded file. It becomes searchable once the worker has indexed it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    knowledge_base = models.ForeignKey(
        KnowledgeBase, on_delete=models.CASCADE, related_name="documents"
    )
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to=document_path, max_length=255)
    size_bytes = models.PositiveBigIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=255, blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    # Which version of the indexing code made the chunks. 0 is before semantic search.
    index_version = models.PositiveIntegerField(default=0)

    objects = TenantQuerySet["Document"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "ready", "failed"]),
                name="document_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Chunk(TenantOwnedModel):
    """A passage of a document: the unit that search returns."""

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
    # Postgres keeps this up to date. It has no GIN index because row-level security
    # would stop Postgres from using it (see the notes in ADR 0002).
    search_vector = models.GeneratedField(
        expression=SearchVector("text", config="english"),
        output_field=SearchVectorField(),
        db_persist=True,
    )
    # Null only until a document indexed before semantic search has been re-indexed.
    # It has no HNSW index for now (see the notes in ADR 0002).
    embedding = VectorField(dimensions=384, null=True)

    objects = TenantQuerySet["Chunk"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["document", "position"], name="chunk_position_unique_in_document"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.document_id} #{self.position}"
