import uuid

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as InvalidPassword
from django.core.mail import send_mail
from django.db import transaction
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import ValidationError

from .models import User

_EMAIL = """Hello,

Somebody asked for a new DocuMind password for {email}. To choose one, open this link:

{link}

The link works once, for {minutes} minutes. If this was not you, ignore this email. Your
password stays as it is.
"""


def send_password_reset(email: str) -> None:
    """Email a reset link, if there is an active account with a password."""
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if user is None or not user.has_usable_password():
        return
    token = f"{urlsafe_base64_encode(user.pk.bytes)}.{default_token_generator.make_token(user)}"
    # The address comes from the settings and not from the request, whose Host header an
    # attacker could choose. Browsers do not send the part after # to any server, so the
    # token stays out of logs.
    link = f"{settings.SITE_URL}/reset-password#{token}"
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    send_mail(
        "Choose a new DocuMind password",
        _EMAIL.format(email=user.email, link=link, minutes=minutes),
        None,
        [user.email],
    )


@transaction.atomic
def set_new_password(token: str, password: str) -> None:
    """Change the password. That makes the token invalid and ends all of the user's sessions."""
    user_id, _, secret = token.partition(".")
    try:
        # Locked, so two requests cannot use one link at the same moment.
        user = User.objects.select_for_update().get(pk=_uuid_from(user_id), is_active=True)
    except (User.DoesNotExist, ValueError):
        user = None
    if user is None or not default_token_generator.check_token(user, secret):
        raise ValidationError(
            {"detail": "This link has expired or was already used. Ask for a new one."}
        )
    try:
        validate_password(password, user)
    except InvalidPassword as problem:
        raise ValidationError({"password": problem.messages}) from problem
    user.set_password(password)
    user.save(update_fields=["password"])


def _uuid_from(text: str) -> uuid.UUID:
    return uuid.UUID(bytes=urlsafe_base64_decode(text))
