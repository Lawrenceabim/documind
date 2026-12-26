from typing import Any

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from apps.tenancy.permissions import CanEditOrReadOnly
from apps.tenancy.views import OrganisationScopedView

from .models import Document, KnowledgeBase
from .retrieval import RETRIEVERS
from .serializers import (
    DocumentSerializer,
    DocumentUploadSerializer,
    KnowledgeBaseSerializer,
    SearchQuerySerializer,
    SearchResultsSerializer,
)
from .services import add_document, delete_document


class _KnowledgeBaseView(OrganisationScopedView, generics.GenericAPIView[KnowledgeBase]):
    permission_classes = (IsAuthenticated, CanEditOrReadOnly)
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


class _InKnowledgeBaseView(OrganisationScopedView):
    """Base for endpoints under one knowledge base. 404 if it is not in this organisation."""

    permission_classes = (IsAuthenticated, CanEditOrReadOnly)

    def get_knowledge_base(self) -> KnowledgeBase:
        return get_object_or_404(
            KnowledgeBase.objects.for_org(self.membership.organisation), pk=self.kwargs["kb_id"]
        )


class _DocumentView(_InKnowledgeBaseView, generics.GenericAPIView[Document]):
    serializer_class = DocumentSerializer
    queryset = Document.objects.none()

    def get_queryset(self) -> QuerySet[Document]:
        return Document.objects.for_org(self.membership.organisation).filter(
            knowledge_base=self.get_knowledge_base()
        )


@extend_schema(tags=["documents"])
class DocumentListView(_DocumentView, generics.ListAPIView[Document]):
    """List the documents in a knowledge base."""

    parser_classes = (MultiPartParser,)

    @extend_schema(request=DocumentUploadSerializer, responses={201: DocumentSerializer})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Upload a PDF, Word, Markdown or text file (owners and editors).

        Indexing happens in the background. The document can be searched once its
        status is `ready`.
        """
        knowledge_base = self.get_knowledge_base()
        upload = DocumentUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        document = add_document(knowledge_base=knowledge_base, upload=upload.validated_data["file"])
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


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
