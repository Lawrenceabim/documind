import time

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.tenancy.limits import OrganisationsPerDay, PerAddress, check_limits

from .models import User
from .serializers import (
    LoginSerializer,
    NewPasswordSerializer,
    PasswordResetSentSerializer,
    PasswordResetSerializer,
    SessionSerializer,
    SignUpSerializer,
)
from .services import set_new_password
from .sign_up import create_account, delete_account, delete_expired_accounts
from .tasks import send_password_reset_task, send_sign_up_task
from .throttling import (
    PasswordResetsPerHour,
    SignInsPerMinute,
    SignUpsPerDayOnSite,
    SignUpsPerDayPerAddress,
    SignUpsPerHour,
)


class NoEmail(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "This site cannot send emails, so passwords cannot be reset here."


class EmailNotSent(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "The email could not be sent. Try again in a few minutes."


def _session(user: User | None) -> Response:
    return Response(
        SessionSerializer(
            {
                "user": user,
                "demo_available": bool(settings.DEMO_EMAIL),
                "sign_up_available": settings.SIGN_UP_ENABLED,
                "contact_email": settings.CONTACT_EMAIL or None,
                "limits": {
                    "max_upload_bytes": settings.MAX_UPLOAD_BYTES,
                    "max_passages": settings.MAX_PASSAGES_PER_DOCUMENT or None,
                    "max_documents": settings.MAX_DOCUMENTS_PER_ORGANISATION or None,
                    "account_days": settings.ACCOUNT_DAYS or None,
                    "can_add_organisations": OrganisationsPerDay.limit() > 0,
                },
            }
        ).data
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
        start = time.monotonic()
        send_password_reset_task.delay(body.validated_data["email"])
        if settings.CELERY_TASK_ALWAYS_EAGER:  # no worker, so that was done here
            time.sleep(max(0.0, start + settings.PASSWORD_RESET_SECONDS - time.monotonic()))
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


@extend_schema(tags=["sign in"])
class SignUpView(_SignedOutView):
    throttle_classes = (
        PerAddress,
        SignUpsPerHour,
        SignUpsPerDayPerAddress,
        SignUpsPerDayOnSite,
    )

    @extend_schema(request=SignUpSerializer, responses={202: PasswordResetSentSerializer})
    def post(self, request: Request) -> Response:
        """Email a link for making an account.

        The response is the same whether or not the email already has one.
        """
        SessionAuthentication().enforce_csrf(request)
        if not settings.SIGN_UP_ENABLED:
            raise NotFound("There is no public sign-up here.")
        body = SignUpSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        result = send_sign_up_task.delay(body.validated_data["email"])
        # Everybody gets an email, so this does not say who has an account.
        if settings.CELERY_TASK_ALWAYS_EAGER and result.failed():
            raise EmailNotSent
        sent = PasswordResetSentSerializer({"test_inbox": settings.TEST_INBOX_URL or None})
        return Response(sent.data, status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["sign in"])
class ConfirmSignUpView(_SignedOutView):
    throttle_classes = (PerAddress,)

    @extend_schema(request=NewPasswordSerializer, responses={201: SessionSerializer})
    def post(self, request: Request) -> Response:
        """Make the account with the token from the email, and sign in."""
        # Otherwise another site could sign a visitor in to an account of the attacker.
        SessionAuthentication().enforce_csrf(request)
        if not settings.SIGN_UP_ENABLED:
            raise NotFound("There is no public sign-up here.")
        body = NewPasswordSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        user = create_account(body.validated_data["token"], body.validated_data["password"])
        login(request._request, user)
        response = _session(user)
        response.status_code = status.HTTP_201_CREATED
        return response


@extend_schema(tags=["sign in"])
class AccountView(APIView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request) -> Response:
        """Delete your account at once, with all documents that only you can see.

        This cannot be undone.
        """
        user = request.user
        if not isinstance(user, User) or user.is_demo or user.is_staff or user.is_superuser:
            raise PermissionDenied("This account cannot be deleted here.")
        delete_account(user.id)
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(exclude=True)
class ExpiredAccountsView(_SignedOutView):
    """Deletes what is due. A schedule calls it (vercel.json), but it is safe for anybody to."""

    authentication_classes = ()
    throttle_classes = (PerAddress,)

    def post(self, request: Request) -> Response:
        delete_expired_accounts()
        return Response(status=status.HTTP_204_NO_CONTENT)
