from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.knowledge.models import KnowledgeBase
from apps.tenancy.database import provision_app_role
from apps.tenancy.models import Membership, Organisation, Role

APP_ROLE = "documind_test_app"
REFUNDS = "Customers can return damaged goods within 30 days for a full refund."


@dataclass
class Tenant:
    organisation: Organisation
    owner: User
    knowledge_base: KnowledgeBase

    @property
    def client(self) -> APIClient:
        return client_for(self.owner)


def client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def browser() -> APIClient:
    """Checks CSRF like a real request. The test client skips that by default."""
    return APIClient(enforce_csrf_checks=True)


def add_member(organisation: Organisation, email: str, role: Role) -> User:
    user = User.objects.create_user(email)
    Membership.objects.create(organisation=organisation, user=user, role=role)
    return user


def make_tenant(name: str) -> Tenant:
    """Near-identical tenants, so a leak cannot hide behind different data."""
    organisation = Organisation.objects.create(name=name)
    owner = add_member(organisation, f"owner@{name}.example", Role.OWNER)
    knowledge_base = KnowledgeBase.objects.create(organisation=organisation, name="Policies")
    return Tenant(organisation, owner, knowledge_base)


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: None, django_db_blocker: pytest.FixtureRequest) -> None:
    with django_db_blocker.unblock():  # type: ignore[attr-defined]
        provision_app_role(APP_ROLE, "test-only")


@pytest.fixture(autouse=True)
def fresh_usage_counters() -> None:
    cache.clear()  # in memory during tests


@pytest.fixture
def acme(db: None) -> Tenant:
    return make_tenant("acme")


@pytest.fixture
def globex(db: None) -> Tenant:
    return make_tenant("globex")


@pytest.fixture
def app_role(db: None) -> Iterator[None]:
    """Switch to the restricted role, as in production.

    Tests connect as the table owner, which Postgres exempts from row-level
    security. Request this after the fixtures that create data.
    """
    with connection.cursor() as cursor:
        cursor.execute(f"SET ROLE {APP_ROLE}")
    yield
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")


# --- Documents ----------------------------------------------------------------


@pytest.fixture(autouse=True)
def storage(settings: Any, tmp_path: Path) -> Path:
    settings.MEDIA_ROOT = str(tmp_path)
    return tmp_path


def url(tenant: Tenant, name: str, *args: Any, kb: KnowledgeBase | None = None) -> str:
    kb_id = (kb or tenant.knowledge_base).id
    return reverse(f"knowledge:{name}", args=[tenant.organisation.id, kb_id, *args])


@pytest.fixture
def upload(django_capture_on_commit_callbacks: Any) -> Any:
    def _upload(tenant: Tenant, content: str | bytes = REFUNDS, name: str = "policy.txt") -> Any:
        data = content.encode() if isinstance(content, str) else content
        with django_capture_on_commit_callbacks(execute=True):
            return tenant.client.post(
                url(tenant, "document-list"), {"file": SimpleUploadedFile(name, data)}
            )

    return _upload


def search(tenant: Tenant, q: str, **params: Any) -> list[dict[str, Any]]:
    response = tenant.client.get(url(tenant, "search"), {"q": q, **params})
    assert response.status_code == 200, response.content
    return response.json()["results"]


def files(storage: Path) -> list[Path]:
    return [path for path in storage.rglob("*") if path.is_file()]
