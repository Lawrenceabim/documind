"""The restricted Postgres role that the API and worker connect as."""

from django.db import connection
from psycopg import sql


def provision_app_role(name: str, password: str) -> None:
    """Create or update the runtime role and grant it access to rows only.

    Run as the table owner after migrating. It is safe to run repeatedly.
    """
    role = sql.Identifier(name)
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_user")
        if cursor.fetchone() == (name,):
            raise ValueError("The app role must be different from the role that owns the tables")

        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [name])
        verb = sql.SQL("ALTER" if cursor.fetchone() else "CREATE")
        cursor.execute(
            sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(verb, role, sql.Literal(password))
        )
        for statement in (
            "GRANT USAGE ON SCHEMA public TO {}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}",
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}",
            "REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM {}",
        ):
            cursor.execute(sql.SQL(statement).format(role))

        if bypasses_rls(name):
            raise ValueError(f"Role {name} can bypass row-level security")


def bypasses_rls(role: str | None = None) -> bool:
    """True if a role (by default the connected one) is exempt from the policies."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT r.rolsuper OR r.rolbypassrls OR EXISTS (
                SELECT 1 FROM pg_class c
                WHERE c.relrowsecurity AND pg_has_role(r.oid, c.relowner, 'USAGE')
            )
            FROM pg_roles r WHERE r.rolname = coalesce(%s, current_user)
            """,
            [role],
        )
        row = cursor.fetchone()
    return row is None or bool(row[0])
