from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from rest_framework import serializers

from rag.parsing import SUPPORTED_EXTENSIONS, content_matches, is_supported
from rag.retrieval import Passage

from .models import Document, KnowledgeBase
from .retrieval import RETRIEVERS


class KnowledgeBaseSerializer(serializers.ModelSerializer[KnowledgeBase]):
    class Meta:
        model = KnowledgeBase
        fields = ("id", "name", "description", "created_at")

    def validate_name(self, value: str) -> str:
        organisation = self.context["view"].membership.organisation
        if KnowledgeBase.objects.for_org(organisation).filter(name=value).exists():
            raise serializers.ValidationError("A knowledge base with this name already exists.")
        return value


class DocumentSerializer(serializers.ModelSerializer[Document]):
    class Meta:
        model = Document
        fields = ("id", "name", "size_bytes", "status", "error", "chunk_count", "created_at")
        read_only_fields = fields


class DocumentUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField(max_length=255, help_text="A .pdf, .docx, .md or .txt file.")

    def validate_file(self, upload: "UploadedFile[Any]") -> "UploadedFile[Any]":
        if not is_supported(upload.name or ""):
            allowed = ", ".join(SUPPORTED_EXTENSIONS)
            raise serializers.ValidationError(f"Only these file types are supported: {allowed}")
        if (upload.size or 0) > settings.MAX_UPLOAD_BYTES:
            limit = settings.MAX_UPLOAD_BYTES / (1024 * 1024)
            raise serializers.ValidationError(f"The file is larger than {limit:g} MB.")
        start = upload.read(1024)
        upload.seek(0)
        if not content_matches(upload.name or "", start):
            raise serializers.ValidationError(
                "The contents do not match the file type. The file may be damaged, renamed, "
                "or protected with a password."
            )
        return upload


class SearchQuerySerializer(serializers.Serializer[Any]):
    q = serializers.CharField(max_length=1000, help_text="Words or a question to search for.")
    limit = serializers.IntegerField(min_value=1, max_value=50, default=10)
    mode = serializers.ChoiceField(
        choices=list(RETRIEVERS),
        default="hybrid",
        help_text="`semantic` matches meaning, `keyword` matches words, `hybrid` combines both.",
    )


class PassageSerializer(serializers.Serializer[Passage]):
    chunk_id = serializers.UUIDField()
    document_id = serializers.UUIDField()
    document_name = serializers.CharField()
    position = serializers.IntegerField(help_text="Place in the document, counted from 0.")
    text = serializers.CharField()
    section_path = serializers.ListField(
        child=serializers.CharField(),
        help_text="Headings above the passage, outermost first. Empty if the file has none.",
    )
    page_start = serializers.IntegerField(
        allow_null=True, help_text="Counted from 1. Only PDF files have page numbers."
    )
    page_end = serializers.IntegerField(allow_null=True)
    score = serializers.FloatField(help_text="Only comparable within one search.")


class SearchResultsSerializer(serializers.Serializer[Any]):
    results = PassageSerializer(many=True)
