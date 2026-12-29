from typing import TYPE_CHECKING, cast

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from .models import ApiKey, Role

if TYPE_CHECKING:
    from .views import OrganisationScopedView


class IsOwner(BasePermission):
    message = "Only owners of this organisation can do this."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return cast("OrganisationScopedView", view).membership.role == Role.OWNER


class SignedInOrReadOnly(BasePermission):
    """For what a person should decide. API keys can only read."""

    message = "API keys cannot change this. Sign in to do it."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return request.method in SAFE_METHODS or not isinstance(request.auth, ApiKey)


class CanEditOrReadOnly(BasePermission):
    """Any member can read. Only owners and editors can write."""

    message = "Your role in this organisation is read-only."

    def has_permission(self, request: Request, view: APIView) -> bool:
        if request.method in SAFE_METHODS:
            return True
        membership = cast("OrganisationScopedView", view).membership
        return membership.role in {Role.OWNER, Role.EDITOR}
