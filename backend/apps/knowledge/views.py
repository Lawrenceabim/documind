from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.serializers import BaseSerializer

from apps.tenancy.permissions import CanEditOrReadOnly
from apps.tenancy.views import OrganisationScopedView

from .models import KnowledgeBase
from .serializers import KnowledgeBaseSerializer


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
