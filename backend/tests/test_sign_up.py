"""Strangers make accounts: what they get, what they cannot do, and what is left afterwards."""

import re
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.sign_up import delete_account, delete_expired_accounts
from apps.knowledge.models import Chunk, Document, DocumentVersion, KnowledgeBase
from apps.tenancy.models import ApiKey, Membership, Organisation, Role

from .conftest import REFUNDS, Tenant, add_member, client_for, files, url
from .test_api_keys import make_key

pytestmark = pytest.mark.django_db

EMAIL = "visitor@example.com"
PASSWORD = "s3cret-passphrase"  # noqa: S105


@pytest.fixture(autouse=True)
def site(settings: Any) -> Any:
    settings.SIGN_UP_ENABLED = True
    settings.CONTACT_EMAIL = "contact@example.com"
    settings.USAGE_LIMITS = dict(settings.USAGE_LIMITS)
    return settings


def post(client: APIClient, name: str, body: dict[str, str]) -> Any:
    client.get(reverse("accounts:session"))
    token = client.cookies["csrftoken"].value
    return client.post(reverse(f"accounts:{name}"), body, headers={"X-CSRFToken": token})


def sign_up(client: APIClient, email: str = EMAIL) -> Any:
    return post(client, "sign-up", {"email": email})


def token_from_email() -> str:
    link = re.search(r"http://localhost:3000/confirm#(\S+)", str(mail.outbox[-1].body))
    assert link
    return link[1]


def confirm(client: APIClient, token: str, password: str = PASSWORD) -> Any:
    return post(client, "confirm-sign-up", {"token": token, "password": password})


def new_account(client: APIClient, email: str = EMAIL) -> User:
    sign_up(client, email)
    assert confirm(client, token_from_email()).status_code == 201
    return User.objects.get(email=email)


def as_table_owner() -> None:
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")


def everything() -> list[int]:
    models = (Organisation, Membership, KnowledgeBase, Document, DocumentVersion, Chunk, ApiKey)
    return [model.objects.count() for model in models]


# --- Making an account ----------------------------------------------------------


def test_the_link_makes_an_account_with_a_place_for_documents(
    browser: APIClient, app_role: None
) -> None:
    assert sign_up(browser, "Visitor@Example.com").status_code == 202
    assert mail.outbox[0].to == [EMAIL]
    assert not User.objects.exists()  # nothing is stored about people who do not confirm

    confirmed = confirm(browser, token_from_email())
    assert confirmed.status_code == 201
    assert confirmed.json()["user"]["email"] == EMAIL
    [organisation] = browser.get(reverse("tenancy:organisation-list")).json()["results"]
    assert organisation["role"] == "owner"
    kb_list = reverse("knowledge:knowledge-base-list", args=[organisation["id"]])
    [knowledge_base] = browser.get(kb_list).json()["results"]
    assert knowledge_base["name"] == "My documents"

    again = confirm(APIClient(enforce_csrf_checks=True), token_from_email(), "an0ther-phrase")
    assert again.status_code == 400
    assert "already used" in again.json()["detail"]


def test_the_answer_does_not_say_who_has_an_account(browser: APIClient) -> None:
    User.objects.create_user(EMAIL, PASSWORD)
    known, unknown = sign_up(browser), sign_up(browser, "new@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    # The owner of the address learns it, and gets no way to make a second account.
    assert "already is one" in str(mail.outbox[0].body)
    assert "confirm#" not in str(mail.outbox[0].body)


@pytest.mark.parametrize("change", [lambda t: t[:-2], lambda t: "x" + t, lambda t: "", str.upper])
def test_changed_links_are_refused(browser: APIClient, change: Any) -> None:
    sign_up(browser)
    assert confirm(browser, change(token_from_email())).status_code == 400
    assert not User.objects.exists()


def test_a_link_expires_after_an_hour(browser: APIClient) -> None:
    sign_up(browser)
    token = token_from_email()
    now = timezone.now().timestamp()
    with mock.patch("django.core.signing.time.time", return_value=now + 61 * 60):
        assert confirm(browser, token).status_code == 400
    with mock.patch("django.core.signing.time.time", return_value=now + 59 * 60):
        assert confirm(browser, token).status_code == 201


def test_a_weak_password_is_refused_and_the_link_still_works(browser: APIClient) -> None:
    sign_up(browser)
    assert "password" in confirm(browser, token_from_email(), "12345678").json()
    assert confirm(browser, token_from_email()).status_code == 201


@pytest.mark.parametrize("name", ["sign-up", "confirm-sign-up"])
def test_both_steps_need_a_csrf_token(browser: APIClient, name: str) -> None:
    assert browser.post(reverse(f"accounts:{name}"), {"email": EMAIL}).status_code == 403


def test_sign_up_is_off_unless_it_is_set_up(browser: APIClient, site: Any) -> None:
    sign_up(browser)
    site.SIGN_UP_ENABLED = False
    assert sign_up(browser).status_code == 404
    assert confirm(browser, token_from_email()).status_code == 404
    assert browser.get(reverse("accounts:session")).json()["sign_up_available"] is False


def test_an_email_that_cannot_be_sent_is_not_promised(browser: APIClient) -> None:
    with mock.patch("apps.accounts.sign_up.send_mail", side_effect=OSError("refused")):
        response = sign_up(browser)
    assert response.status_code == 503
    assert "could not be sent" in response.json()["detail"]


@pytest.mark.parametrize(
    ("limit", "same_email"),
    [
        ("sign_ups_per_hour_per_account", True),
        ("sign_ups_per_day_per_address", False),
        ("sign_ups_per_day_on_site", False),
    ],
)
def test_sign_ups_are_limited(browser: APIClient, site: Any, limit: str, same_email: bool) -> None:
    site.USAGE_LIMITS[limit] = 1
    second = EMAIL if same_email else "other@example.com"
    assert [sign_up(browser).status_code, sign_up(browser, second).status_code] == [202, 429]
    assert len(mail.outbox) == 1


# --- What a visitor may use -----------------------------------------------------


def test_the_original_file_is_not_kept(acme: Tenant, site: Any, upload: Any, storage: Path) -> None:
    site.KEEP_UPLOADED_FILES = False
    site.MAX_PASSAGES_PER_DOCUMENT = 1
    assert upload(acme).status_code == 201
    assert upload(acme, "# One\n\nFirst.\n\n# Two\n\nSecond.", "long.md").status_code == 201
    ready, failed = DocumentVersion.objects.order_by("created_at")
    assert (ready.status, failed.status) == ("ready", "failed")
    assert "too long for this site" in failed.error
    assert files(storage) == []

    # The same file again: it is stored for another try, and removed again.
    site.MAX_PASSAGES_PER_DOCUMENT = 0
    assert upload(acme, "# One\n\nFirst.\n\n# Two\n\nSecond.", "long.md").status_code == 200
    failed.refresh_from_db()
    assert failed.status == "ready"
    assert files(storage) == []


def test_there_is_a_limit_of_documents(acme: Tenant, site: Any, upload: Any) -> None:
    site.MAX_DOCUMENTS_PER_ORGANISATION = 1
    assert upload(acme).status_code == 201
    refused = upload(acme, "Something else.", "other.txt")
    assert refused.status_code == 400
    assert "Delete one" in refused.json()["detail"]
    acme.client.delete(url(acme, "document-detail", Document.objects.get().id))
    assert upload(acme, "Something else.", "other.txt").status_code == 201


def test_everybody_shares_the_uploads_of_the_site(
    acme: Tenant, globex: Tenant, site: Any, upload: Any
) -> None:
    site.USAGE_LIMITS["uploads_per_day_on_site"] = 1
    assert upload(acme).status_code == 201
    assert upload(globex).status_code == 429


def test_accounts_and_the_demo_have_answers_of_their_own(
    acme: Tenant, globex: Tenant, site: Any
) -> None:
    demo = add_member(globex.organisation, "demo@example.com", Role.VIEWER)
    site.DEMO_EMAIL = demo.email
    site.USAGE_LIMITS |= {"answers_per_day_on_site": 1, "demo_answers_per_day": 2}

    def ask(tenant: Tenant, client: APIClient) -> int:
        # Refused for its missing question, but only after the limits were checked.
        return client.post(url(tenant, "answer"), {}).status_code

    assert [ask(acme, acme.client) for _ in range(2)] == [400, 429]
    assert [ask(globex, client_for(demo)) for _ in range(3)] == [400, 400, 429]
    usage = reverse("tenancy:usage", args=[globex.organisation.id])
    assert client_for(demo).get(usage).json()["answers"] == {"used": 2, "limit": 2}


def test_the_owner_of_the_site_has_no_daily_limit_of_answers(
    acme: Tenant, globex: Tenant, site: Any
) -> None:
    site.OWNER_EMAIL = acme.owner.email
    site.USAGE_LIMITS |= {"answers_per_day": 1, "answers_per_day_on_site": 1}

    def ask(tenant: Tenant, client: APIClient) -> int:
        return client.post(url(tenant, "answer"), {}).status_code

    assert [ask(acme, acme.client) for _ in range(3)] == [400, 400, 400]
    usage = reverse("tenancy:usage", args=[acme.organisation.id])
    assert acme.client.get(usage).json()["answers"] == {"used": 3, "limit": None}
    # Visitors still have all of theirs, and their limits.
    assert [ask(globex, globex.client) for _ in range(2)] == [400, 429]


def test_nobody_is_the_owner_unless_it_is_set(acme: Tenant, site: Any) -> None:
    assert not acme.owner.is_site_owner
    site.OWNER_EMAIL = "someone@example.com"
    assert not acme.owner.is_site_owner


# --- Deleting -------------------------------------------------------------------


def test_deleting_an_account_leaves_nothing(
    browser: APIClient, acme: Tenant, upload: Any, storage: Path, request: Any
) -> None:
    upload(acme)
    before, kept = everything(), files(storage)
    request.getfixturevalue("app_role")
    user = new_account(browser)
    as_table_owner()
    organisation = Organisation.objects.exclude(pk=acme.organisation.pk).get()
    mine = Tenant(organisation, user, KnowledgeBase.objects.get(organisation=organisation))
    assert upload(mine, REFUNDS + " Mine.").status_code == 201
    make_key(mine)
    assert everything() != before

    with connection.cursor() as cursor:
        cursor.execute("SET ROLE documind_test_app")
    token = browser.cookies["csrftoken"].value
    capture = request.getfixturevalue("django_capture_on_commit_callbacks")
    with capture(execute=True):
        response = browser.delete(reverse("accounts:account"), headers={"X-CSRFToken": token})
    assert response.status_code == 204
    assert browser.get(reverse("accounts:session")).json()["user"] is None
    as_table_owner()
    assert everything() == before
    assert files(storage) == kept
    assert not User.objects.filter(email=EMAIL).exists()


def test_what_other_people_use_stays(acme: Tenant) -> None:
    colleague = add_member(acme.organisation, "editor@acme.example", Role.EDITOR)
    delete_account(colleague.id)
    assert Membership.objects.get().user == acme.owner
    assert KnowledgeBase.objects.count() == 1


@pytest.mark.parametrize("who", ["demo", "staff"])
def test_the_demo_and_staff_cannot_be_deleted(site: Any, who: str) -> None:
    user = User.objects.create_user(f"{who}@example.com", is_staff=who == "staff")
    site.DEMO_EMAIL = "demo@example.com"
    site.ACCOUNT_DAYS = 7
    User.objects.update(date_joined=timezone.now() - timedelta(days=30))
    assert client_for(user).delete(reverse("accounts:account")).status_code == 403
    assert delete_expired_accounts() == 0
    assert User.objects.filter(pk=user.pk).exists()


def test_accounts_are_deleted_after_seven_days(
    browser: APIClient, site: Any, app_role: None
) -> None:
    new_account(browser, "old@example.com")
    new_account(APIClient(enforce_csrf_checks=True), "new@example.com")
    now = timezone.now()
    User.objects.filter(email="old@example.com").update(date_joined=now - timedelta(days=7))
    User.objects.filter(email="new@example.com").update(date_joined=now - timedelta(days=6))

    due = reverse("accounts:expired-accounts")
    assert APIClient(enforce_csrf_checks=True).post(due).status_code == 204
    assert User.objects.count() == 2  # accounts stay for ever unless the site says otherwise
    site.ACCOUNT_DAYS = 7
    assert APIClient(enforce_csrf_checks=True).post(due).status_code == 204
    assert [user.email for user in User.objects.all()] == ["new@example.com"]
    as_table_owner()
    assert Organisation.objects.count() == 1


def test_the_size_limit_can_be_lowered(acme: Tenant, site: Any) -> None:
    site.MAX_UPLOAD_BYTES = 10
    file = SimpleUploadedFile("policy.txt", REFUNDS.encode())
    assert acme.client.post(url(acme, "document-list"), {"file": file}).status_code == 400
