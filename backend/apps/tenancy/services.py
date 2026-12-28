from datetime import timedelta
from typing import TYPE_CHECKING

from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User

from .context import tenant_context
from .models import ApiKey, Membership, Organisation, Role

if TYPE_CHECKING:
    from apps.knowledge.models import KnowledgeBase


def create_organisation(*, name: str, owner: User) -> Membership:
    """Create an organisation and make its creator the first owner."""
    organisation = Organisation(name=name)
    # The id is generated in Python, so the context can be set before the insert.
    # The database would otherwise reject the new row.
    with tenant_context(organisation.id):
        organisation.save(force_insert=True)
        return Membership.objects.create(organisation=organisation, user=owner, role=Role.OWNER)


def create_api_key(
    *,
    organisation: Organisation,
    created_by: User,
    name: str,
    access: str,
    knowledge_base: "KnowledgeBase | None" = None,
) -> tuple[ApiKey, str]:
    """Create a key. Returns it with the secret token, which cannot be read again later."""
    token = ApiKey.generate_token()
    key = ApiKey.objects.create(
        organisation=organisation,
        created_by=created_by,
        name=name,
        access=access,
        knowledge_base=knowledge_base,
        prefix=token[: ApiKey.PREFIX_LENGTH],
        key_hash=ApiKey.hash_token(token),
    )
    return key, token


def revoke_api_key(key: ApiKey) -> None:
    """Stop a key from working. The row stays, as a record that the key existed."""
    if key.revoked_at is None:
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])


def record_api_key_use(key: ApiKey) -> None:
    """Remember when a key was last used, at most once a minute to save writes."""
    now = timezone.now()
    stale = Q(last_used_at=None) | Q(last_used_at__lt=now - timedelta(minutes=1))
    with tenant_context(key.organisation_id):
        ApiKey.objects.filter(stale, pk=key.pk).update(last_used_at=now)
