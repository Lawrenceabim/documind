"""The public demo: strangers share one account, so what can they do with it?"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.knowledge import answers, services
from apps.knowledge.models import Chunk, DocumentVersion, KnowledgeBase
from apps.tenancy.models import Organisation

from .conftest import REFUNDS, Tenant, client_for, files
from .test_answers import FakeModel

EMAIL = "demo@example.com"


@pytest.fixture
def demo_email(settings: Any) -> None:
    settings.DEMO_EMAIL = EMAIL


@pytest.fixture
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("public")
    (folder / "refunds.txt").write_text(REFUNDS)
    return folder


@pytest.fixture
def prepare(
    demo_email: None, folder: Path, app_role: None, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    # A test is one transaction that never commits, so what waits for the commit runs at once.
    monkeypatch.setattr(transaction, "on_commit", lambda run: run())
    return lambda: call_command("prepare_demo", str(folder))


def enter(client: APIClient) -> Any:
    client.get(reverse("accounts:session"))
    return client.post(
        reverse("accounts:demo"), headers={"X-CSRFToken": client.cookies["csrftoken"].value}
    )


def the_demo() -> tuple[Organisation, KnowledgeBase]:
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
    knowledge_base = KnowledgeBase.objects.select_related("organisation").get()
    return knowledge_base.organisation, knowledge_base


@pytest.mark.django_db
def test_there_is_no_demo_unless_it_is_set_up(browser: APIClient, settings: Any) -> None:
    assert browser.get(reverse("accounts:session")).json()["demo_available"] is False
    assert enter(browser).status_code == 404
    settings.DEMO_EMAIL = EMAIL
    assert enter(browser).status_code == 404


def test_entering_the_demo_needs_a_csrf_token(browser: APIClient, prepare: Any) -> None:
    assert browser.post(reverse("accounts:demo")).status_code == 403


def test_a_visitor_can_search_and_ask(
    browser: APIClient, prepare: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare()
    entered = enter(browser)
    assert entered.status_code == 200
    assert entered.json()["user"]["is_demo"] is True
    [organisation] = browser.get(reverse("tenancy:organisation-list")).json()["results"]
    assert organisation["role"] == "viewer"

    kb_list = reverse("knowledge:knowledge-base-list", args=[organisation["id"]])
    [knowledge_base] = browser.get(kb_list).json()["results"]
    args = [organisation["id"], knowledge_base["id"]]
    found = browser.get(reverse("knowledge:search", args=args), {"q": "refund"}).json()["results"]
    assert [passage["text"] for passage in found] == [REFUNDS]

    model = FakeModel((1, "within 30 days", "You have 30 days."))
    monkeypatch.setattr(answers, "get_chat_model", lambda: model)
    asked = browser.post(
        reverse("knowledge:answer", args=args),
        {"question": "How long do I have to get a refund?"},
        headers={"X-CSRFToken": browser.cookies["csrftoken"].value},
    )
    assert asked.json()["answer"] == "You have 30 days. [1]"


def test_a_visitor_sees_questions_that_were_tried(
    browser: APIClient, prepare: Any, folder: Path
) -> None:
    (folder / "owasp-top-10-2025.md").write_text("# Risks\n\nBroken access control comes first.")
    prepare()
    enter(browser)
    organisation, knowledge_base = the_demo()
    args = [organisation.id, knowledge_base.id]
    [topic] = browser.get(reverse("knowledge:topic-list", args=args)).json()
    assert topic["document_name"] == "owasp-top-10-2025.md"
    assert topic["heading"].endswith("?")


def test_a_visitor_cannot_change_anything(prepare: Any) -> None:
    prepare()
    organisation, knowledge_base = the_demo()
    client = client_for(User.objects.get(email=EMAIL))
    org, kb = [organisation.id], [organisation.id, knowledge_base.id]
    # Creating an organisation would make the visitor its owner, who can upload.
    refused = [
        client.post(reverse("tenancy:organisation-list"), {"name": "Mine"}),
        client.post(reverse("tenancy:api-key-list", args=org), {"name": "x", "access": "read"}),
        client.post(reverse("knowledge:knowledge-base-list", args=org), {"name": "Mine"}),
        client.patch(reverse("knowledge:knowledge-base-detail", args=kb), {"name": "Mine"}),
        client.delete(reverse("knowledge:knowledge-base-detail", args=kb)),
        client.post(reverse("knowledge:document-list", args=kb), {}),
    ]
    assert [response.status_code for response in refused] == [403] * len(refused)
    assert {response.json()["detail"] for response in refused} == {"The demo is read-only."}
    assert Organisation.objects.count() == 1


def test_a_visitor_cannot_see_other_organisations(acme: Tenant, prepare: Any) -> None:
    prepare()
    client = client_for(User.objects.get(email=EMAIL))
    response = client.get(reverse("knowledge:knowledge-base-list", args=[acme.organisation.id]))
    assert response.status_code == 404


def test_other_people_are_not_affected(acme: Tenant, demo_email: None, app_role: None) -> None:
    created = acme.client.post(reverse("tenancy:organisation-list"), {"name": "Second"})
    assert created.status_code == 201


def test_one_visitor_cannot_use_up_the_limit_of_another(prepare: Any, settings: Any) -> None:
    prepare()
    settings.USAGE_LIMITS = {**settings.USAGE_LIMITS, "requests_per_minute": 1}
    client = client_for(User.objects.get(email=EMAIL))
    path = reverse("tenancy:organisation-list")
    addresses = ["192.0.2.1", "192.0.2.1", "192.0.2.2"]
    statuses = [client.get(path, REMOTE_ADDR=address).status_code for address in addresses]
    assert statuses == [200, 429, 200]


def test_preparing_again_brings_the_documents_up_to_date(prepare: Any, folder: Path) -> None:
    prepare()
    (folder / "refunds.txt").write_text("Refunds take 14 days.")
    (folder / "new.txt").write_text("Shops open at nine.")
    prepare()
    (folder / "new.txt").unlink()
    prepare()

    _, knowledge_base = the_demo()
    chunks = Chunk.objects.filter(knowledge_base=knowledge_base)
    assert [chunk.text for chunk in chunks] == ["Refunds take 14 days."]


def test_a_persons_account_cannot_become_the_demo(prepare: Any) -> None:
    User.objects.create_user(EMAIL, "s3cret-passphrase")
    with pytest.raises(CommandError, match="a person's account"):
        prepare()


def test_a_file_that_cannot_be_read_is_reported(prepare: Any, folder: Path) -> None:
    (folder / "broken.pdf").write_bytes(b"not a pdf")
    with pytest.raises(CommandError, match=r"broken\.pdf"):
        prepare()


def test_preparing_again_after_an_interruption_reads_the_file_again(
    prepare: Any, storage: Path
) -> None:
    prepare()
    # What a run leaves behind when it stops halfway, on a computer that is gone.
    the_demo()
    DocumentVersion.objects.update(status=DocumentVersion.Status.PENDING)
    Chunk.objects.all().delete()
    for file in files(storage):
        file.unlink()

    prepare()

    the_demo()
    assert DocumentVersion.objects.get().status == DocumentVersion.Status.READY
    assert Chunk.objects.get().text == REFUNDS


@pytest.mark.django_db(transaction=True)
def test_no_connection_waits_while_a_document_is_embedded(
    acme: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hosted databases close a connection that is quiet for minutes."""
    embedder = services.get_embedder()
    open_connections = []

    class Slow:
        def embed_passages(self, *args: Any) -> Any:
            open_connections.append(connection.connection)
            return embedder.embed_passages(*args)

    monkeypatch.setattr(services, "get_embedder", Slow)
    file = SimpleUploadedFile("refunds.txt", REFUNDS.encode())
    services.add_document(knowledge_base=acme.knowledge_base, upload=file)

    assert open_connections == [None]
    assert DocumentVersion.objects.get().status == DocumentVersion.Status.READY
