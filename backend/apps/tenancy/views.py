from contextlib import nullcontext
from typing import Any, cast

from django.db import transaction
from django.db.models import QuerySet
from django.http import Http404, HttpRequest
from django.http.response import HttpResponseBase
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from apps.accounts.models import User

from .context import set_current_org, set_current_user
from .models import Membership
from .serializers import MemberSerializer, OrganisationSerializer
from .services import create_organisation


class UserScopedView(APIView):
    """Runs the whole request in one transaction, as the signed-in user.

    The database then shows only that user's memberships and organisations.

    A view that waits for something slow sets `one_transaction` to False. Signing in and
    the permission checks then get a short transaction of their own, and the view must
    use `tenant_context` for its queries.
    """

    one_transaction = True

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        if not self.one_transaction:
            return super().dispatch(request, *args, **kwargs)
        with transaction.atomic():
            response = super().dispatch(request, *args, **kwargs)
            # DRF turns errors into responses, so undo partial writes explicitly.
            if getattr(response, "exception", False):
                transaction.set_rollback(True)
            return response

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        with nullcontext() if self.one_transaction else transaction.atomic():
            super().initial(request, *args, **kwargs)

    def perform_authentication(self, request: Request) -> None:
        super().perform_authentication(request)
        if request.user.is_authenticated:
            set_current_user(self.current_user.id)

    @property
    def current_user(self) -> User:
        return cast(User, self.request.user)


class OrganisationScopedView(UserScopedView):
    """Base for every endpoint under /organisations/{org_id}/.

    Access to the organisation's rows is granted only after the membership check.
    """

    membership: Membership

    def check_permissions(self, request: Request) -> None:
        if request.user.is_authenticated:
            self.membership = self._get_membership()
            set_current_org(self.membership.organisation_id)
        super().check_permissions(request)

    def _get_membership(self) -> Membership:
        membership = (
            Membership.objects.select_related("organisation")
            .filter(organisation_id=self.kwargs["org_id"], user=self.current_user)
            .first()
        )
        if membership is None:
            # 404 rather than 403, so outsiders cannot learn which ids exist.
            raise Http404
        return membership


@extend_schema(tags=["organisations"])
class OrganisationListView(UserScopedView, generics.ListCreateAPIView[Membership]):
    """List the organisations you belong to, or create one and become its owner."""

    serializer_class = OrganisationSerializer
    queryset = Membership.objects.none()

    def get_queryset(self) -> QuerySet[Membership]:
        return Membership.objects.filter(user=self.current_user).select_related("organisation")

    def perform_create(self, serializer: BaseSerializer[Membership]) -> None:
        name = serializer.validated_data["organisation"]["name"]
        serializer.instance = create_organisation(name=name, owner=self.current_user)


@extend_schema(tags=["organisations"])
class OrganisationDetailView(OrganisationScopedView, generics.RetrieveAPIView[Membership]):
    """Show one organisation and your role in it."""

    serializer_class = OrganisationSerializer
    queryset = Membership.objects.none()

    def get_object(self) -> Membership:
        return self.membership


@extend_schema(tags=["organisations"])
class MemberListView(OrganisationScopedView, generics.ListAPIView[Membership]):
    """List the members of an organisation."""

    serializer_class = MemberSerializer
    queryset = Membership.objects.none()

    def get_queryset(self) -> QuerySet[Membership]:
        return Membership.objects.for_org(self.membership.organisation).select_related("user")
