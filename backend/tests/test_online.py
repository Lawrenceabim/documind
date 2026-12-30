"""The command that prepares the hosted services of the public demo."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import redis

from config import online

NEON = (
    "postgresql://owner:p%40ss@ep-cool-123-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"
)
UPSTASH = "redis://default:s3cret@eu1-cat-1.upstash.io:6379"


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict[str, str], tuple[str, ...]]]:
    ran: list[Any] = []
    monkeypatch.setattr(
        online, "manage", lambda settings, *command: ran.append((settings, command))
    )
    monkeypatch.setattr(online, "model_answers", lambda settings: True)
    monkeypatch.setattr(redis.Redis, "ping", lambda self: True)
    return ran


def test_only_the_restricted_role_goes_online(
    tmp_path: Path, commands: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    # As copied from the websites, inside a command, and saved with Notepad.
    text = f"# mine\nNEON=psql '{NEON}'\nUPSTASH=redis-cli --tls -u {UPSTASH}\nGROQ= key \n"
    (tmp_path / "accounts.env").write_text(text, "utf-8-sig")
    online.main(tmp_path)

    (tables, prepare), (rows, fill) = commands
    assert (prepare, fill[0]) == (("prepare_database",), "prepare_demo")
    assert (tables["POSTGRES_USER"], tables["POSTGRES_PASSWORD"]) == ("owner", "p@ss")
    assert tables["POSTGRES_HOST"] == "ep-cool-123.eu-central-1.aws.neon.tech"
    assert tables["APP_DB_PASSWORD"] == rows["POSTGRES_PASSWORD"] != tables["POSTGRES_PASSWORD"]

    settings = online.read_env(tmp_path / "vercel.env")
    assert settings == rows | online.ACCOUNTS
    assert "EMAIL_HOST" not in settings
    assert settings["POSTGRES_USER"] == "documind_app"
    assert settings["POSTGRES_HOST"] == "ep-cool-123-pooler.eu-central-1.aws.neon.tech"
    assert settings["REDIS_URL"] == UPSTASH.replace("redis:", "rediss:")
    assert settings["LLM_API_KEY"] == "key"
    assert settings["PGSSLMODE"] == tables["PGSSLMODE"] == "verify-full"
    printed = capsys.readouterr().out
    for secret in ("p@ss", "s3cret", settings["POSTGRES_PASSWORD"], settings["DJANGO_SECRET_KEY"]):
        assert secret not in printed

    online.main(tmp_path)  # again: a server that is online keeps working
    assert online.read_env(tmp_path / "vercel.env") == settings


@pytest.mark.parametrize(
    ("text", "missing"), [("", "NEON"), ("NEON=ep-cool-123", "NEON"), (f"NEON={NEON}", "UPSTASH")]
)
def test_says_what_is_missing(tmp_path: Path, commands: Any, text: str, missing: str) -> None:
    (tmp_path / "accounts.env").write_text(text)
    with pytest.raises(SystemExit, match=missing):
        online.main(tmp_path)
    assert commands == []


def test_both_kinds_of_redis_command_work() -> None:
    address = UPSTASH.replace("redis:", "rediss:")
    assert online.redis_address(f"redis-cli --tls -u {UPSTASH}") == address
    command = "redis-cli --tls -a s3cret -h eu1-cat-1.upstash.io -p 6379"
    assert online.redis_address(command) == address


def test_the_task_queue_checks_the_certificate_of_its_server() -> None:
    code = "from config.celery import app; print(app.connection_for_write().ssl)"
    env = os.environ | {"REDIS_URL": "rediss://default:s3cret@localhost:1"}
    command = [sys.executable, "-c", code]
    result = subprocess.run(command, env=env, capture_output=True, text=True)  # noqa: S603
    assert "CERT_REQUIRED" in result.stdout
    assert "insecure" not in result.stderr


def test_sign_up_needs_an_address_that_sends_emails(tmp_path: Path, commands: Any) -> None:
    text = (
        f"NEON={NEON}\nUPSTASH={UPSTASH}\nGROQ=key\nGMAIL=site@gmail.com\n"
        "GMAIL_APP_PASSWORD=abcd efgh ijkl mnop\nSITE=https://site.example\nCONTACT=me@site.example\n"
        "OWNER=me@site.example\n"
    )
    (tmp_path / "accounts.env").write_text(text)
    online.main(tmp_path)
    settings = online.read_env(tmp_path / "vercel.env")
    assert settings["SIGN_UP_ENABLED"] == "true"
    assert settings["EMAIL_HOST_PASSWORD"] == "abcdefghijklmnop"  # noqa: S105
    assert settings["OWNER_EMAIL"] == "me@site.example"
    # The public documents are longer than what visitors may upload.
    assert "MAX_PASSAGES_PER_DOCUMENT" not in commands[1][0]
