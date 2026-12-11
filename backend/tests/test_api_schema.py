from django.urls import reverse
from rest_framework.test import APIClient


def test_openapi_schema_is_served() -> None:
    response = APIClient().get(reverse("schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json")

    assert response.status_code == 200
    assert "/api/v1/health/ready/" in response.json()["paths"]


def test_swagger_ui_is_served() -> None:
    response = APIClient().get(reverse("swagger-ui"))

    assert response.status_code == 200
