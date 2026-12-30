from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from rest_framework import serializers

from rag.answering import NoAnswerReason
from rag.follow_up import MAX_QUESTION_LENGTH, MAX_TURNS, Turn
from rag.parsing import SUPPORTED_EXTENSIONS, content_matches, is_supported
from rag.retrieval import Passage

from .languages import LANGUAGES
from .models import Document, DocumentVersion, KnowledgeBase
from .retrieval import RETRIEVERS


class KnowledgeBaseSerializer(serializers.ModelSerializer[KnowledgeBase]):
    class Meta:
        model = KnowledgeBase
        fields = ("id", "name", "description", "created_at")

    def validate_name(self, value: str) -> str:
        organisation = self.context["view"].membership.organisation
        same = KnowledgeBase.objects.for_org(organisation).filter(name=value)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("A knowledge base with this name already exists.")
        return value


class DocumentSerializer(serializers.ModelSerializer[Document]):
    """A document and its latest upload."""

    version = serializers.IntegerField(
        source="latest_version.number",
        read_only=True,
        help_text="The latest upload. The size, status, error and chunk count are about this one.",
    )
    searchable_version = serializers.IntegerField(
        source="searchable_version.number",
        read_only=True,
        allow_null=True,
        help_text="The version that search uses. Null until one is ready.",
    )
    size_bytes = serializers.IntegerField(source="latest_version.size_bytes", read_only=True)
    status = serializers.ChoiceField(
        choices=DocumentVersion.Status.choices, source="latest_version.status", read_only=True
    )
    error = serializers.CharField(source="latest_version.error", read_only=True)
    chunk_count = serializers.IntegerField(source="latest_version.chunk_count", read_only=True)

    class Meta:
        model = Document
        fields = (
            "id",
            "name",
            "version",
            "searchable_version",
            "size_bytes",
            "status",
            "error",
            "chunk_count",
            "created_at",
        )
        read_only_fields = fields


class DocumentVersionSerializer(serializers.ModelSerializer[DocumentVersion]):
    class Meta:
        model = DocumentVersion
        fields = (
            "number",
            "name",
            "size_bytes",
            "sha256",
            "status",
            "error",
            "chunk_count",
            "created_at",
        )
        read_only_fields = fields


class ConflictSerializer(serializers.Serializer[Any]):
    detail = serializers.CharField()
    document_id = serializers.UUIDField(help_text="The document that is in the way.")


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
    semantic_rank = serializers.IntegerField(
        allow_null=True,
        help_text=(
            "Place among the passages with a similar meaning, counted from 1. Null if it is not "
            "one of them, or if the search was not `hybrid`."
        ),
    )
    keyword_rank = serializers.IntegerField(
        allow_null=True, help_text="The same for the passages that share words with the search."
    )


class SearchResultsSerializer(serializers.Serializer[Any]):
    results = PassageSerializer(many=True)


class TopicSerializer(serializers.Serializer[Any]):
    heading = serializers.CharField()
    document_name = serializers.CharField()


class EarlierTurnSerializer(serializers.Serializer[Any]):
    question = serializers.CharField(
        max_length=MAX_QUESTION_LENGTH, help_text="Best the `question` of its response."
    )
    answer = serializers.CharField(
        max_length=10_000,
        allow_blank=True,
        default="",
        help_text="The `answer` of its response. Empty if the documents did not say.",
    )

    def to_internal_value(self, data: Any) -> Any:
        return Turn(**super().to_internal_value(data))


class QuestionSerializer(serializers.Serializer[Any]):
    question = serializers.CharField(max_length=MAX_QUESTION_LENGTH)
    earlier = serializers.ListField(
        child=EarlierTurnSerializer(),
        max_length=MAX_TURNS,
        default=list,
        help_text=(
            "For a follow-up: the last questions of the conversation and their answers, oldest "
            "first. The language model uses them to turn the question into a full one, which "
            "takes a little longer. They are not stored, and never count as a source."
        ),
    )
    language = serializers.ChoiceField(
        choices=[(code, language.english_name) for code, language in LANGUAGES.items()],
        allow_null=True,
        default=None,
        help_text=(
            "The language of the answer. Without it, the answer is in the language of the "
            "question. Quotes always stay in the language of the document."
        ),
    )


class CitationSerializer(serializers.Serializer[Any]):
    number = serializers.IntegerField(help_text="The [number] in the answer that this supports.")
    quote = serializers.CharField(help_text="The exact words in the document, checked by code.")
    passage = PassageSerializer()


class AnswerSerializer(serializers.Serializer[Any]):
    question = serializers.CharField(
        help_text="The question that was answered. For a follow-up this is the full version."
    )
    answered = serializers.BooleanField(help_text="False if the documents do not say.")
    answer = serializers.CharField(help_text="Every sentence ends with its citation, such as [1].")
    citations = CitationSerializer(many=True)
    no_answer_reason = serializers.ChoiceField(
        choices=[reason.value for reason in NoAnswerReason],
        allow_null=True,
        help_text=(
            "`nothing_found`: search found no passages. `not_in_passages`: the passages it found "
            "do not answer the question. `failed_checks`: the model gave an answer whose "
            "citations were not valid, so it was thrown away."
        ),
    )
    model = serializers.CharField(help_text="The language model that wrote the answer.")


class LanguageModelSerializer(serializers.Serializer[Any]):
    name = serializers.CharField()
    ready = serializers.BooleanField(
        help_text="False while it is downloading or starting, or when it is switched off."
    )


class _DifferenceSerializer(serializers.Serializer[Any]):
    mean = serializers.FloatField()
    low = serializers.FloatField()
    high = serializers.FloatField()


class _QualityConfigSerializer(serializers.Serializer[Any]):
    name = serializers.CharField()
    chunker = serializers.CharField()
    mode = serializers.CharField()
    is_default = serializers.BooleanField()
    chunk_count = serializers.IntegerField()
    median_latency_ms = serializers.FloatField()
    metrics = serializers.DictField(child=serializers.FloatField())
    ndcg_by_kind = serializers.DictField(child=serializers.FloatField())
    difference = _DifferenceSerializer(
        allow_null=True,
        help_text="nDCG@10 minus that of the default, with a 95% interval. Null for the default.",
    )


class _QualitySourceSerializer(serializers.Serializer[Any]):
    document = serializers.CharField()
    page = serializers.IntegerField(allow_null=True)


class _QualityQuestionSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    kind = serializers.CharField()
    question = serializers.CharField()
    answer = serializers.CharField()
    sources = _QualitySourceSerializer(many=True, help_text="One place for each fact.")
    ndcg = serializers.ListField(
        child=serializers.FloatField(), help_text="nDCG@10, in the order of `configs`."
    )
    first_hit = serializers.ListField(
        child=serializers.IntegerField(allow_null=True),
        help_text="Rank of the first useful passage, in the order of `configs`. Null if none.",
    )


class SearchQualitySerializer(serializers.Serializer[Any]):
    measured_at = serializers.DateTimeField()
    depth = serializers.IntegerField(help_text="How many results count for each question.")
    documents = serializers.ListField(child=serializers.CharField())
    embedding_model = serializers.CharField()
    configs = _QualityConfigSerializer(many=True)
    questions = _QualityQuestionSerializer(many=True)
