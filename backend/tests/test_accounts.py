import pytest
from django.db import IntegrityError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_database_rejects_mixed_case_emails() -> None:
    with pytest.raises(IntegrityError, match="user_email_lowercase"):
        User.objects.bulk_create([User(email="Someone@Example.com")])


def test_admin_can_add_users_as_the_app_role(app_role: None) -> None:
    admin = User.objects.create_superuser("admin@example.com", "s3cret-passphrase")
    client = APIClient()
    client.force_login(admin)

    response = client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "New@Example.com",
            "usable_password": "true",
            "password1": "another-s3cret-phrase",
            "password2": "another-s3cret-phrase",
        },
    )

    assert response.status_code == 302
    created = User.objects.get(email="new@example.com")
    assert client.get(reverse("admin:accounts_user_change", args=[created.pk])).status_code == 200
