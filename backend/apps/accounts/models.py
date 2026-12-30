import uuid
from datetime import datetime, timedelta
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


class UserManager(BaseUserManager["User"]):
    """Creates users identified by email. Emails are always stored lowercase."""

    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> "User":
        if not email:
            raise ValueError("An email address is required")
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> "User":
        return self.create_user(
            email, password, **{**extra, "is_staff": True, "is_superuser": True}
        )

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email=(username or "").strip().lower())


class User(AbstractUser):
    """A person who can sign in.

    Users are global, not tenant-owned: one person can belong to several
    organisations, and sign-in has to find them before any tenant is known.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None  # type: ignore[assignment]
    email = models.EmailField("email address", unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    objects: ClassVar[UserManager] = UserManager()

    class Meta(AbstractUser.Meta):
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Otherwise A@x.com and a@x.com could be two different accounts.
            models.CheckConstraint(
                condition=models.Q(email=Lower(models.F("email"))), name="user_email_lowercase"
            ),
        ]

    def __str__(self) -> str:
        return self.email

    @property
    def is_demo(self) -> bool:
        """Whether this is the account that all visitors of the public demo share."""
        return bool(settings.DEMO_EMAIL) and self.email == settings.DEMO_EMAIL

    @property
    def is_site_owner(self) -> bool:
        """Safe to trust, because nobody gets an account without opening a link in its inbox."""
        return bool(settings.OWNER_EMAIL) and self.email == settings.OWNER_EMAIL

    @property
    def expires_at(self) -> datetime | None:
        """When the account is deleted. Null if it stays."""
        if not settings.ACCOUNT_DAYS or self.is_staff or self.is_superuser or self.is_demo:
            return None
        return self.date_joined + timedelta(days=settings.ACCOUNT_DAYS)

    def clean(self) -> None:
        super().clean()
        self.email = self.email.lower()
