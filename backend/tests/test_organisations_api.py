"""The same isolation seen from outside, over HTTP, plus roles."""

import json
import uuid
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.knowledge.models import Chunk, Document, KnowledgeBase
from apps.tenancy.context import tenant_context
from apps.tenancy.models import Membership, Organisation, Role

from .conftest import Tenant, add_member, client_for, files
from .conftest import url as kb_url

pytestmark = pytest.mark.django_db


def kb_list(org_id: uuid.UUID) -> str:
    return reverse("knowledge:knowledge-base-list", args=[org_id])


def org_urls(tenant: Tenant) -> list[str]:
    org_id = tenant.organisation.id
    return [
        reverse("tenancy:organisation-detail", args=[org_id]),
        reverse("tenancy:member-list", args=[org_id]),
        kb_list(org_id),
        reverse("knowledge:knowledge-base-detail", args=[org_id, tenant.knowledge_base.id]),
    ]


def test_members_can_read_their_own_organisation(acme: Tenant, app_role: None) -> None:
    assert [acme.client.get(url).status_code for url in org_urls(acme)] == [200] * 4


def test_outsiders_get_the_same_404_as_for_a_missing_org(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    client = acme.client
    missing = client.get(kb_list(uuid.uuid4()))

    for url in org_urls(globex):
        response = client.get(url)
        assert (response.status_code, response.json()) == (404, missing.json())
    assert client.post(kb_list(globex.organisation.id), {"name": "planted"}).status_code == 404


def test_another_orgs_id_under_my_own_org_is_404(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    url = reverse(
        "knowledge:knowledge-base-detail", args=[acme.organisation.id, globex.knowledge_base.id]
    )
    assert acme.client.get(url).status_code == 404


def test_lists_never_mention_the_other_org(acme: Tenant, globex: Tenant, app_role: None) -> None:
    client = acme.client
    urls = [reverse("tenancy:organisation-list"), *org_urls(acme)]
    text = json.dumps([client.get(url).json() for url in urls])

    assert str(acme.organisation.id) in text
    for secret in (globex.organisation.id, globex.knowledge_base.id, globex.owner.id, "globex"):
        assert str(secret) not in text


def test_a_view_that_forgets_the_filter_still_does_not_leak(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    with mock.patch(
        "apps.knowledge.views._KnowledgeBaseView.get_queryset",
        lambda self: KnowledgeBase.objects.all(),
    ):
        response = acme.client.get(kb_list(acme.organisation.id))

    assert [row["id"] for row in response.json()["results"]] == [str(acme.knowledge_base.id)]


def test_member_of_two_orgs_sees_one_at_a_time(
    acme: Tenant, globex: Tenant, request: pytest.FixtureRequest
) -> None:
    Membership.objects.create(organisation=globex.organisation, user=acme.owner, role=Role.VIEWER)
    request.getfixturevalue("app_role")
    client = acme.client

    organisations = client.get(reverse("tenancy:organisation-list")).json()["results"]
    assert {o["name"]: o["role"] for o in organisations} == {"acme": "owner", "globex": "viewer"}
    for tenant in (acme, globex):
        rows = client.get(kb_list(tenant.organisation.id)).json()["results"]
        assert [row["id"] for row in rows] == [str(tenant.knowledge_base.id)]


@pytest.mark.parametrize("url_name", ["tenancy:organisation-list", "org"])
def test_anonymous_requests_are_refused(acme: Tenant, app_role: None, url_name: str) -> None:
    url = kb_list(acme.organisation.id) if url_name == "org" else reverse(url_name)
    assert APIClient().get(url).status_code == 403
    assert APIClient().post(url, {"name": "x"}).status_code == 403


def test_creating_an_organisation_makes_you_its_owner(
    acme: Tenant, request: pytest.FixtureRequest
) -> None:
    user = User.objects.create_user("New.Person@Example.com", "s3cret-passphrase")
    request.getfixturevalue("app_role")

    # Uses a real login, so sessions and mixed-case emails are covered too.
    client = APIClient()
    assert client.login(username="new.person@EXAMPLE.com", password="s3cret-passphrase")
    response = client.post(
        reverse("tenancy:organisation-list"), {"name": "Initech", "role": "viewer"}
    )

    assert response.status_code == 201
    assert (response.json()["name"], response.json()["role"]) == ("Initech", "owner")
    created = client.post(kb_list(response.json()["id"]), {"name": "Handbook"})
    assert created.status_code == 201
    assert user.email == "new.person@example.com"


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.OWNER, 201), (Role.EDITOR, 201), (Role.VIEWER, 403)]
)
def test_only_owners_and_editors_create_knowledge_bases(
    acme: Tenant, request: pytest.FixtureRequest, role: Role, expected: int
) -> None:
    user = add_member(acme.organisation, "colleague@acme.example", role)
    request.getfixturevalue("app_role")
    client = client_for(user)

    assert client.get(kb_list(acme.organisation.id)).status_code == 200
    response = client.post(kb_list(acme.organisation.id), {"name": "Research"})
    assert response.status_code == expected


def test_duplicate_knowledge_base_name_is_a_validation_error(
    acme: Tenant, globex: Tenant, app_role: None
) -> None:
    response = acme.client.post(kb_list(acme.organisation.id), {"name": "Policies"})
    assert response.status_code == 400
    assert "name" in response.json()


def test_rename_a_knowledge_base(acme: Tenant, app_role: None) -> None:
    detail = kb_url(acme, "knowledge-base-detail")
    acme.client.post(kb_list(acme.organisation.id), {"name": "Taken"})

    response = acme.client.patch(detail, {"name": "Travel", "description": "Trips"})
    assert (response.status_code, response.json()["name"]) == (200, "Travel")
    assert acme.client.get(detail).json()["description"] == "Trips"
    # Its own name is not a duplicate.
    assert acme.client.patch(detail, {"name": "Travel"}).status_code == 200
    assert acme.client.patch(detail, {"name": "Taken"}).status_code == 400


def test_deleting_a_knowledge_base_deletes_what_is_in_it_and_nothing_else(
    acme: Tenant,
    globex: Tenant,
    app_role: None,
    upload: Any,
    storage: Path,
    django_capture_on_commit_callbacks: Any,
) -> None:
    upload(globex)
    [theirs] = files(storage)
    other = acme.client.post(kb_list(acme.organisation.id), {"name": "Other"}).json()
    upload(acme)
    upload(acme, "Our office is closed on Sundays.", "hours.txt")
    assert len(files(storage)) == 3

    with django_capture_on_commit_callbacks(execute=True):
        assert acme.client.delete(kb_url(acme, "knowledge-base-detail")).status_code == 204

    assert files(storage) == [theirs]
    left = acme.client.get(kb_list(acme.organisation.id)).json()["results"]
    assert [row["id"] for row in left] == [other["id"]]
    assert acme.client.get(kb_url(acme, "document-list")).status_code == 404
    with tenant_context(acme.organisation.id):
        assert not Document.objects.exists()
        assert not Chunk.objects.exists()


@pytest.mark.parametrize(
    ("role", "renamed", "deleted"),
    [(Role.EDITOR, 200, 204), (Role.VIEWER, 403, 403), (None, 404, 404)],
)
def test_who_can_change_and_delete_a_knowledge_base(
    acme: Tenant,
    globex: Tenant,
    request: pytest.FixtureRequest,
    role: Role | None,
    renamed: int,
    deleted: int,
) -> None:
    colleague = add_member(acme.organisation, "colleague@acme.example", role) if role else None
    request.getfixturevalue("app_role")
    client = client_for(colleague or globex.owner)
    detail = kb_url(acme, "knowledge-base-detail")

    assert client.patch(detail, {"name": "New name"}).status_code == renamed
    assert client.delete(detail).status_code == deleted
    assert acme.client.get(detail).status_code == (404 if deleted == 204 else 200)


def test_handled_errors_roll_back_partial_writes(acme: Tenant) -> None:
    from rest_framework.exceptions import ValidationError

    def save_then_fail(self: object, serializer: object) -> None:
        Organisation.objects.create(name="half-written")
        raise ValidationError("too late")

    with mock.patch("apps.tenancy.views.OrganisationListView.perform_create", save_then_fail):
        response = acme.client.post(reverse("tenancy:organisation-list"), {"name": "x"})

    assert response.status_code == 400
    assert not Organisation.objects.filter(name="half-written").exists()
