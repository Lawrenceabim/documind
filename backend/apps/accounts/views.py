from typing import NoReturn

from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .serializers import LoginSerializer, SessionSerializer
from .throttling import SignInsPerMinute


def _session(user: User | None) -> Response:
    return Response(SessionSerializer({"user": user}).data)


@extend_schema(tags=["sign in"])
class SessionView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=SessionSerializer)
    @method_decorator(ensure_csrf_cookie)
    def get(self, request: Request) -> Response:
        """Say who is signed in, and set the CSRF cookie that signing in needs."""
        return _session(request.user if isinstance(request.user, User) else None)


@extend_schema(tags=["sign in"])
class LoginView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (SignInsPerMinute,)

    def throttled(self, request: Request, wait: float) -> NoReturn:
        raise Throttled(wait, SignInsPerMinute().text())

    @extend_schema(request=LoginSerializer, responses=SessionSerializer)
    def post(self, request: Request) -> Response:
        """Sign in with an email and password. The session is kept in a cookie."""
        # DRF only checks CSRF for people who are already signed in. Without this, another
        # site could sign a visitor in to the attacker's account and collect their uploads.
        SessionAuthentication().enforce_csrf(request)
        credentials = LoginSerializer(data=request.data)
        credentials.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=credentials.validated_data["email"],
            password=credentials.validated_data["password"],
        )
        if not isinstance(user, User):
            # The same words for every cause, so nobody can find out who has an account.
            raise ValidationError({"detail": "The email or password is not right."})
        login(request._request, user)
        return _session(user)


@extend_schema(tags=["sign in"])
class LogoutView(APIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        """Sign out and delete the session."""
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)
