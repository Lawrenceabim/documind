"""Making an account, and deleting it with everything in it (ADR 0019)."""

import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.backends.db import SessionStore
from django.core import signing
from django.core.exceptions import ValidationError as InvalidPassword
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.knowledge.models import KnowledgeBase
from apps.knowledge.services import delete_knowledge_base
from apps.tenancy.context import set_current_user, tenant_context
from apps.tenancy.models import ApiKey, Membership, Organisation
from apps.tenancy.services import create_organisation

from .models import User

logger = logging.getLogger(__name__)

_SALT = "accounts.sign-up"
_LINK_SECONDS = 60 * 60

_CONFIRM = """Hello,

Somebody asked for a DocuMind account for {email}. To choose a password, open this link:

{site}/confirm#{token}

The link works for {minutes} minutes. If this was not you, ignore this email. There is no
account until somebody opens the link.
"""

_KNOWN = """Hello,

Somebody asked for a DocuMind account for {email}, but there already is one. Sign in here:

{site}/login

If you forgot your password, choose a new one here:

{site}/forgot-password

If this was not you, ignore this email.
"""


def send_sign_up(email: str) -> None:
    """Email a link for making an account.

    Nothing is stored until it is opened. Somebody who has an account gets an email too, so
    the website never has to say who has one.
    """
    email = email.strip().lower()
    if User.objects.filter(email=email).exists():
        subject, text = "You already have a DocuMind account", _KNOWN
    else:
        subject, text = "Confirm your email for DocuMind", _CONFIRM
    body = text.format(
        email=email,
        site=settings.SITE_URL,  # not from the request, see send_password_reset
        token=signing.dumps(email, salt=_SALT),
        minutes=_LINK_SECONDS // 60,
    )
    send_mail(subject, body, None, [email])


def create_account(token: str, password: str) -> User:
    """Make the account that a link is for, with a place for its first document."""
    try:
        email = signing.loads(token, salt=_SALT, max_age=_LINK_SECONDS)
    except signing.BadSignature:
        raise ValidationError(
            {"detail": "This link has expired or is not complete. Sign up again to get a new one."}
        ) from None
    used = ValidationError({"detail": "This link was already used. You can sign in."})
    if User.objects.filter(email=email).exists():
        raise used
    try:
        validate_password(password, User(email=email))
    except InvalidPassword as problem:
        raise ValidationError({"password": problem.messages}) from problem
    try:
        with transaction.atomic():
            user = User.objects.create_user(email, password)
            organisation = create_organisation(name="My space", owner=user).organisation
            with tenant_context(organisation.id):
                KnowledgeBase.objects.create(organisation=organisation, name="My documents")
    except IntegrityError:  # the same link, opened twice at the same moment
        raise used from None
    return user


@transaction.atomic
def delete_account(user_id: uuid.UUID) -> None:
    """Delete a person, and every organisation that nobody else belongs to."""
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if user is None:
        return
    set_current_user(user.id)  # the database only shows memberships to their own user
    for org_id in list(
        Membership.objects.filter(user=user).values_list("organisation_id", flat=True)
    ):
        with tenant_context(org_id):
            members = Membership.objects.filter(organisation_id=org_id)
            if members.exclude(user=user).exists():
                ApiKey.objects.filter(created_by=user).update(created_by=None)
                members.filter(user=user).delete()
                continue
            for knowledge_base in KnowledgeBase.objects.filter(organisation_id=org_id):
                delete_knowledge_base(knowledge_base)
            Organisation.objects.get(pk=org_id).delete()
    user.delete()


def delete_expired_accounts() -> int:
    """Delete the accounts that are older than ACCOUNT_DAYS. Returns how many."""
    SessionStore.clear_expired()
    if not settings.ACCOUNT_DAYS:
        return 0
    before = timezone.now() - timedelta(days=settings.ACCOUNT_DAYS)
    count = 0
    for user in User.objects.filter(date_joined__lte=before):
        if user.expires_at is None:
            continue
        try:
            delete_account(user.id)
            count += 1
        except Exception:
            # The others should not have to stay because of one.
            logger.exception("Could not delete the expired account %s", user.id)
    return count
