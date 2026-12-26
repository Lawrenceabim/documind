from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.knowledge.models import KnowledgeBase
from apps.tenancy.database import provision_app_role
from apps.tenancy.models import Membership, Organisation, Role

APP_ROLE = "documind_test_app"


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
