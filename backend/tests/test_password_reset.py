import re
from datetime import datetime, timedelta
from typing import Any
from unittest import mock

import pytest
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User

from .test_sign_in import EMAIL, PASSWORD, sign_in

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "an0ther-passphrase"  # noqa: S105


@pytest.fixture(autouse=True)
def user(app_role: None) -> User:
    return User.objects.create_user(EMAIL, PASSWORD)


def ask(client: APIClient, email: str = EMAIL, **headers: str) -> Any:
    client.get(reverse("accounts:session"))
    return client.post(
        reverse("accounts:password-reset"),
        {"email": email},
        headers={"X-CSRFToken": client.cookies["csrftoken"].value, **headers},
    )


def token_from_email() -> str:
    link = re.search(r"http://localhost:3000/reset-password#(\S+)", str(mail.outbox[-1].body))
    assert link
    return link[1]


def choose(token: str, password: str = NEW_PASSWORD) -> Any:
    return APIClient().post(
        reverse("accounts:new-password"), {"token": token, "password": password}
    )


def test_a_reset_link_changes_the_password_once(browser: APIClient) -> None:
    assert ask(browser, "Someone@Example.com").status_code == 202
    assert mail.outbox[0].to == [EMAIL]
    token = token_from_email()

    assert choose(token).status_code == 204
    assert sign_in(browser).status_code == 400
    assert sign_in(browser, password=NEW_PASSWORD).status_code == 200

    again = choose(token, "yet-an0ther-phrase")
    assert again.status_code == 400
    assert "already used" in again.json()["detail"]


def test_the_answer_does_not_say_who_has_an_account(
    browser: APIClient,
    user: User,
) -> None:
    known = ask(browser)
    unknown = ask(browser, "nobody@example.com")
    user.is_active = False
    user.save()
    disabled = ask(browser)

    assert known.status_code == unknown.status_code == disabled.status_code == 202
    assert known.json() == unknown.json() == disabled.json()
    assert len(mail.outbox) == 1


def test_the_request_only_queues_work(browser: APIClient) -> None:
    """Looking the account up in the request would show in how long it takes."""
    with mock.patch("apps.accounts.views.send_password_reset_task.delay") as delay:
        ask(browser)
        ask(browser, "nobody@example.com")
    assert [call.args for call in delay.call_args_list] == [(EMAIL,), ("nobody@example.com",)]


def test_a_new_password_ends_every_session(browser: APIClient) -> None:
    thief = APIClient(enforce_csrf_checks=True)
    sign_in(thief)
    ask(browser)
    choose(token_from_email())

    assert thief.get(reverse("accounts:session")).json()["user"] is None


def test_the_link_ignores_the_host_of_the_request(
    browser: APIClient,
    settings: Any,
) -> None:
    settings.ALLOWED_HOSTS = ["*"]
    ask(browser, Host="evil.example")
    assert "evil.example" not in str(mail.outbox[0].body)
    assert token_from_email()


def test_a_link_expires_after_an_hour(browser: APIClient) -> None:
    ask(browser)
    token = token_from_email()
    generator = "django.contrib.auth.tokens.PasswordResetTokenGenerator._now"
    with mock.patch(generator, return_value=datetime.now() + timedelta(minutes=61)):
        assert choose(token).status_code == 400
    with mock.patch(generator, return_value=datetime.now() + timedelta(minutes=59)):
        assert choose(token).status_code == 204


@pytest.mark.parametrize("token", ["x", "x.y", "\u00e9.\u00e9", "AAAAAAAAAAAAAAAAAAAAAA.abc-def"])
def test_made_up_links_are_refused(token: str) -> None:
    response = choose(token)
    assert response.status_code == 400
    assert "expired" in response.json()["detail"]


def test_a_link_for_one_account_does_not_open_another(browser: APIClient) -> None:
    ask(browser)
    secret = token_from_email().partition(".")[2]
    User.objects.create_user("other@example.com", PASSWORD)
    ask(browser, "other@example.com")
    other = token_from_email().partition(".")[0]
    assert choose(f"{other}.{secret}").status_code == 400


def test_a_weak_password_is_refused_and_the_link_still_works(
    browser: APIClient,
) -> None:
    ask(browser)
    token = token_from_email()
    weak = choose(token, "12345678")
    assert weak.status_code == 400
    assert any("too common" in message for message in weak.json()["password"])
    assert choose(token).status_code == 204


def test_reset_emails_are_limited_per_account(browser: APIClient) -> None:
    for _ in range(5):
        assert ask(browser).status_code == 202
    blocked = ask(browser)
    assert blocked.status_code == 429
    assert "5 per hour" in blocked.json()["detail"]
    assert len(mail.outbox) == 5
    assert ask(browser, "other@example.com").status_code == 202


def test_asking_for_a_reset_needs_a_csrf_token(browser: APIClient) -> None:
    response = browser.post(reverse("accounts:password-reset"), {"email": EMAIL})
    assert response.status_code == 403
    assert not mail.outbox


def test_a_site_without_email_says_so(browser: APIClient, settings: Any) -> None:
    settings.EMAIL_ENABLED = False
    response = ask(browser)
    assert response.status_code == 503
    assert "cannot send emails" in response.json()["detail"]
    assert mail.outbox == []
