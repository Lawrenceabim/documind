from typing import Any

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

EMAIL = "someone@example.com"
PASSWORD = "s3cret-passphrase"  # noqa: S105


@pytest.fixture(autouse=True)
def user(app_role: None) -> User:
    cache.clear()  # the login limit is counted here
    return User.objects.create_user(EMAIL, PASSWORD)


@pytest.fixture
def browser() -> APIClient:
    """Checks CSRF like a real request. The test client skips that by default."""
    return APIClient(enforce_csrf_checks=True)


def sign_in(client: APIClient, email: str = EMAIL, password: str = PASSWORD) -> Any:
    client.get(reverse("accounts:session"))
    return client.post(
        reverse("accounts:login"),
        {"email": email, "password": password},
        headers={"X-CSRFToken": client.cookies["csrftoken"].value},
    )


def test_sign_in_and_out(browser: APIClient) -> None:
    organisations = reverse("tenancy:organisation-list")
    assert browser.get(reverse("accounts:session")).json() == {"user": None}
    assert browser.get(organisations).status_code == 403

    assert sign_in(browser, email="Someone@Example.com").status_code == 200
    assert browser.get(reverse("accounts:session")).json()["user"]["email"] == EMAIL
    assert browser.get(organisations).status_code == 200

    # Signing in replaces the CSRF token, so the browser has to send the new one.
    token = browser.cookies["csrftoken"].value
    response = browser.post(reverse("accounts:logout"), headers={"X-CSRFToken": token})
    assert response.status_code == 204
    assert browser.get(organisations).status_code == 403


def test_sign_in_needs_a_csrf_token(browser: APIClient) -> None:
    response = browser.post(reverse("accounts:login"), {"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 403
    assert "CSRF" in response.json()["detail"]
    assert "sessionid" not in browser.cookies


def test_a_failed_sign_in_does_not_say_what_was_wrong(browser: APIClient, user: User) -> None:
    wrong_password = sign_in(browser, password="wrong")
    unknown_email = sign_in(browser, email="nobody@example.com")
    user.is_active = False
    user.save()
    disabled = sign_in(browser)

    assert wrong_password.status_code == unknown_email.status_code == disabled.status_code == 400
    assert wrong_password.json() == unknown_email.json() == disabled.json()


def test_password_guessing_is_slowed_down_per_account(browser: APIClient) -> None:
    for _ in range(10):
        assert sign_in(browser, password="wrong").status_code == 400

    blocked = sign_in(browser)
    assert blocked.status_code == 429
    assert int(blocked["Retry-After"]) > 0
    assert sign_in(browser, email="other@example.com").status_code == 400
