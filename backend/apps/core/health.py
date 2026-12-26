"""Dependency checks used by the readiness endpoint.

Each check returns None when healthy or a short, non-sensitive error string.
Details stay in the logs, never in the HTTP response.
"""

import logging

import redis
from django.conf import settings
from django.db import connection

from apps.tenancy.database import bypasses_rls

logger = logging.getLogger(__name__)


def check_database() -> str | None:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        if bypasses_rls():
            logger.error("The database role bypasses row-level security. Use the app role.")
            return "unsafe role"
    except Exception:
        logger.exception("Database health check failed")
        return "unavailable"
    return None


def check_broker() -> str | None:
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1
        )
        client.ping()
    except Exception:
        logger.exception("Broker health check failed")
        return "unavailable"
    return None
