import hashlib
import secrets
import uuid
from typing import ClassVar, Self

from django.conf import settings
from django.db import models


class Organisation(models.Model):
    """A tenant. Everything a customer stores belongs to exactly one organisation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class TenantQuerySet[M: models.Model](models.QuerySet[M]):
    def for_org(self, organisation: Organisation) -> Self:
        return self.filter(organisation=organisation)


class TenantOwnedModel(models.Model):
    """Base for every table that belongs to an organisation.

    The table's migration must also call `enable_rls`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Role(models.TextChoices):
    OWNER = "owner", "Owner"
    EDITOR = "editor", "Editor"
    VIEWER = "viewer", "Viewer"


class Membership(TenantOwnedModel):
    """Links a user to an organisation with a role."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=10, choices=Role.choices)

    objects = TenantQuerySet["Membership"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["organisation", "user"], name="membership_unique"),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="membership_role_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} is {self.role} of {self.organisation_id}"


class ApiKey(TenantOwnedModel):
    """Lets a program use the API for one organisation, or for one knowledge base in it.

    Only a hash is stored, so the key itself can be shown just once, when it is created.
    """

    class Access(models.TextChoices):
        READ = "read", "Read"
        WRITE = "write", "Read and write"

    KEY_START = "documind_"
    PREFIX_LENGTH = len(KEY_START) + 8

    name = models.CharField(max_length=80)
    access = models.CharField(max_length=5, choices=Access.choices)
    # Empty means every knowledge base in the organisation.
    knowledge_base = models.ForeignKey(
        "knowledge.KnowledgeBase",
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    # The first characters, so that people can tell which key is which.
    prefix = models.CharField(max_length=PREFIX_LENGTH)
    key_hash = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="+", null=True
    )
    last_used_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

    objects = TenantQuerySet["ApiKey"].as_manager()

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(access__in=["read", "write"]), name="api_key_access_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}...)"

    @classmethod
    def generate_token(cls) -> str:
        return cls.KEY_START + secrets.token_urlsafe(32)

    @staticmethod
    def hash_token(token: str) -> str:
        # A fast hash is right here. Slow ones protect passwords, which can be guessed.
        # A key is 256 random bits, so there is nothing to guess.
        return hashlib.sha256(token.encode()).hexdigest()

    @property
    def role(self) -> Role:
        """The role this key has the rights of. Never owner, so a key cannot make keys."""
        return Role.EDITOR if self.access == self.Access.WRITE else Role.VIEWER
