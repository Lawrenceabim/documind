"""Upload, indexing and search, as the restricted database role, over HTTP."""

import json
import uuid
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.knowledge.models import Chunk, Document, KnowledgeBase
from apps.knowledge.services import index_document
from apps.tenancy.context import tenant_context
from apps.tenancy.models import Role

from .conftest import Tenant, add_member, client_for

pytestmark = pytest.mark.django_db

REFUNDS = "Customers can return damaged goods within 30 days for a full refund."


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


def test_upload_index_search_and_delete(
    acme: Tenant,
    app_role: None,
    upload: Any,
    storage: Path,
    django_capture_on_commit_callbacks: Any,
) -> None:
    response = upload(acme)
    assert response.status_code == 201
    assert response.json()["status"] == "pending"

    detail = url(acme, "document-detail", response.json()["id"])
    document = acme.client.get(detail).json()
    assert (document["status"], document["chunk_count"]) == ("ready", 1)
    assert document["size_bytes"] == len(REFUNDS)
    [hit] = search(acme, "What is the refund policy for damages?")
    assert (hit["document_name"], hit["text"]) == ("policy.txt", REFUNDS)

    [stored] = files(storage)
    assert str(acme.organisation.id) in str(stored) and "policy" not in str(stored)
    with django_capture_on_commit_callbacks(execute=True):
        assert acme.client.delete(detail).status_code == 204
    assert search(acme, "refund") == []
    assert files(storage) == []


def test_best_match_comes_first_and_limit_applies(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, "Goods goods goods goods. We sell many goods.", "noise.txt")
    upload(acme, REFUNDS, "refunds.txt")
    upload(acme, "Our office is closed on Sundays.", "hours.txt")

    names = [hit["document_name"] for hit in search(acme, "refund for damaged goods")]
    assert names == ["refunds.txt", "noise.txt"]
    assert len(search(acme, "refund for damaged goods", limit=1)) == 1


@pytest.mark.parametrize(
    "q", ["the", "zebra", "'; DROP TABLE x; --", "a & | ! ( :*", "https://x/?a=1&b=2"]
)
def test_odd_or_unmatched_queries_return_nothing(
    acme: Tenant, app_role: None, upload: Any, q: str
) -> None:
    upload(acme)
    assert search(acme, q) == []


@pytest.mark.parametrize("params", [{}, {"q": " "}, {"q": "x", "limit": 0}, {"q": "x" * 1001}])
def test_invalid_searches_are_refused(acme: Tenant, app_role: None, params: dict[str, Any]) -> None:
    assert acme.client.get(url(acme, "search"), params).status_code == 400


@pytest.mark.parametrize(("name", "content"), [("a.pdf", "x"), ("a.txt", ""), ("a.txt", "x" * 11)])
def test_invalid_uploads_are_refused(
    acme: Tenant,
    app_role: None,
    upload: Any,
    storage: Path,
    settings: Any,
    name: str,
    content: str,
) -> None:
    settings.MAX_UPLOAD_BYTES = 10
    response = upload(acme, content, name)
    assert response.status_code == 400
    assert "file" in response.json()
    assert files(storage) == []


def test_unreadable_file_is_marked_failed_with_a_reason(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    document_id = upload(acme, b"\x00\x01\x02", "image.txt").json()["id"]
    document = acme.client.get(url(acme, "document-detail", document_id)).json()
    assert document["status"] == "failed"
    assert document["error"] == "This does not look like a text file."


def test_indexing_twice_does_not_duplicate_chunks(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    document_id = uuid.UUID(upload(acme, "refund " * 1000).json()["id"])
    before = len(search(acme, "refund", limit=50))
    index_document(acme.organisation.id, document_id)
    assert before > 1
    assert len(search(acme, "refund", limit=50)) == before


def test_indexing_a_deleted_document_does_nothing(acme: Tenant, app_role: None) -> None:
    index_document(acme.organisation.id, uuid.uuid4())


@pytest.mark.parametrize(
    "target",
    ["apps.knowledge.tasks.index_document", "apps.knowledge.tasks.index_document_task.delay"],
)
def test_failures_never_leave_a_document_pending(
    acme: Tenant, app_role: None, upload: Any, target: str
) -> None:
    with mock.patch(target, side_effect=OSError("disk or broker is gone")):
        document_id = upload(acme).json()["id"]
    document = acme.client.get(url(acme, "document-detail", document_id)).json()
    assert document["status"] == "failed"
    assert "gone" not in document["error"]


def test_viewers_can_search_but_not_upload_or_delete(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    viewer = add_member(acme.organisation, "viewer@acme.example", Role.VIEWER)
    request.getfixturevalue("app_role")
    document_id = upload(acme).json()["id"]
    client = client_for(viewer)

    assert client.get(url(acme, "search"), {"q": "refund"}).json()["results"]
    assert client.get(url(acme, "document-list")).status_code == 200
    file = SimpleUploadedFile("a.txt", b"x")
    assert client.post(url(acme, "document-list"), {"file": file}).status_code == 403
    assert client.delete(url(acme, "document-detail", document_id)).status_code == 403


# --- Isolation ----------------------------------------------------------------


def test_documents_and_search_never_cross_organisations(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    ours, theirs = upload(acme).json()["id"], upload(globex).json()["id"]

    assert [hit["document_id"] for hit in search(acme, "refund")] == [ours]
    listed = acme.client.get(url(acme, "document-list")).json()
    assert theirs not in json.dumps(listed) and ours in json.dumps(listed)

    for path in (
        url(globex, "document-list"),
        url(globex, "document-detail", theirs),
        url(globex, "search") + "?q=refund",
        # Their ids under our own organisation.
        url(acme, "document-detail", theirs),
        url(acme, "document-list", kb=globex.knowledge_base),
        url(acme, "search", kb=globex.knowledge_base) + "?q=refund",
    ):
        assert acme.client.get(path).status_code == 404, path
    assert acme.client.delete(url(acme, "document-detail", theirs)).status_code == 404
    file = SimpleUploadedFile("a.txt", b"planted")
    for path in (
        url(globex, "document-list"),
        url(acme, "document-list", kb=globex.knowledge_base),
    ):
        assert acme.client.post(path, {"file": file}).status_code == 404
    assert len(search(globex, "refund")) == 1


def test_a_search_that_forgets_every_filter_still_does_not_leak(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    from apps.knowledge import retrieval

    ours = upload(acme).json()["id"]
    upload(globex)
    buggy = retrieval._SEARCH.replace("c.organisation_id = %(org_id)s", "true").replace(
        "c.knowledge_base_id = %(knowledge_base_id)s", "true"
    )
    assert buggy.count("true") == 2
    with mock.patch.object(retrieval, "_SEARCH", buggy):
        assert [hit["document_id"] for hit in search(acme, "refund")] == [ours]


def test_worker_cannot_index_a_document_under_the_wrong_org(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    theirs = uuid.UUID(upload(globex).json()["id"])
    index_document(acme.organisation.id, theirs)
    with tenant_context(acme.organisation.id):
        assert not Document.objects.exists() and not Chunk.objects.exists()


def test_search_stays_inside_one_knowledge_base(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    other = KnowledgeBase.objects.create(organisation=acme.organisation, name="Other")
    request.getfixturevalue("app_role")
    upload(acme)
    response = acme.client.get(url(acme, "search", kb=other), {"q": "refund"})
    assert response.json() == {"results": []}
