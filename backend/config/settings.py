"""Django settings for DocuMind.

All deployment-specific values come from environment variables (see .env.example).
"""

import ssl
from pathlib import Path

from .env import env_bool, env_int, env_list, env_str

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = env_bool("DJANGO_DEBUG", default=False)

# A secret key is mandatory outside debug mode, so a misconfigured production
# deploy fails loudly instead of running with a guessable key.
SECRET_KEY = env_str(
    "DJANGO_SECRET_KEY",
    default="insecure-dev-only-key" if DEBUG else None,
)

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1")
# Some hosts put the visitor's address for the site here, and their own in "Host".
USE_X_FORWARDED_HOST = env_bool("DJANGO_USE_X_FORWARDED_HOST", default=False)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.core",
    "apps.accounts",
    "apps.tenancy",
    "apps.knowledge",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_str("POSTGRES_DB", default="documind"),
        "USER": env_str("POSTGRES_USER", default="documind"),
        "PASSWORD": env_str("POSTGRES_PASSWORD", default="documind"),
        "HOST": env_str("POSTGRES_HOST", default="localhost"),
        "PORT": env_int("POSTGRES_PORT", default=5432),
        "CONN_MAX_AGE": env_int("POSTGRES_CONN_MAX_AGE", default=60),
    }
}

AUTH_USER_MODEL = "accounts.User"

# The admin site has no limit on sign-in attempts, so a public server leaves it off.
ADMIN_ENABLED = env_bool("ADMIN_ENABLED", default=DEBUG)

# Visitors can look around as this account without a password (ADR 0016). `manage.py
# prepare_demo` creates it. Empty means that there is no demo.
DEMO_EMAIL = env_str("DEMO_EMAIL", default="").strip().lower()

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_RESET_TIMEOUT = 60 * 60  # how long a reset link works, in seconds

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Uploaded files ----------------------------------------------------------

# The API and the worker must see the same folder. No URL serves it: files hold
# tenant data, so handing one out needs an authorisation check (ADR 0004).
MEDIA_ROOT = env_str("FILE_STORAGE_ROOT", default=str(BASE_DIR / "media"))
MAX_UPLOAD_BYTES = env_int("MAX_UPLOAD_BYTES", default=25 * 1024 * 1024)
# Limits for a small public server. 0 means no limit.
MAX_PASSAGES_PER_DOCUMENT = env_int("MAX_PASSAGES_PER_DOCUMENT", default=0)
MAX_DOCUMENTS_PER_ORGANISATION = env_int("MAX_DOCUMENTS_PER_ORGANISATION", default=0)
PARSE_TIMEOUT_SECONDS = env_int("PARSE_TIMEOUT_SECONDS", default=120)
# Off: a file is deleted as soon as its passages are stored. Then it cannot be indexed again
# after an upgrade.
KEEP_UPLOADED_FILES = env_bool("KEEP_UPLOADED_FILES", default=True)

# --- Embedding model ---------------------------------------------------------

# Filled by `python -m rag.model_download`. The Docker image already contains it.
EMBEDDING_MODEL_DIR = env_str("EMBEDDING_MODEL_DIR", default=str(BASE_DIR / "models"))
# Loading takes seconds. With this, a server that starts for its first visitor begins at once
# and not at their first question.
PRELOAD_EMBEDDING_MODEL = env_bool("PRELOAD_EMBEDDING_MODEL", default=False)

# --- Language model ----------------------------------------------------------

# Any server with the OpenAI-style chat API. Docker Compose runs one locally, so
# passages stay on the machine (ADR 0010).
LLM_BASE_URL = env_str("LLM_BASE_URL", default="http://localhost:8080/v1")
LLM_MODEL = env_str("LLM_MODEL", default="qwen3.5-4b")
LLM_API_KEY = env_str("LLM_API_KEY", default="")
# A busy laptop needs minutes. frontend/nginx.conf has to wait longer than this.
LLM_TIMEOUT_SECONDS = env_int("LLM_TIMEOUT_SECONDS", default=300)
# Models that think first need more room, because their thoughts count too.
LLM_MAX_TOKENS = env_int("LLM_MAX_TOKENS", default=800)
# "low", "medium" or "high" for models that have this setting. Empty: do not send it.
LLM_REASONING_EFFORT = env_str("LLM_REASONING_EFFORT", default="")
# Some models answer an English question in German. This tells the model which language the
# question is in, whenever that is certain.
LLM_NAME_QUESTION_LANGUAGE = env_bool("LLM_NAME_QUESTION_LANGUAGE", default=False)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Django REST framework and OpenAPI -------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Closed by default: a view has to opt out to be public.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.NewestFirstPagination",
    # Proxies in front of the API. Without this, DRF believes any X-Forwarded-For header,
    # so a caller could invent a new address for each request.
    "NUM_PROXIES": env_int("TRUSTED_PROXIES", default=0),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "DocuMind API",
    "DESCRIPTION": "Ingest documents, retrieve passages and get cited answers.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # Lets the docs page show a file picker for uploads.
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {"DocumentStatus": "apps.knowledge.models.DocumentVersion.Status"},
    # Serve Swagger UI ourselves: no third-party script runs on a page that shares
    # the user's session, and the docs work offline.
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
}

# --- Email -------------------------------------------------------------------

# Where people open the site. Links in emails start with it.
SITE_URL = env_str("SITE_URL", default="http://localhost:3000").rstrip("/")

EMAIL_HOST = env_str("EMAIL_HOST", default="")
EMAIL_PORT = env_int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = env_str("EMAIL_FROM", default="DocuMind <documind@localhost>")

# Docker Compose has an inbox for trying emails out. It is used until EMAIL_HOST is set.
TEST_INBOX_URL = "" if EMAIL_HOST else env_str("TEST_INBOX_URL", default="")
if TEST_INBOX_URL:
    EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS = "mail", 1025, False
EMAIL_ENABLED = bool(EMAIL_HOST)

# Without a worker, the server itself looks up the account and sends the email. An answer to
# "forgot password" then waits at least this long, so that its speed does not say who has an
# account.
PASSWORD_RESET_SECONDS = env_int("PASSWORD_RESET_SECONDS", default=0)

# --- Sign-up -----------------------------------------------------------------

# Whom people can ask about their data. The privacy page shows it to everybody.
CONTACT_EMAIL = env_str("CONTACT_EMAIL", default="").strip()
# Anybody can make an account, after confirming their email (ADR 0019).
SIGN_UP_ENABLED = (
    env_bool("SIGN_UP_ENABLED", default=False) and EMAIL_ENABLED and bool(CONTACT_EMAIL)
)
# The account with this address has no daily limit of answers. Empty means nobody.
OWNER_EMAIL = env_str("OWNER_EMAIL", default="").strip().lower()
# Accounts are deleted this many days after they were made, with everything in them. Not those
# of staff, and not the demo's. 0 means never.
ACCOUNT_DAYS = env_int("ACCOUNT_DAYS", default=0)

# --- Celery -----------------------------------------------------------------

REDIS_URL = env_str("REDIS_URL", default="redis://localhost:6379/0")
CELERY_BROKER_URL = REDIS_URL
if REDIS_URL.startswith("rediss:"):
    # Celery would encrypt the connection but not check whose server it is.
    CELERY_BROKER_USE_SSL = {"ssl_cert_reqs": ssl.CERT_REQUIRED}
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1

# --- Usage limits -----------------------------------------------------------

# Counters live in Redis, so every API process shares them. The cache uses the same Redis
# database as Celery's queue: never call cache.clear(), which would delete queued tasks.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "documind",
        "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 1},
    }
}

# Enforced in apps/tenancy/limits.py. A limit of 0 switches that use off.
USAGE_LIMITS = {
    "requests_per_minute_per_address": env_int("REQUESTS_PER_MINUTE_PER_ADDRESS", default=600),
    "sign_ins_per_minute_per_account": env_int("SIGN_INS_PER_MINUTE_PER_ACCOUNT", default=10),
    "password_resets_per_hour_per_account": env_int(
        "PASSWORD_RESETS_PER_HOUR_PER_ACCOUNT", default=5
    ),
    "requests_per_minute": env_int("REQUESTS_PER_MINUTE", default=120),
    "uploads_per_day": env_int("UPLOADS_PER_DAY", default=200),
    "answers_per_minute": env_int("ANSWERS_PER_MINUTE", default=10),
    "answers_per_day": env_int("ANSWERS_PER_DAY", default=200),
    "new_organisations_per_day": env_int("NEW_ORGANISATIONS_PER_DAY", default=10),
    # Visitors of the demo share this one.
    "demo_answers_per_day": env_int(
        "DEMO_ANSWERS_PER_DAY", default=env_int("ANSWERS_PER_DAY", default=200)
    ),
    # For all organisations together, without the demo. They protect the free allowance of a
    # host. The defaults are so high that an organisation reaches its own limit first.
    "uploads_per_day_on_site": env_int("UPLOADS_PER_DAY_ON_SITE", default=100_000),
    "answers_per_day_on_site": env_int("ANSWERS_PER_DAY_ON_SITE", default=100_000),
    "sign_ups_per_hour_per_account": env_int("SIGN_UPS_PER_HOUR_PER_ACCOUNT", default=3),
    "sign_ups_per_day_per_address": env_int("SIGN_UPS_PER_DAY_PER_ADDRESS", default=10),
    "sign_ups_per_day_on_site": env_int("SIGN_UPS_PER_DAY_ON_SITE", default=100),
}

# --- Security hardening outside debug ---------------------------------------

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", default=0)
    SECURE_CONTENT_TYPE_NOSNIFF = True

# --- Logging ----------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", default="INFO")},
}
