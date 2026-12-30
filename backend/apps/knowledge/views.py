import logging
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import APIException
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.tenancy.context import tenant_context
from apps.tenancy.limits import (
    AnswersPerDay,
    AnswersPerDayOnSite,
    AnswersPerMinute,
    DemoAnswersPerDay,
    PerAddress,
    PerCaller,
    UploadsPerDay,
    UploadsPerDayOnSite,
    check_limits,
)
from apps.tenancy.permissions import CanEditOrReadOnly, SignedInOrReadOnly
from apps.tenancy.views import OrganisationScopedView
from rag.answering import ModelBusy, ModelTooSlow, ModelUnavailable

from .answers import answer_question, find_passages, full_question, get_chat_model
from .models import Document, DocumentVersion, KnowledgeBase
from .quality import search_quality
from .retrieval import RETRIEVERS
from .serializers import (
    AnswerSerializer,
    ConflictSerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
    DocumentVersionSerializer,
    KnowledgeBaseSerializer,
    LanguageModelSerializer,
    QuestionSerializer,
    SearchQualitySerializer,
    SearchQuerySerializer,
    SearchResultsSerializer,
    TopicSerializer,
)
from .services import (
    DocumentConflict,
    add_document,
    delete_document,
    delete_knowledge_base,
    update_document,
)
from .topics import demo_questions, find_topics

logger = logging.getLogger(__name__)


class _KnowledgeBaseView(OrganisationScopedView, generics.GenericAPIView[KnowledgeBase]):
    permission_classes: tuple[type[BasePermission], ...] = (IsAuthenticated, CanEditOrReadOnly)
    allows_api_keys = True
    serializer_class = KnowledgeBaseSerializer
    queryset = KnowledgeBase.objects.none()

    def get_queryset(self) -> QuerySet[KnowledgeBase]:
        return KnowledgeBase.objects.for_org(self.membership.organisation)


@extend_schema(tags=["knowledge bases"])
class KnowledgeBaseListView(_KnowledgeBaseView, generics.ListCreateAPIView[KnowledgeBase]):
    """List an organisation's knowledge bases, or create one (owners and editors)."""

    def perform_create(self, serializer: BaseSerializer[KnowledgeBase]) -> None:
        serializer.save(organisation=self.membership.organisation)


@extend_schema(tags=["knowledge bases"])
class KnowledgeBaseDetailView(
    _KnowledgeBaseView, generics.RetrieveUpdateDestroyAPIView[KnowledgeBase]
):
    """Show one knowledge base."""

    # A key for one knowledge base could otherwise learn the names of others by trying them.
    permission_classes = (*_KnowledgeBaseView.permission_classes, SignedInOrReadOnly)
    http_method_names = ("get", "patch", "delete", "head", "options")
    lookup_url_kwarg = "kb_id"

    def get_queryset(self) -> QuerySet[KnowledgeBase]:
        queryset = super().get_queryset()
        if self.request.method in SAFE_METHODS:
            return queryset
        # Waits for uploads that are still being saved, so that none of their files is missed.
        return queryset.select_for_update(no_key=True)

    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change the name or the description (owners and editors)."""
        return super().patch(request, *args, **kwargs)

    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Delete a knowledge base with all its documents (owners and editors).

        API keys that only work inside it are deleted too. This cannot be undone.
        """
        return super().delete(request, *args, **kwargs)

    def perform_destroy(self, instance: KnowledgeBase) -> None:
        delete_knowledge_base(instance)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


class _InKnowledgeBaseView(OrganisationScopedView):
    """Base for endpoints under one knowledge base. 404 if it is not in this organisation."""

    permission_classes = (IsAuthenticated, CanEditOrReadOnly)
    allows_api_keys = True

    def get_knowledge_base(self) -> KnowledgeBase:
        knowledge_bases = KnowledgeBase.objects.for_org(self.membership.organisation)
        if self.request.method not in SAFE_METHODS:
            # Changes take turns, so two uploads of one file cannot miss each other. The
            # worker does not need this lock, so indexing carries on.
            knowledge_bases = knowledge_bases.select_for_update(no_key=True)
        return get_object_or_404(knowledge_bases, pk=self.kwargs["kb_id"])

    def get_documents(self) -> QuerySet[Document]:
        return (
            Document.objects.for_org(self.membership.organisation)
            .filter(knowledge_base=self.get_knowledge_base())
            .prefetch_related("versions")
        )

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, DocumentConflict):
            exc = Conflict({"detail": str(exc), "document_id": str(exc.document.id)})
        return super().handle_exception(exc)


class _DocumentView(_InKnowledgeBaseView, generics.GenericAPIView[Document]):
    serializer_class = DocumentSerializer
    queryset = Document.objects.none()

    def get_queryset(self) -> QuerySet[Document]:
        return self.get_documents()


def _uploaded_file(request: Request) -> "UploadedFile[Any]":
    upload = DocumentUploadSerializer(data=request.data)
    upload.is_valid(raise_exception=True)
    file: UploadedFile[Any] = upload.validated_data["file"]
    return file


def _upload_response(document: Document, *, created: bool) -> Response:
    # Read it again, because the versions may have been loaded before the upload.
    document = Document.objects.get(pk=document.pk)
    return Response(
        DocumentSerializer(document).data,
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@extend_schema(tags=["documents"])
class DocumentListView(_DocumentView, generics.ListAPIView[Document]):
    """List the documents in a knowledge base."""

    parser_classes = (MultiPartParser,)
    throttle_classes = (
        *OrganisationScopedView.throttle_classes,
        UploadsPerDay,
        UploadsPerDayOnSite,
    )

    @extend_schema(
        request=DocumentUploadSerializer,
        responses={
            201: OpenApiResponse(DocumentSerializer, "Uploaded. Indexing has started."),
            200: OpenApiResponse(
                DocumentSerializer, "This exact file is already here. Nothing was added."
            ),
            409: OpenApiResponse(
                ConflictSerializer, "The name belongs to a document with different contents."
            ),
        },
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Upload a PDF, Word, Markdown or text file (owners and editors).

        Indexing happens in the background. The document can be searched once its
        status is `ready`.

        Uploading a file that is already in the knowledge base returns the existing
        document, or tries again if it had failed. To replace a document with a changed
        file, use its `versions` endpoint.
        """
        document, created = add_document(
            knowledge_base=self.get_knowledge_base(), upload=_uploaded_file(request)
        )
        return _upload_response(document, created=created)


@extend_schema(tags=["documents"])
class DocumentVersionListView(_InKnowledgeBaseView, generics.ListAPIView[DocumentVersion]):
    """List every version of a document, newest first."""

    parser_classes = (MultiPartParser,)
    throttle_classes = (
        *OrganisationScopedView.throttle_classes,
        UploadsPerDay,
        UploadsPerDayOnSite,
    )
    serializer_class = DocumentVersionSerializer
    queryset = DocumentVersion.objects.none()

    def get_document(self) -> Document:
        return get_object_or_404(self.get_documents(), pk=self.kwargs["document_id"])

    def get_queryset(self) -> QuerySet[DocumentVersion]:
        return DocumentVersion.objects.for_org(self.membership.organisation).filter(
            document=self.get_document()
        )

    @extend_schema(
        request=DocumentUploadSerializer,
        responses={
            201: OpenApiResponse(DocumentSerializer, "Uploaded. Indexing has started."),
            200: OpenApiResponse(
                DocumentSerializer, "The document already has these contents. Nothing changed."
            ),
            409: OpenApiResponse(
                ConflictSerializer, "Another document has the same contents or name."
            ),
        },
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Replace a document with a changed file (owners and editors).

        Search keeps using the old version until the new one is `ready`, then switches
        in one step. If the new file cannot be read, the old version stays.
        """
        document = self.get_document()
        created = update_document(document, _uploaded_file(request))
        return _upload_response(document, created=created)


@extend_schema(tags=["documents"])
class DocumentDetailView(_DocumentView, generics.RetrieveDestroyAPIView[Document]):
    """Show a document and whether it is ready to search, or delete it."""

    lookup_url_kwarg = "document_id"

    def perform_destroy(self, instance: Document) -> None:
        delete_document(instance)


class SearchView(_InKnowledgeBaseView):
    @extend_schema(
        tags=["search"], parameters=[SearchQuerySerializer], responses=SearchResultsSerializer
    )
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Find the passages that best match a question, best first."""
        knowledge_base = self.get_knowledge_base()
        params = SearchQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        passages = RETRIEVERS[params.validated_data["mode"]]().search(
            org_id=knowledge_base.organisation_id,
            knowledge_base_id=knowledge_base.id,
            query=params.validated_data["q"],
            limit=params.validated_data["limit"],
        )
        return Response(SearchResultsSerializer({"results": passages}).data)


class TopicView(_InKnowledgeBaseView):
    @extend_schema(tags=["search"], responses=TopicSerializer(many=True))
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """List a few headings from the newest documents, as ideas for a first question.

        In the public demo these are questions that were tried before.
        """
        knowledge_base = self.get_knowledge_base()
        is_demo = isinstance(request.user, User) and request.user.is_demo
        topics = demo_questions(knowledge_base) if is_demo else find_topics(knowledge_base)
        return Response(TopicSerializer(topics, many=True).data)


class LanguageModelUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = (
        "The language model is not ready. It may still be downloading or starting. Search works "
        "without it."
    )


class LanguageModelTooSlow(APIException):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_detail = (
        "The language model took too long. The computer may be busy, for example with indexing a "
        "document. Try again in a few minutes. Search works without it."
    )


class LanguageModelBusy(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = (
        "Many people are asking questions right now. Try again in a minute. Search still works."
    )

    def __init__(self, wait: int | None) -> None:
        super().__init__()
        self.wait = wait  # sent as Retry-After


class AnswerView(OrganisationScopedView):
    # Asking changes nothing, so viewers and visitors of the demo may do it too.
    allows_demo_changes = True
    permission_classes = (IsAuthenticated,)
    allows_api_keys = True
    throttle_classes = (
        *OrganisationScopedView.throttle_classes,
        AnswersPerMinute,
        AnswersPerDay,
        DemoAnswersPerDay,
        AnswersPerDayOnSite,
    )
    # The model takes many seconds. An open transaction would keep a database
    # connection busy and hold back clean-up in Postgres for all that time.
    one_transaction = False

    @extend_schema(
        tags=["answers"],
        request=QuestionSerializer,
        responses={
            200: AnswerSerializer,
            503: OpenApiResponse(description="The language model is not running or not ready."),
            504: OpenApiResponse(description="The language model took too long."),
        },
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Answer a question from the documents, with the exact words that support it.

        Takes from a few seconds to a minute on a computer without a graphics card. If the
        documents do not contain the answer, `answered` is false.

        DocuMind does not remember questions. To ask a follow-up such as "And in Paris?", send
        the last questions and answers in `earlier`.
        """
        params = QuestionSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        earlier = params.validated_data["earlier"]
        organisation = self.membership.organisation
        with tenant_context(organisation.id):
            knowledge_base = get_object_or_404(
                KnowledgeBase.objects.for_org(organisation), pk=self.kwargs["kb_id"]
            )
        if earlier:
            # These protect the daily requests of a hosted model, and a follow-up needs two.
            check_limits([DemoAnswersPerDay(), AnswersPerDayOnSite()], request, self)
        try:
            # From here on only the full question counts, and not what was said earlier.
            question = full_question(params.validated_data["question"], earlier)
            with tenant_context(organisation.id):
                passages = find_passages(knowledge_base, question)
            answer = answer_question(question, passages, params.validated_data["language"])
        except ModelUnavailable as error:
            logger.warning("Could not answer a question: %s", error)
            if isinstance(error, ModelBusy):
                raise LanguageModelBusy(error.retry_after) from error
            if isinstance(error, ModelTooSlow):
                raise LanguageModelTooSlow from error
            raise LanguageModelUnavailable from error
        return Response(AnswerSerializer(answer).data)


class LanguageModelView(APIView):
    throttle_classes = (PerCaller,)

    @extend_schema(tags=["answers"], responses=LanguageModelSerializer)
    def get(self, request: Request) -> Response:
        """Say which language model writes the answers, and whether it is ready."""
        model = get_chat_model()
        return Response(
            LanguageModelSerializer({"name": model.name, "ready": model.is_ready()}).data
        )


class SearchQualityView(APIView):
    # The landing page shows this to visitors. It is all in the public repository too.
    permission_classes = (AllowAny,)
    throttle_classes = (PerAddress,)

    @extend_schema(tags=["search"], responses=SearchQualitySerializer)
    def get(self, request: Request) -> Response:
        """Show how well each way of searching did on the published test questions.

        The questions are about public documents. No organisation's data is part of this.
        """
        return Response(SearchQualitySerializer(search_quality()).data)
