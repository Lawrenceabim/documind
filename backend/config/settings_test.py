"""Settings for the test suite and static analysis: safe defaults, no secrets needed."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-secret")
os.environ.setdefault("DJANGO_SECURE_SSL_REDIRECT", "false")
os.environ.setdefault("ADMIN_ENABLED", "true")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")  # run tasks inline, no worker needed

from .settings import *  # noqa: F403

EMAIL_ENABLED = True  # Django keeps the emails of a test in memory
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast tests only

# Counters in memory, so the tests need no Redis.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
