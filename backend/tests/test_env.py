import pytest
from django.core.exceptions import ImproperlyConfigured

from config.env import env_bool, env_int, env_list, env_str


def test_env_str_required_without_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DOCUMIND_TEST_VAR", raising=False)
    with pytest.raises(ImproperlyConfigured):
        env_str("DOCUMIND_TEST_VAR")


@pytest.mark.parametrize(("raw", "expected"), [("true", True), ("1", True), ("off", False)])
def test_env_bool_parses(monkeypatch: pytest.MonkeyPatch, raw: str, expected: bool) -> None:
    monkeypatch.setenv("DOCUMIND_TEST_VAR", raw)
    assert env_bool("DOCUMIND_TEST_VAR") is expected


def test_env_bool_rejects_garbage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_TEST_VAR", "maybe")
    with pytest.raises(ImproperlyConfigured):
        env_bool("DOCUMIND_TEST_VAR")


def test_env_int_rejects_garbage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_TEST_VAR", "five")
    with pytest.raises(ImproperlyConfigured):
        env_int("DOCUMIND_TEST_VAR", default=1)


def test_env_list_splits_and_trims(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_TEST_VAR", " a, b ,,c ")
    assert env_list("DOCUMIND_TEST_VAR") == ["a", "b", "c"]
