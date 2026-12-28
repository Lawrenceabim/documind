from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import APIException
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from apps.tenancy.limits import UploadsPerDay
from apps.tenancy.permissions import CanEditOrReadOnly
from apps.tenancy.views import OrganisationScopedView

from .models import Document, DocumentVersion, KnowledgeBase
from .retrieval import RETRIEVERS
from .serializers import (
    ConflictSerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
    DocumentVersionSerializer,
    KnowledgeBaseSerializer,
    SearchQuerySerializer,
    SearchResultsSerializer,
)
from .services import DocumentConflict, add_document, delete_document, update_document


class _KnowledgeBaseView(OrganisationScopedView, generics.GenericAPIView[KnowledgeBase]):
    permission_classes = (IsAuthenticated, CanEditOrReadOnly)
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
class KnowledgeBaseDetailView(_KnowledgeBaseView, generics.RetrieveAPIView[KnowledgeBase]):
    """Show one knowledge base."""

    lookup_url_kwarg = "kb_id"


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
    throttle_classes = (*OrganisationScopedView.throttle_classes, UploadsPerDay)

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
    throttle_classes = (*OrganisationScopedView.throttle_classes, UploadsPerDay)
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
