from django.contrib.auth.models import AnonymousUser
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from .context import set_current_key_hash
from .models import ApiKey


class ApiKeyCaller(AnonymousUser):
    """Stands in for `request.user` when a program calls the API. There is no person."""

    @property
    def is_authenticated(self) -> bool:  # type: ignore[override]
        return True


class ApiKeyAuthentication(BaseAuthentication):
    """Accepts `Authorization: Bearer documind_...`. The key becomes `request.auth`.

    Works only on `OrganisationScopedView`, which checks what the key may reach.
    """

    def authenticate(self, request: Request) -> tuple[ApiKeyCaller, ApiKey] | None:
        scheme, _, token = get_authorization_header(request).partition(b" ")
        if scheme.lower() != b"bearer":
            return None
        key_hash = ApiKey.hash_token(token.strip().decode("latin-1"))
        set_current_key_hash(key_hash)
        key = ApiKey.objects.filter(key_hash=key_hash, revoked_at=None).first()
        if key is None:
            # One message for both cases, so a guess never learns that a key existed.
            raise AuthenticationFailed("This API key is not valid or has been revoked.")
        return ApiKeyCaller(), key

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"


class _ApiKeyScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    """Adds the "Authorize" button to the API docs."""

    target_class = ApiKeyAuthentication
    name = "ApiKey"

    def get_security_definition(self, auto_schema: object) -> dict[str, str]:
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "An API key, which starts with `documind_`.",
        }
