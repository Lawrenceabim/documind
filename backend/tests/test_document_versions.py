"""Duplicate detection and updating a document, as the restricted database role."""

import hashlib
import json
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.knowledge import services
from apps.knowledge.models import DocumentVersion, KnowledgeBase
from apps.knowledge.retrieval import HybridRetriever
from apps.tenancy.context import tenant_context
from apps.tenancy.database import provision_app_role
from apps.tenancy.models import Role

from .conftest import (
    APP_ROLE,
    REFUNDS,
    Tenant,
    add_member,
    client_for,
    files,
    search,
    url,
)

pytestmark = pytest.mark.django_db

OLD = REFUNDS
NEW = "Customers can return damaged goods within 60 days for a full refund."


@pytest.fixture
def update(django_capture_on_commit_callbacks: Any) -> Any:
    def _update(
        tenant: Tenant, document_id: str, content: str | bytes = NEW, name: str = "policy.txt"
    ) -> Any:
        data = content.encode() if isinstance(content, str) else content
        with django_capture_on_commit_callbacks(execute=True):
            return tenant.client.post(
                url(tenant, "document-version-list", document_id),
                {"file": SimpleUploadedFile(name, data)},
            )

    return _update


@pytest.fixture
def not_indexed() -> Any:
    """Uploads stay pending, as if the worker were busy."""
    return mock.patch("apps.knowledge.tasks.index_document_task.delay")


def show(tenant: Tenant, document_id: str) -> dict[str, Any]:
    return tenant.client.get(url(tenant, "document-detail", document_id)).json()


def history(tenant: Tenant, document_id: str) -> list[tuple[int, str]]:
    response = tenant.client.get(url(tenant, "document-version-list", document_id))
    return [(v["number"], v["status"]) for v in response.json()["results"]]


def index(tenant: Tenant, document_id: str, number: int) -> None:
    with tenant_context(tenant.organisation.id):
        version = DocumentVersion.objects.get(document=document_id, number=number)
    services.index_document_version(tenant.organisation.id, version.id)


def texts(tenant: Tenant) -> list[str]:
    return [hit["text"] for hit in search(tenant, "refund for damaged goods", limit=50)]


# --- Duplicates ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["policy.txt", "copy of policy.txt"])
def test_the_same_file_again_returns_the_existing_document(
    acme: Tenant, app_role: None, upload: Any, storage: Path, name: str
) -> None:
    first = upload(acme, OLD).json()
    chunk = search(acme, "refund")[0]["chunk_id"]

    again = upload(acme, OLD, name)
    assert again.status_code == 200
    assert (again.json()["id"], again.json()["status"]) == (first["id"], "ready")
    assert again.json()["name"] == "policy.txt"
    assert [hit["chunk_id"] for hit in search(acme, "refund")] == [chunk]
    assert history(acme, first["id"]) == [(1, "ready")]
    assert len(files(storage)) == 1


def test_a_duplicate_is_found_while_the_first_is_still_pending(
    acme: Tenant, app_role: None, upload: Any, not_indexed: Any
) -> None:
    with not_indexed as queued:
        first, second = upload(acme, OLD), upload(acme, OLD)
    assert (second.status_code, second.json()["id"]) == (200, first.json()["id"])
    assert queued.call_count == 1


def test_the_same_file_can_be_in_two_knowledge_bases_and_two_organisations(
    acme: Tenant, globex: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    other = KnowledgeBase.objects.create(organisation=acme.organisation, name="Other")
    request.getfixturevalue("app_role")
    upload(acme, OLD)
    assert upload(globex, OLD).status_code == 201
    file = SimpleUploadedFile("policy.txt", OLD.encode())
    response = acme.client.post(url(acme, "document-list", kb=other), {"file": file})
    assert response.status_code == 201


def test_a_taken_name_with_different_contents_is_refused(
    acme: Tenant, app_role: None, upload: Any, storage: Path
) -> None:
    first = upload(acme, OLD).json()
    response = upload(acme, NEW)
    assert response.status_code == 409
    assert response.json()["document_id"] == first["id"]
    assert "new version" in response.json()["detail"]
    assert texts(acme) == [OLD]
    assert len(files(storage)) == 1


def test_uploading_a_failed_file_again_retries_it(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    with mock.patch(
        "apps.knowledge.tasks.index_document_version", side_effect=OSError("disk is gone")
    ):
        failed = upload(acme, OLD).json()
    assert show(acme, failed["id"])["status"] == "failed"

    again = upload(acme, OLD)
    assert (again.status_code, again.json()["id"]) == (200, failed["id"])
    assert again.json()["status"] == "pending"
    document = show(acme, failed["id"])
    assert (document["status"], document["error"], document["version"]) == ("ready", "", 1)


# --- Updates ------------------------------------------------------------------


def test_an_update_replaces_the_passages_and_the_file(
    acme: Tenant, app_role: None, upload: Any, update: Any, storage: Path
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    response = update(acme, document_id, NEW, "policy 2027.txt")
    assert response.status_code == 201
    pending = response.json()
    assert (pending["id"], pending["name"]) == (document_id, "policy.txt")
    assert (pending["status"], pending["version"], pending["searchable_version"]) == (
        "pending",
        2,
        1,
    )

    document = show(acme, document_id)
    assert (document["status"], document["version"], document["searchable_version"]) == (
        "ready",
        2,
        2,
    )
    [hit] = search(acme, "refund")
    assert (hit["text"], hit["document_name"]) == (NEW, "policy 2027.txt")
    assert hit["document_id"] == document_id
    assert history(acme, document_id) == [(2, "ready"), (1, "replaced")]
    [stored] = files(storage)
    assert stored.read_text() == NEW


def test_the_old_version_stays_searchable_until_the_new_one_is_ready(
    acme: Tenant, app_role: None, upload: Any, update: Any, not_indexed: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with not_indexed:
        update(acme, document_id)
    assert texts(acme) == [OLD]
    index(acme, document_id, 2)
    assert texts(acme) == [NEW]


def test_a_broken_update_leaves_the_old_version_in_place(
    acme: Tenant, app_role: None, upload: Any, update: Any, storage: Path
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    update(acme, document_id, b"\x00\x01\x02")
    document = show(acme, document_id)
    assert (document["status"], document["version"], document["searchable_version"]) == (
        "failed",
        2,
        1,
    )
    assert document["error"] == "This does not look like a text file."
    assert texts(acme) == [OLD]

    # The old contents are what search already uses, so there is nothing to do.
    assert update(acme, document_id, OLD).status_code == 200
    assert update(acme, document_id, NEW).status_code == 201
    assert texts(acme) == [NEW]
    assert history(acme, document_id) == [(3, "ready"), (2, "failed"), (1, "replaced")]
    assert len(files(storage)) == 1


def test_a_failed_update_can_be_retried_with_the_same_file(
    acme: Tenant, app_role: None, upload: Any, update: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with mock.patch("apps.knowledge.tasks.index_document_version", side_effect=OSError):
        update(acme, document_id)
    assert show(acme, document_id)["status"] == "failed"
    assert update(acme, document_id).status_code == 200
    assert texts(acme) == [NEW]
    assert history(acme, document_id) == [(2, "ready"), (1, "replaced")]


def test_the_same_contents_do_not_make_a_new_version(
    acme: Tenant, app_role: None, upload: Any, update: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    assert update(acme, document_id, OLD).status_code == 200
    assert history(acme, document_id) == [(1, "ready")]


def test_going_back_to_old_contents_makes_a_new_version(
    acme: Tenant, app_role: None, upload: Any, update: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    update(acme, document_id, NEW)
    assert update(acme, document_id, OLD).status_code == 201
    assert texts(acme) == [OLD]
    assert history(acme, document_id) == [(3, "ready"), (2, "replaced"), (1, "replaced")]


@pytest.mark.parametrize("order", [(2, 3), (3, 2)])
def test_the_newest_of_two_updates_wins_in_any_order(
    acme: Tenant,
    app_role: None,
    upload: Any,
    update: Any,
    not_indexed: Any,
    storage: Path,
    django_capture_on_commit_callbacks: Any,
    order: tuple[int, int],
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with not_indexed:
        update(acme, document_id, "Refund for damaged goods: draft.")
        update(acme, document_id, NEW)
    for number in order:
        with django_capture_on_commit_callbacks(execute=True):
            index(acme, document_id, number)
    assert texts(acme) == [NEW]
    assert history(acme, document_id) == [(3, "ready"), (2, "replaced"), (1, "replaced")]
    assert len(files(storage)) == 1


def test_an_update_overtaken_while_it_is_indexed_is_dropped(
    acme: Tenant, app_role: None, upload: Any, update: Any, not_indexed: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with not_indexed:
        update(acme, document_id, "Refund for damaged goods: draft.")
        update(acme, document_id, NEW)
    real = services.parse_isolated

    def overtaken(name: str, data: bytes, **limits: Any) -> Any:
        if b"draft" in data:
            index(acme, document_id, 3)
        return real(name, data, **limits)

    with mock.patch.object(services, "parse_isolated", overtaken):
        index(acme, document_id, 2)
    assert texts(acme) == [NEW]
    assert history(acme, document_id) == [(3, "ready"), (2, "replaced"), (1, "replaced")]


def test_an_update_cannot_copy_another_document_or_take_its_name(
    acme: Tenant, app_role: None, upload: Any, update: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    other = upload(acme, "Our office is closed on Sundays.", "hours.txt").json()["id"]
    for content, name in (("Our office is closed on Sundays.", "a.txt"), (NEW, "hours.txt")):
        response = update(acme, document_id, content, name)
        assert response.status_code == 409
        assert response.json()["document_id"] == other
    assert history(acme, document_id) == [(1, "ready")]


def test_deleting_a_document_deletes_every_stored_file(
    acme: Tenant,
    app_role: None,
    upload: Any,
    update: Any,
    not_indexed: Any,
    storage: Path,
    django_capture_on_commit_callbacks: Any,
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with not_indexed:
        update(acme, document_id)
    assert len(files(storage)) == 2
    with django_capture_on_commit_callbacks(execute=True):
        assert acme.client.delete(url(acme, "document-detail", document_id)).status_code == 204
    assert files(storage) == []


def test_a_searchable_version_survives_a_failed_reindex(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with mock.patch.object(services, "parse_isolated", side_effect=services.ParseError("no")):
        index(acme, document_id, 1)
    assert show(acme, document_id)["status"] == "ready"
    assert texts(acme) == [OLD]


def test_hybrid_search_reads_one_snapshot(
    acme: Tenant, upload: Any, django_assert_num_queries: Any
) -> None:
    """Two statements could see a document before and after an update."""
    upload(acme, OLD)
    with django_assert_num_queries(2) as queries:  # the first only looks up document names
        hits = HybridRetriever().search(
            org_id=acme.organisation.id,
            knowledge_base_id=acme.knowledge_base.id,
            query="refund",
            limit=5,
        )
    assert [hit.text for hit in hits] == [OLD]
    assert ["knowledge_chunk" in query["sql"] for query in queries] == [False, True]


def test_the_database_allows_one_ready_version(acme: Tenant, upload: Any) -> None:
    document_id = upload(acme, OLD).json()["id"]
    with pytest.raises(IntegrityError, match="one_ready_version"), transaction.atomic():
        DocumentVersion.objects.create(
            organisation=acme.organisation,
            document_id=document_id,
            number=2,
            size_bytes=1,
            status="ready",
        )


# --- Permissions and isolation ------------------------------------------------


def test_viewers_can_see_versions_but_not_add_them(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    viewer = client_for(add_member(acme.organisation, "viewer@acme.example", Role.VIEWER))
    request.getfixturevalue("app_role")
    path = url(acme, "document-version-list", upload(acme, OLD).json()["id"])
    [version] = viewer.get(path).json()["results"]
    assert version["sha256"] == hashlib.sha256(OLD.encode()).hexdigest()
    file = SimpleUploadedFile("policy.txt", b"x")
    assert viewer.post(path, {"file": file}).status_code == 403


def test_versions_never_cross_organisations(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, OLD)
    theirs = upload(globex, OLD).json()["id"]
    for path in (
        url(globex, "document-version-list", theirs),
        url(acme, "document-version-list", theirs),
        url(acme, "document-version-list", theirs, kb=globex.knowledge_base),
    ):
        assert acme.client.get(path).status_code == 404
        file = SimpleUploadedFile("policy.txt", b"planted")
        assert acme.client.post(path, {"file": file}).status_code == 404
    assert texts(globex) == [OLD]


def test_a_conflict_never_reveals_another_organisation(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    theirs = upload(globex, OLD).json()["id"]
    upload(acme, "Our office is closed on Sundays.", "hours.txt")
    response = upload(acme, OLD)
    assert response.status_code == 201
    assert theirs not in json.dumps(response.json())


# --- Documents from before versions -------------------------------------------


def test_older_uploads_get_a_hash_so_duplicates_are_found(acme: Tenant, upload: Any) -> None:
    document_id = upload(acme, OLD).json()["id"]
    upload(acme, "The file is lost.", "lost.txt")
    DocumentVersion.objects.update(sha256="")
    DocumentVersion.objects.filter(name="lost.txt").update(file="missing")

    call_command("reindex_documents")
    again = upload(acme, OLD)
    assert (again.status_code, again.json()["id"]) == (200, document_id)


@pytest.mark.django_db(transaction=True)
def test_the_migration_turns_every_document_into_version_1() -> None:
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes("knowledge")
    old = [("knowledge", "0006_chunk_location")]
    MigrationExecutor(connection).migrate(old)
    try:
        apps = MigrationExecutor(connection).loader.project_state(old).apps
        organisation = apps.get_model("tenancy", "Organisation").objects.create(name="acme")
        owned = {"organisation": organisation}
        knowledge_base = apps.get_model("knowledge", "KnowledgeBase").objects.create(**owned)
        owned["knowledge_base"] = knowledge_base
        ids = {}
        for name, status in {
            "ready": "ready",
            "pending": "pending",
            "failed": "failed",
            "failed to re-index": "failed",
        }.items():
            document = apps.get_model("knowledge", "Document").objects.create(
                name=name, status=status, file=f"path/{name}", size_bytes=7, error="", **owned
            )
            ids[name] = document.id
            if name in ("ready", "failed to re-index"):
                apps.get_model("knowledge", "Chunk").objects.create(
                    document=document, position=0, text="x", **owned
                )
        MigrationExecutor(connection).migrate(latest)

        migrated = {v.name: v for v in DocumentVersion.objects.all()}
        assert {name: v.status for name, v in migrated.items()} == {
            "ready": "ready",
            "pending": "pending",
            "failed": "failed",
            "failed to re-index": "ready",
        }
        for name, version in migrated.items():
            # The same id, so tasks queued before the upgrade still find their file.
            assert (version.id, version.document_id, version.number) == (ids[name], ids[name], 1)
            assert (version.file.name, version.size_bytes) == (f"path/{name}", 7)
    finally:
        MigrationExecutor(connection).migrate(latest)
        provision_app_role(APP_ROLE, "test-only")  # the tables are new, so grant access again
