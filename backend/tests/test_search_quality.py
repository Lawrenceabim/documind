from statistics import fmean
from typing import Any

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from .conftest import Tenant

pytestmark = pytest.mark.django_db
URL = reverse("knowledge:search-quality")


def test_the_published_run_can_be_read_with_its_questions(acme: Tenant) -> None:
    quality = acme.client.get(URL).json()

    configs: list[dict[str, Any]] = quality["configs"]
    default = [config for config in configs if config["is_default"]]
    assert [config["name"] for config in default] == ["paragraph/hybrid"]
    assert default[0]["difference"] is None
    assert len(quality["questions"]) == 63
    for index, config in enumerate(configs):
        scores = [question["ndcg"][index] for question in quality["questions"]]
        assert fmean(scores) == pytest.approx(config["metrics"]["ndcg@10"])
        found = [question["first_hit"][index] is not None for question in quality["questions"]]
        assert found == [score > 0 for score in scores]
        if difference := config["difference"]:
            assert difference["low"] < difference["mean"] < difference["high"]


def test_visitors_cannot_read_it() -> None:
    assert APIClient().get(URL).status_code == 403
    assert APIClient().get(reverse("knowledge:language-model")).status_code == 403
