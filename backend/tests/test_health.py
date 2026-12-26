from unittest import mock

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core import health


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def test_liveness_needs_no_dependencies(client: APIClient) -> None:
    response = client.get(reverse("core:health-live"))

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.django_db
def test_readiness_ok_when_dependencies_are_up(client: APIClient, app_role: None) -> None:
    with mock.patch.object(health, "check_broker", return_value=None):
        response = client.get(reverse("core:health-ready"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "broker": "ok"}}


@pytest.mark.django_db
def test_readiness_503_when_connected_as_the_table_owner(client: APIClient) -> None:
    with mock.patch.object(health, "check_broker", return_value=None):
        response = client.get(reverse("core:health-ready"))

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "unsafe role"


@pytest.mark.django_db
def test_readiness_503_when_broker_is_down(client: APIClient) -> None:
    with mock.patch.object(health, "check_broker", return_value="unavailable"):
        response = client.get(reverse("core:health-ready"))

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["broker"] == "unavailable"


def test_broker_check_reports_failure_without_leaking_details() -> None:
    with mock.patch("redis.Redis.ping", side_effect=ConnectionError("secret-host:6379 refused")):
        assert health.check_broker() == "unavailable"
