"""API keys: who can make them, what they reach, and that they stop when revoked."""

import json
import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.db import ProgrammingError, transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.knowledge.models import KnowledgeBase
from apps.tenancy.context import set_current_key_hash
from apps.tenancy.models import ApiKey, Role
from apps.tenancy.services import create_api_key, revoke_api_key

from .conftest import Tenant, add_member, client_for, url

pytestmark = pytest.mark.django_db


def keys_url(tenant: Tenant, *args: uuid.UUID) -> str:
    name = "tenancy:api-key-detail" if args else "tenancy:api-key-list"
    return reverse(name, args=[tenant.organisation.id, *args])


def kb_list(tenant: Tenant) -> str:
    return reverse("knowledge:knowledge-base-list", args=[tenant.organisation.id])


def make_key(tenant: Tenant, access: str = "read", kb: KnowledgeBase | None = None) -> Any:
    return create_api_key(
        organisation=tenant.organisation,
        created_by=tenant.owner,
        name="script",
        access=access,
        knowledge_base=kb,
    )


def with_key(token: str) -> APIClient:
    # The CSRF check is on, because programs have no CSRF token.
    client = APIClient(enforce_csrf_checks=True)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def test_owner_creates_a_key_that_works_and_is_shown_once(acme: Tenant, app_role: None) -> None:
    created = acme.client.post(keys_url(acme), {"name": "Nightly import", "access": "write"})

    assert created.status_code == 201
    assert created["Cache-Control"] == "no-store"
    token = created.json()["key"]
    assert token.startswith(created.json()["prefix"])
    made = with_key(token).post(kb_list(acme), {"name": "From a script"})
    assert made.status_code == 201

    listed = acme.client.get(keys_url(acme))
    assert [row["name"] for row in listed.json()["results"]] == ["Nightly import"]
    assert listed.json()["results"][0]["created_by"] == acme.owner.email
    assert token not in listed.content.decode()


def test_only_a_hash_is_stored(acme: Tenant) -> None:
    _, token = make_key(acme)
    assert token not in json.dumps(list(ApiKey.objects.values()), default=str)


@pytest.mark.parametrize("role", [Role.EDITOR, Role.VIEWER])
def test_only_owners_manage_keys(acme: Tenant, request: pytest.FixtureRequest, role: Role) -> None:
    key, _ = make_key(acme)
    client = client_for(add_member(acme.organisation, "colleague@acme.example", role))
    request.getfixturevalue("app_role")

    assert client.get(keys_url(acme)).status_code == 403
    assert client.post(keys_url(acme), {"name": "x", "access": "read"}).status_code == 403
    assert client.delete(keys_url(acme, key.id)).status_code == 403


def test_a_key_cannot_make_keys_or_list_members(
    acme: Tenant, request: pytest.FixtureRequest
) -> None:
    client = with_key(make_key(acme, "write")[1])
    request.getfixturevalue("app_role")

    assert client.get(keys_url(acme)).status_code == 403
    assert client.post(keys_url(acme), {"name": "x", "access": "write"}).status_code == 403
    members = reverse("tenancy:member-list", args=[acme.organisation.id])
    assert client.get(members).status_code == 403
    assert client.get(reverse("tenancy:organisation-list")).status_code == 403


def test_read_key_can_read_and_search_but_not_change_anything(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    document_id = upload(acme).json()["id"]
    client = with_key(make_key(acme)[1])
    request.getfixturevalue("app_role")

    found = client.get(url(acme, "search"), {"q": "refund"})
    assert (found.status_code, len(found.json()["results"])) == (200, 1)
    assert client.post(kb_list(acme), {"name": "x"}).status_code == 403
    assert client.post(url(acme, "document-list")).status_code == 403
    assert client.delete(url(acme, "document-detail", document_id)).status_code == 403


def test_key_of_one_organisation_sees_nothing_of_another(
    acme: Tenant, globex: Tenant, request: pytest.FixtureRequest
) -> None:
    client = with_key(make_key(acme, "write")[1])
    request.getfixturevalue("app_role")

    for address in (kb_list(globex), url(globex, "document-list"), keys_url(globex)):
        assert client.get(address).status_code == 404
    mixed = reverse("knowledge:search", args=[acme.organisation.id, globex.knowledge_base.id])
    assert client.get(mixed, {"q": "refund"}).status_code == 404


def test_key_for_one_knowledge_base_is_locked_inside_it(
    acme: Tenant, request: pytest.FixtureRequest
) -> None:
    other = KnowledgeBase.objects.create(organisation=acme.organisation, name="Salaries")
    client = with_key(make_key(acme, "write", acme.knowledge_base)[1])
    request.getfixturevalue("app_role")

    assert client.get(url(acme, "document-list")).status_code == 200
    assert client.get(url(acme, "document-list", kb=other)).status_code == 404
    assert client.get(url(acme, "search", kb=other), {"q": "pay"}).status_code == 404
    # A list would reveal the other knowledge bases.
    assert client.get(kb_list(acme)).status_code == 403
    assert client.post(kb_list(acme), {"name": "x"}).status_code == 403


@pytest.mark.parametrize("is_limited", [True, False])
def test_no_key_can_rename_or_delete_a_knowledge_base(
    acme: Tenant, request: pytest.FixtureRequest, is_limited: bool
) -> None:
    KnowledgeBase.objects.create(organisation=acme.organisation, name="Salaries")
    client = with_key(make_key(acme, "write", acme.knowledge_base if is_limited else None)[1])
    request.getfixturevalue("app_role")
    detail = url(acme, "knowledge-base-detail")

    assert client.get(detail).status_code == 200
    # The same answer for a taken name and a free one.
    for name in ("Salaries", "Free"):
        assert client.patch(detail, {"name": name}).status_code == 403
    assert client.delete(detail).status_code == 403


def test_a_key_for_one_knowledge_base_ends_with_it(
    acme: Tenant, request: pytest.FixtureRequest
) -> None:
    """It must not turn into a key for the whole organisation."""
    client = with_key(make_key(acme, "write", acme.knowledge_base)[1])
    request.getfixturevalue("app_role")

    assert acme.client.delete(url(acme, "knowledge-base-detail")).status_code == 204
    assert client.get(url(acme, "document-list")).status_code == 401


def test_key_cannot_be_limited_to_another_orgs_knowledge_base(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    def create(kb_id: uuid.UUID) -> Any:
        body = {"name": "x", "access": "read", "knowledge_base": str(kb_id)}
        response = acme.client.post(keys_url(acme), body)
        return response.status_code, response.json()

    missing = uuid.uuid4()
    status, error = create(globex.knowledge_base.id)
    assert status == 400
    assert json.dumps(error).replace(str(globex.knowledge_base.id), "") == json.dumps(
        create(missing)[1]
    ).replace(str(missing), "")
    assert create(acme.knowledge_base.id)[0] == 201


def test_revoked_key_stops_at_once_and_stays_listed(acme: Tenant, app_role: None) -> None:
    created = acme.client.post(keys_url(acme), {"name": "x", "access": "read"}).json()
    client = with_key(created["key"])
    assert client.get(kb_list(acme)).status_code == 200

    assert acme.client.delete(keys_url(acme, created["id"])).status_code == 204

    refused = client.get(kb_list(acme))
    assert (refused.status_code, refused["WWW-Authenticate"]) == (401, "Bearer")
    assert acme.client.get(keys_url(acme)).json()["results"][0]["revoked_at"]


@pytest.mark.parametrize("token", ["documind_wrong", "", "caf\xe9"])
def test_bad_key_is_refused_even_with_a_valid_session(
    acme: Tenant, app_role: None, token: str
) -> None:
    client = acme.client
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get(kb_list(acme)).status_code == 401


def test_key_wins_over_a_session_in_the_same_request(
    acme: Tenant, request: pytest.FixtureRequest
) -> None:
    """In the docs page an owner is signed in and also tries out a read key."""
    client = acme.client
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_key(acme)[1]}")
    request.getfixturevalue("app_role")
    assert client.post(kb_list(acme), {"name": "x"}).status_code == 403


def test_last_use_is_recorded_at_most_once_a_minute(
    acme: Tenant, request: pytest.FixtureRequest, django_capture_on_commit_callbacks: Any
) -> None:
    key, token = make_key(acme)
    request.getfixturevalue("app_role")

    def use() -> Any:
        with django_capture_on_commit_callbacks(execute=True):
            assert with_key(token).get(kb_list(acme)).status_code == 200
        return acme.client.get(keys_url(acme)).json()["results"][0]["last_used_at"]

    first = use()
    assert first is not None
    assert use() == first
    with transaction.atomic():
        from apps.tenancy.context import tenant_context

        with tenant_context(acme.organisation.id):
            ApiKey.objects.filter(pk=key.pk).update(
                last_used_at=timezone.now() - timedelta(minutes=2)
            )
    assert use() > first


def test_database_shows_only_the_presented_key_and_only_for_reading(
    acme: Tenant, globex: Tenant, request: pytest.FixtureRequest
) -> None:
    key, _ = make_key(acme)
    make_key(acme)
    make_key(globex)
    request.getfixturevalue("app_role")

    assert ApiKey.objects.count() == 0
    set_current_key_hash(key.key_hash)
    assert list(ApiKey.objects.all()) == [key]
    assert ApiKey.objects.update(access="write") == 0
    assert ApiKey.objects.all().delete()[0] == 0
    with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
        make_key(globex)


def test_revoking_twice_keeps_the_first_date(acme: Tenant) -> None:
    key, _ = make_key(acme)
    revoke_api_key(key)
    first = key.revoked_at
    revoke_api_key(key)
    assert key.revoked_at == first


def test_docs_page_offers_api_keys_only_where_they_work() -> None:
    schema = APIClient().get(reverse("schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json")
    body = schema.json()
    assert body["components"]["securitySchemes"]["ApiKey"]["scheme"] == "bearer"
    organisations = body["paths"]["/api/v1/organisations/"]["get"]["security"]
    assert organisations == [{"cookieAuth": []}]
