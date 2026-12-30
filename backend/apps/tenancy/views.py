from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar, cast

from django.db import transaction
from django.db.models import QuerySet
from django.http import Http404, HttpRequest
from django.http.response import HttpResponseBase
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import generics, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from apps.accounts.models import User

from .authentication import ApiKeyAuthentication
from .context import set_current_org, set_current_user
from .limits import (
    AnswersPerDay,
    DemoAnswersPerDay,
    OrganisationsPerDay,
    PerAddress,
    PerCaller,
    UploadsPerDay,
    check_limits,
)
from .models import ApiKey, Membership, Organisation
from .permissions import IsOwner
from .serializers import (
    ApiKeySerializer,
    CreatedApiKeySerializer,
    MemberSerializer,
    NewApiKeySerializer,
    OrganisationSerializer,
    UsageSerializer,
)
from .services import create_api_key, create_organisation, record_api_key_use, revoke_api_key


class UserScopedView(APIView):
    """Runs the whole request in one transaction, as the signed-in user.

    The database then shows only that user's memberships and organisations.

    A view that waits for something slow sets `one_transaction` to False. Signing in and
    the permission checks then get a short transaction of their own, and the view must
    use `tenant_context` for its queries.
    """

    one_transaction = True
    # Closed by default: strangers share the demo account, so it can only read.
    allows_demo_changes: ClassVar[bool] = False
    throttle_classes: tuple[type[BaseThrottle], ...] = (PerCaller,)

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
        check_limits([PerAddress()], request, self)
        super().perform_authentication(request)
        if isinstance(request.user, User):
            set_current_user(request.user.id)

    def check_throttles(self, request: Request) -> None:
        check_limits(self.get_throttles(), request, self)

    def check_permissions(self, request: Request) -> None:
        if (
            isinstance(request.user, User)
            and request.user.is_demo
            and request.method not in SAFE_METHODS
            and not self.allows_demo_changes
        ):
            self.permission_denied(request, "The demo is read-only.")
        super().check_permissions(request)

    @property
    def current_user(self) -> User:
        return cast(User, self.request.user)


class OrganisationScopedView(UserScopedView):
    """Base for every endpoint under /organisations/{org_id}/.

    Access to the organisation's rows is granted only after the membership check.
    """

    authentication_classes = (ApiKeyAuthentication, SessionAuthentication)
    # Closed by default: a view has to opt in to be usable with an API key.
    allows_api_keys: ClassVar[bool] = False

    # What the caller may do here. For an API key it is not a row in the database: it
    # carries the key's organisation and the role with the same rights.
    membership: Membership

    def get_authenticate_header(self, request: Request) -> str | None:  # type: ignore[override]
        # A bad API key gets 401. A browser that is not signed in keeps getting 403.
        if "Authorization" in request.headers:
            return super().get_authenticate_header(request)
        return None

    def check_permissions(self, request: Request) -> None:
        if request.user.is_authenticated:
            key = request.auth if isinstance(request.auth, ApiKey) else None
            self.membership = self._membership_for_key(key) if key else self._get_membership()
            set_current_org(self.membership.organisation_id)
            if key:
                # Loaded now, because a view may use it after this transaction has ended.
                self.membership.organisation = Organisation.objects.get(pk=key.organisation_id)
                self._check_key_scope(key)
                transaction.on_commit(lambda: record_api_key_use(key))
        super().check_permissions(request)

    def _membership_for_key(self, key: ApiKey) -> Membership:
        if key.organisation_id != self.kwargs["org_id"]:
            raise Http404
        return Membership(organisation_id=key.organisation_id, role=key.role)

    def _check_key_scope(self, key: ApiKey) -> None:
        if not self.allows_api_keys:
            self.permission_denied(
                self.request, "API keys cannot be used here. Sign in to do this."
            )
        if key.knowledge_base_id is None:
            return
        if "kb_id" not in self.kwargs:
            self.permission_denied(
                self.request, "This API key only works inside its own knowledge base."
            )
        if self.kwargs["kb_id"] != key.knowledge_base_id:
            raise Http404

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
    throttle_classes = (*UserScopedView.throttle_classes, OrganisationsPerDay)

    def get_queryset(self) -> QuerySet[Membership]:
        return Membership.objects.filter(user=self.current_user).select_related("organisation")

    def perform_create(self, serializer: BaseSerializer[Membership]) -> None:
        name = serializer.validated_data["organisation"]["name"]
        serializer.instance = create_organisation(name=name, owner=self.current_user)


@extend_schema(tags=["organisations"])
class OrganisationDetailView(OrganisationScopedView, generics.RetrieveAPIView[Membership]):
    """Show one organisation and your role in it."""

    allows_api_keys = True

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


class _ApiKeyView(OrganisationScopedView, generics.GenericAPIView[ApiKey]):
    permission_classes = (IsAuthenticated, IsOwner)
    serializer_class = ApiKeySerializer
    queryset = ApiKey.objects.none()

    def get_queryset(self) -> QuerySet[ApiKey]:
        return ApiKey.objects.for_org(self.membership.organisation).select_related("created_by")


@extend_schema(tags=["API keys"])
class ApiKeyListView(_ApiKeyView, generics.ListAPIView[ApiKey]):
    """List an organisation's API keys, including revoked ones (owners only)."""

    @extend_schema(
        request=NewApiKeySerializer,
        responses={201: CreatedApiKeySerializer},
        examples=[
            OpenApiExample(
                "Read-only key",
                value={"name": "My script", "access": "read"},
                request_only=True,
            )
        ],
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create an API key (owners only).

        The response contains the secret `key`. It is shown only this once. Programs send it
        as `Authorization: Bearer <key>`.

        A `read` key can search. A `write` key can also create knowledge bases, and upload and
        delete documents. No key can manage members or other keys.
        """
        organisation = self.membership.organisation
        new = NewApiKeySerializer(data=request.data, context={"organisation": organisation})
        new.is_valid(raise_exception=True)
        key, token = create_api_key(
            organisation=organisation, created_by=self.current_user, **new.validated_data
        )
        return Response(
            {**ApiKeySerializer(key).data, "key": token},
            status=status.HTTP_201_CREATED,
            headers={"Cache-Control": "no-store"},
        )


@extend_schema(tags=["API keys"])
class ApiKeyDetailView(_ApiKeyView, generics.DestroyAPIView[ApiKey]):
    """Revoke an API key (owners only). It stops working at once and cannot be restored."""

    lookup_url_kwarg = "key_id"

    def perform_destroy(self, instance: ApiKey) -> None:
        revoke_api_key(instance)


class UsageView(OrganisationScopedView):
    allows_api_keys = True

    @extend_schema(tags=["organisations"], responses=UsageSerializer)
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show how much of today's limits the organisation has used."""
        subject = str(self.membership.organisation_id)
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        is_demo = isinstance(request.user, User) and request.user.is_demo
        answers = DemoAnswersPerDay if is_demo else AnswersPerDay
        usage: dict[str, dict[str, int | None]] = {
            name: {"used": limit.used(subject), "limit": limit.limit()}
            for name, limit in (("uploads", UploadsPerDay), ("answers", answers))
        }
        if isinstance(request.user, User) and request.user.is_site_owner:
            usage["answers"] = {"used": AnswersPerDay.asked(subject), "limit": None}
        resets_at = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=UTC)
        return Response(UsageSerializer({**usage, "resets_at": resets_at}).data)
