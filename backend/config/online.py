"""Sets up the public demo on hosted services: python -m config.online FOLDER

Reads the addresses and keys from FOLDER/accounts.env, fills the database, and writes
FOLDER/vercel.env with every setting that the server needs. Run it again after changing the
documents or the tables. Never prints a password. See docs/demo.md.
"""

import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import redis

from rag.chat import OpenAiCompatibleModel

APP_USER = "documind_app"
PUBLIC_FOLDERS = ("evaluation/corpus", "evaluation/corpus-demo")
MODEL = {
    "LLM_BASE_URL": "https://api.groq.com/openai/v1",
    "LLM_MODEL": "openai/gpt-oss-120b",
    "LLM_REASONING_EFFORT": "low",
    "LLM_MAX_TOKENS": "1500",
    "LLM_TIMEOUT_SECONDS": "45",
    "LLM_NAME_QUESTION_LANGUAGE": "true",
}
SERVER = {
    "DJANGO_DEBUG": "false",
    # Vercel only passes on requests for the addresses of this project.
    "DJANGO_ALLOWED_HOSTS": ".vercel.app",
    "DJANGO_USE_X_FORWARDED_HOST": "true",
    "TRUSTED_PROXIES": "1",
    "PORT": "8000",  # where the container listens
    "FILE_STORAGE_ROOT": "/tmp/files",  # noqa: S108 - only while a file is being read
    "PRELOAD_EMBEDDING_MODEL": "true",
    "POSTGRES_CONN_MAX_AGE": "0",
    # Also check that the server is Neon's. "require" would only encrypt.
    "PGSSLMODE": "verify-full",
    "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt",
    "DEMO_EMAIL": "demo@example.com",
    # Groq's free plan has 100 answers a day and 10 requests a minute. The demo has its own share.
    # A follow-up needs two requests, and counts as two for the demo and the site.
    "DEMO_ANSWERS_PER_DAY": "60",
    "ANSWERS_PER_DAY_ON_SITE": "30",
    "ANSWERS_PER_DAY": "10",
    "ANSWERS_PER_MINUTE": "4",
}
# For people who sign up (ADR 0019). Vercel's free plan has 4 hours of processor time a month,
# and pauses everything when they are used up. Reading a document takes up to about 40 seconds.
ACCOUNTS = {
    "CELERY_TASK_ALWAYS_EAGER": "true",  # there is no worker
    "PASSWORD_RESET_SECONDS": "5",
    "ACCOUNT_DAYS": "7",
    "KEEP_UPLOADED_FILES": "false",
    "MAX_UPLOAD_BYTES": str(4 * 1024 * 1024),  # Vercel refuses requests above 4.5 MB
    "MAX_PASSAGES_PER_DOCUMENT": "240",
    "MAX_DOCUMENTS_PER_ORGANISATION": "3",
    "PARSE_TIMEOUT_SECONDS": "20",
    "UPLOADS_PER_DAY": "3",
    "UPLOADS_PER_DAY_ON_SITE": "10",
    "NEW_ORGANISATIONS_PER_DAY": "0",  # everybody gets one, or the limits would mean nothing
}


def main(folder: Path) -> None:
    accounts = read_env(folder / "accounts.env")
    owner = database(accounts.get("NEON", ""))
    redis_url = redis_address(accounts.get("UPSTASH", ""))
    # Kept from the last run, so that a server that is already online goes on working.
    before = read_env(folder / "vercel.env")
    settings = {
        **SERVER,
        **MODEL,
        **owner,
        "POSTGRES_USER": APP_USER,
        "POSTGRES_PASSWORD": before.get("POSTGRES_PASSWORD") or secrets.token_urlsafe(32),
        "DJANGO_SECRET_KEY": before.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(50),
        "REDIS_URL": redis_url,
        "LLM_API_KEY": accounts.get("GROQ", ""),
    }

    print("1. Checking the usage counter at Upstash", flush=True)
    try:
        redis.Redis.from_url(redis_url, socket_timeout=10, socket_connect_timeout=10).ping()
    except redis.RedisError as error:
        raise SystemExit(
            f"Upstash did not answer ({type(error).__name__}). Check UPSTASH."
        ) from None

    print("2. Checking the language model at Groq", flush=True)
    has_model = bool(settings["LLM_API_KEY"]) and model_answers(settings)

    print("3. Preparing the database at Neon", flush=True)
    # A pooled connection cannot run every change of the tables.
    direct = owner["POSTGRES_HOST"].replace("-pooler.", ".", 1)
    manage(
        settings
        | {**owner, "POSTGRES_HOST": direct}
        | {"APP_DB_USER": APP_USER, "APP_DB_PASSWORD": settings["POSTGRES_PASSWORD"]},
        "prepare_database",
    )
    print("4. Reading the public documents. This takes several minutes", flush=True)
    manage(settings, "prepare_demo", *PUBLIC_FOLDERS)

    # Only now, because the public documents may be longer than what visitors can upload.
    settings = settings | ACCOUNTS | email(accounts)
    text = "".join(f"{name}={value}\n" for name, value in sorted(settings.items()))
    (folder / "vercel.env").write_text(text)
    print("Done. The settings for Vercel are in online/vercel.env. Keep that file secret.")
    if not has_model:
        print("Groq did not accept the key, or there is none, so for now only search works.")


def email(accounts: dict[str, str]) -> dict[str, str]:
    """The settings for sending emails. Without them nobody can sign up."""
    address, password = accounts.get("GMAIL", ""), accounts.get("GMAIL_APP_PASSWORD", "")
    if not (address and password and accounts.get("SITE") and accounts.get("CONTACT")):
        print("Sign-up stays off: it needs GMAIL, GMAIL_APP_PASSWORD, SITE and CONTACT.")
        return {}
    return {
        "SIGN_UP_ENABLED": "true",
        "SITE_URL": accounts["SITE"],
        "EMAIL_HOST": "smtp.gmail.com",
        "CONTACT_EMAIL": accounts["CONTACT"],
        "EMAIL_HOST_USER": address,
        "EMAIL_HOST_PASSWORD": password.replace(" ", ""),  # Google shows it in groups of four
        "EMAIL_FROM": f"DocuMind <{address}>",
        "OWNER_EMAIL": accounts.get("OWNER", ""),
    }


def read_env(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    # utf-8-sig, because Notepad can put an invisible mark at the start.
    lines = path.read_text("utf-8-sig").splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.strip(): value.strip().strip("\"'") for name, value in pairs}


def database(pasted: str) -> dict[str, str]:
    """The settings for an address, also if a whole command like psql '...' was pasted."""
    found = re.search(r"postgres(?:ql)?://[^\s'\"]+", pasted)
    address = urlsplit(found[0]) if found else None
    if not address or not address.hostname or not address.username or not address.password:
        raise SystemExit("NEON in accounts.env must have the text that starts with postgresql://")
    return {
        "POSTGRES_HOST": address.hostname,
        "POSTGRES_PORT": str(address.port or 5432),
        "POSTGRES_DB": unquote(address.path.lstrip("/")),
        "POSTGRES_USER": unquote(address.username),
        "POSTGRES_PASSWORD": unquote(address.password),
    }


def redis_address(pasted: str) -> str:
    """The address, from an address or from the redis-cli command that Upstash shows."""
    if found := re.search(r"rediss?://([^\s'\"]+)", pasted):
        # Upstash only takes encrypted connections, but its command says redis:// as well.
        return f"rediss://{found[1]}"
    options = dict(re.findall(r"-([ahp])\s+([^\s'\"]+)", pasted))
    if "a" in options and "h" in options:
        return f"rediss://default:{options['a']}@{options['h']}:{options.get('p', '6379')}"
    raise SystemExit("UPSTASH in accounts.env must have the redis-cli command from Upstash.")


def model_answers(settings: dict[str, str]) -> bool:
    return OpenAiCompatibleModel(
        base_url=settings["LLM_BASE_URL"],
        name=settings["LLM_MODEL"],
        api_key=settings["LLM_API_KEY"],
    ).is_ready()


def manage(settings: dict[str, str], *command: str) -> None:
    result = subprocess.run([sys.executable, "manage.py", *command], env=os.environ | settings)  # noqa: S603
    if result.returncode:
        raise SystemExit("That did not work. The reason is in the lines above.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
