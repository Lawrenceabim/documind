from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.tenancy.limits import PerAddress, check_limits

from .models import User
from .serializers import (
    LoginSerializer,
    NewPasswordSerializer,
    PasswordResetSentSerializer,
    PasswordResetSerializer,
    SessionSerializer,
)
from .services import set_new_password
from .tasks import send_password_reset_task
from .throttling import PasswordResetsPerHour, SignInsPerMinute


class NoEmail(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "This site cannot send emails, so passwords cannot be reset here."


def _session(user: User | None) -> Response:
    return Response(
        SessionSerializer({"user": user, "demo_available": bool(settings.DEMO_EMAIL)}).data
    )


class _SignedOutView(APIView):
    """For people who cannot sign in yet."""

    permission_classes = (AllowAny,)

    def check_throttles(self, request: Request) -> None:
        check_limits(self.get_throttles(), request, self)


@extend_schema(tags=["sign in"])
class SessionView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=SessionSerializer)
    @method_decorator(ensure_csrf_cookie)
    def get(self, request: Request) -> Response:
        """Say who is signed in, and set the CSRF cookie that signing in needs."""
        return _session(request.user if isinstance(request.user, User) else None)


@extend_schema(tags=["sign in"])
class LoginView(_SignedOutView):
    throttle_classes = (SignInsPerMinute,)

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
class DemoView(_SignedOutView):
    throttle_classes = (PerAddress,)

    @extend_schema(request=None, responses=SessionSerializer)
    def post(self, request: Request) -> Response:
        """Sign in to the public demo, which needs no password and can only read."""
        SessionAuthentication().enforce_csrf(request)
        user = User.objects.filter(email=settings.DEMO_EMAIL, is_active=True).first()
        if not settings.DEMO_EMAIL or user is None:
            raise NotFound("There is no demo here.")
        login(request._request, user)
        return _session(user)


@extend_schema(tags=["sign in"])
class LogoutView(APIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        """Sign out and delete the session."""
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["sign in"])
class PasswordResetView(_SignedOutView):
    throttle_classes = (PerAddress, PasswordResetsPerHour)

    @extend_schema(request=PasswordResetSerializer, responses={202: PasswordResetSentSerializer})
    def post(self, request: Request) -> Response:
        """Email a link for choosing a new password.

        The response is the same whether or not the email has an account.
        """
        SessionAuthentication().enforce_csrf(request)
        if not settings.EMAIL_ENABLED:
            raise NoEmail
        body = PasswordResetSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        # The worker looks the account up. Doing it here would take longer for an email
        # that has one, and so give it away.
        send_password_reset_task.delay(body.validated_data["email"])
        sent = PasswordResetSentSerializer({"test_inbox": settings.TEST_INBOX_URL or None})
        return Response(sent.data, status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["sign in"])
class NewPasswordView(_SignedOutView):
    throttle_classes = (PerAddress,)

    @extend_schema(request=NewPasswordSerializer, responses={204: None})
    def post(self, request: Request) -> Response:
        """Choose a new password with the token from the email. This signs out every browser."""
        # No CSRF check: another site would need the token, and that is only in the email.
        body = NewPasswordSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        set_new_password(body.validated_data["token"], body.validated_data["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)
