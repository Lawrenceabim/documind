"""Tells Postgres which user and organisation the current transaction acts for.

Row-level security policies compare rows with these session settings. They are set
with SET LOCAL semantics, so they vanish when the transaction ends. A pooled
connection therefore can never carry one request's tenant into the next.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from django.db import connection, transaction

ORG_SETTING = "app.current_org_id"
USER_SETTING = "app.current_user_id"
KEY_HASH_SETTING = "app.current_key_hash"


def _set_local(name: str, value: uuid.UUID | str | None) -> None:
    if not connection.in_atomic_block:
        # Outside a transaction the setting would be discarded immediately, and
        # the following queries would silently return nothing.
        raise RuntimeError("Tenant context can only be set inside a transaction")
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config(%s, %s, true)", [name, str(value or "")])


def _current(name: str) -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT coalesce(current_setting(%s, true), '')", [name])
        row = cursor.fetchone()
    return str(row[0]) if row else ""


def set_current_user(user_id: uuid.UUID) -> None:
    _set_local(USER_SETTING, user_id)


def set_current_org(org_id: uuid.UUID) -> None:
    """Grant this transaction access to one organisation. Check membership first."""
    _set_local(ORG_SETTING, org_id)


def set_current_key_hash(key_hash: str) -> None:
    """Let this transaction read the one API key with this hash, before its tenant is known."""
    _set_local(KEY_HASH_SETTING, key_hash)


@contextmanager
def tenant_context(org_id: uuid.UUID) -> Iterator[None]:
    """Run a block for one organisation. Use this in Celery tasks and scripts."""
    with transaction.atomic():
        previous = _current(ORG_SETTING)
        set_current_org(org_id)
        yield
        # Only reached on success. On an error the rollback restores the value.
        _set_local(ORG_SETTING, previous)
