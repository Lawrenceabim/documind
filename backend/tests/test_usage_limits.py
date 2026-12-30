"""Usage limits: what is counted, for whom, and what happens at the limit."""

from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from django.urls import reverse
from redis.exceptions import ConnectionError as RedisDown
from rest_framework.request import Request
from rest_framework.response import Response

from apps.tenancy import limits
from apps.tenancy.models import Role
from apps.tenancy.views import OrganisationScopedView

from .conftest import Tenant, add_member, client_for, url
from .test_api_keys import kb_list, make_key, with_key

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def limit(settings: Any) -> Any:
    settings.USAGE_LIMITS = dict(settings.USAGE_LIMITS)
    return settings.USAGE_LIMITS


@pytest.fixture(autouse=True)
def clock() -> Iterator[mock.Mock]:
    """A fixed time, 20 seconds into a minute, so no test runs across a boundary."""
    with mock.patch("apps.tenancy.limits.time.time", return_value=1_800_000_020.0) as clock:
        yield clock


class CostlyView(OrganisationScopedView):
    """Limited the way the answer endpoint should be."""

    allows_api_keys = True
    throttle_classes = (
        *OrganisationScopedView.throttle_classes,
        limits.AnswersPerMinute,
        limits.AnswersPerDay,
    )

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response({})


def ask(tenant: Tenant, client: Any) -> Any:
    request = client.get("/").wsgi_request  # carries the client's session or API key
    return CostlyView.as_view()(request, org_id=tenant.organisation.id)


def answers_used(tenant: Tenant) -> int:
    usage = tenant.client.get(reverse("tenancy:usage", args=[tenant.organisation.id]))
    return usage.json()["answers"]["used"]


def test_a_caller_over_the_limit_is_told_when_to_retry(
    acme: Tenant, app_role: None, limit: Any, clock: mock.Mock
) -> None:
    limit["requests_per_minute"] = 2
    assert [acme.client.get(kb_list(acme)).status_code for _ in range(3)] == [200, 200, 429]

    refused = acme.client.get(kb_list(acme))
    assert refused["Retry-After"] == "40"
    assert "The limit is 2 per minute." in refused.json()["detail"]
    clock.return_value += 40
    assert acme.client.get(kb_list(acme)).status_code == 200


def test_keys_and_people_are_counted_separately(
    acme: Tenant, limit: Any, request: pytest.FixtureRequest
) -> None:
    clients = [acme.client, with_key(make_key(acme)[1]), with_key(make_key(acme)[1])]
    request.getfixturevalue("app_role")
    limit["requests_per_minute"] = 1
    assert [client.get(kb_list(acme)).status_code for client in clients] == [200] * 3
    assert [client.get(kb_list(acme)).status_code for client in clients] == [429] * 3


def test_guessing_keys_is_limited_by_address_and_the_header_cannot_fake_one(
    acme: Tenant, app_role: None, limit: Any
) -> None:
    limit["requests_per_minute_per_address"] = 2
    client = with_key("documind_guess")
    statuses = [
        client.get(kb_list(acme), HTTP_X_FORWARDED_FOR=f"10.0.0.{n}").status_code for n in range(3)
    ]
    assert statuses == [401, 401, 429]
    assert client.get(kb_list(acme), REMOTE_ADDR="192.0.2.7").status_code == 401


def test_uploads_per_day_are_shared_by_the_organisation(
    acme: Tenant, globex: Tenant, upload: Any, limit: Any
) -> None:
    limit["uploads_per_day"] = 1
    colleague = client_for(add_member(acme.organisation, "editor@acme.example", Role.EDITOR))

    assert upload(acme).status_code == 201
    refused = colleague.post(url(acme, "document-list"))
    assert refused.status_code == 429
    message = "This organisation has used its 1 uploads for today. Try again tomorrow."
    assert refused.json()["detail"] == message
    assert int(refused["Retry-After"]) > 3600
    # Reading still works, and other organisations are not affected.
    assert colleague.get(url(acme, "document-list")).status_code == 200
    assert upload(globex).status_code == 201


def test_daily_limit_counts_answers_and_resets_the_next_day(
    acme: Tenant, limit: Any, clock: mock.Mock
) -> None:
    limit["answers_per_day"] = 2
    assert [ask(acme, acme.client).status_code for _ in range(3)] == [200, 200, 429]
    assert answers_used(acme) == 2
    clock.return_value += limits.DAY
    assert ask(acme, acme.client).status_code == 200


def test_a_client_in_a_loop_does_not_use_up_the_daily_limit(acme: Tenant, limit: Any) -> None:
    limit["answers_per_minute"] = 1
    assert [ask(acme, acme.client).status_code for _ in range(5)] == [200] + [429] * 4
    assert answers_used(acme) == 1


def test_zero_switches_a_use_off(acme: Tenant, limit: Any) -> None:
    limit["answers_per_day"] = 0
    assert ask(acme, acme.client).status_code == 429


def test_new_organisations_are_limited_per_person(acme: Tenant, app_role: None, limit: Any) -> None:
    limit["new_organisations_per_day"] = 1
    address = reverse("tenancy:organisation-list")
    client = acme.client
    assert [client.post(address, {"name": "x"}).status_code for _ in range(2)] == [201, 429]
    assert client.get(address).status_code == 200


def test_without_redis_reading_works_but_costly_work_is_refused(acme: Tenant) -> None:
    with mock.patch("apps.tenancy.limits.cache") as cache:
        cache.add.side_effect = cache.get.side_effect = RedisDown("refused")
        assert acme.client.get(kb_list(acme)).status_code == 200
        assert acme.client.post(url(acme, "document-list")).status_code == 503
        assert ask(acme, acme.client).status_code == 503
        usage = reverse("tenancy:usage", args=[acme.organisation.id])
        assert acme.client.get(usage).status_code == 503


def test_usage_shows_todays_uploads(acme: Tenant, upload: Any, limit: Any) -> None:
    upload(acme)
    usage = acme.client.get(reverse("tenancy:usage", args=[acme.organisation.id])).json()
    assert usage["uploads"] == {"used": 1, "limit": limit["uploads_per_day"]}
