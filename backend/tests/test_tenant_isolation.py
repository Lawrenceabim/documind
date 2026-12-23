"""Cross-tenant leak tests at the database layer.

These queries deliberately leave out the organisation filter, as a buggy view
would. Row-level security alone has to stop the leak.
"""

import uuid

import pytest
from django.apps import apps
from django.db import ProgrammingError, connection, transaction

from apps.knowledge.models import KnowledgeBase
from apps.tenancy.context import set_current_org, set_current_user, tenant_context
from apps.tenancy.database import bypasses_rls
from apps.tenancy.models import Membership, Organisation, Role, TenantOwnedModel

from .conftest import APP_ROLE, Tenant

pytestmark = pytest.mark.django_db


def test_every_tenant_table_has_row_level_security() -> None:
    tenant_models = [m for m in apps.get_models() if issubclass(m, TenantOwnedModel)]
    tables = {m._meta.db_table for m in tenant_models} | {Organisation._meta.db_table}
    with connection.cursor() as cursor:
        # Also catch tables that have the column but skipped the base class.
        cursor.execute(
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'organisation_id'"
        )
        tables |= {name for (name,) in cursor.fetchall()}
        cursor.execute(
            "SELECT c.relname FROM pg_class c WHERE c.relrowsecurity "
            "AND EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid)"
        )
        protected = {name for (name,) in cursor.fetchall()}

    assert len(tables) >= 3
    assert tables - protected == set()


def test_no_context_shows_nothing(acme: Tenant, app_role: None) -> None:
    assert KnowledgeBase.objects.count() == 0
    assert Membership.objects.count() == 0
    assert Organisation.objects.count() == 0


def test_unfiltered_queries_see_only_the_current_org(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    with tenant_context(acme.organisation.id):
        assert list(KnowledgeBase.objects.all()) == [acme.knowledge_base]
        assert [m.user_id for m in Membership.objects.all()] == [acme.owner.id]
        assert list(Organisation.objects.all()) == [acme.organisation]
        assert not KnowledgeBase.objects.filter(pk=globex.knowledge_base.pk).exists()


def test_cannot_change_or_delete_another_orgs_rows(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    with tenant_context(acme.organisation.id):
        theirs = KnowledgeBase.objects.filter(pk=globex.knowledge_base.pk)
        assert theirs.update(name="hijacked") == 0
        assert theirs.delete()[0] == 0
    with tenant_context(globex.organisation.id):
        assert KnowledgeBase.objects.get().name == "Policies"


def test_cannot_insert_or_move_rows_into_another_org(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    with tenant_context(acme.organisation.id):
        with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
            KnowledgeBase.objects.create(organisation=globex.organisation, name="planted")
        with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
            KnowledgeBase.objects.update(organisation=globex.organisation)


def test_user_context_alone_is_read_only(acme: Tenant, globex: Tenant, app_role: None) -> None:
    set_current_user(acme.owner.id)

    assert [m.organisation_id for m in Membership.objects.all()] == [acme.organisation.id]
    assert list(Organisation.objects.all()) == [acme.organisation]
    assert KnowledgeBase.objects.count() == 0
    assert Membership.objects.update(role=Role.VIEWER) == 0
    with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
        # Joining someone else's organisation must not be possible.
        Membership.objects.create(
            organisation=globex.organisation, user=acme.owner, role=Role.OWNER
        )


def test_nested_context_restores_the_outer_org(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    with tenant_context(acme.organisation.id):
        with tenant_context(globex.organisation.id):
            assert KnowledgeBase.objects.get() == globex.knowledge_base
        assert KnowledgeBase.objects.get() == acme.knowledge_base
        with pytest.raises(ZeroDivisionError), tenant_context(globex.organisation.id):
            raise ZeroDivisionError
        assert KnowledgeBase.objects.get() == acme.knowledge_base
    assert KnowledgeBase.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_context_does_not_survive_on_a_reused_connection(acme: Tenant, app_role: None) -> None:
    with transaction.atomic():
        set_current_user(acme.owner.id)
        set_current_org(acme.organisation.id)
        assert KnowledgeBase.objects.count() == 1

    # Same connection, next transaction: what a pooled connection would see.
    assert KnowledgeBase.objects.count() == 0
    assert Membership.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_context_outside_a_transaction_is_refused() -> None:
    with pytest.raises(RuntimeError, match="inside a transaction"):
        set_current_org(uuid.uuid4())


def test_app_role_is_restricted_and_the_owner_is_not() -> None:
    assert bypasses_rls(APP_ROLE) is False
    assert bypasses_rls() is True
