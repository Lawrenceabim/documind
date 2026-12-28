"""Building blocks for row-level security policies in migrations."""

from django.db.migrations import RunSQL

# NULLIF matters: once a setting has been used on a connection, Postgres reports
# it as '' rather than NULL. NULL matches no rows, so a missing context shows
# nothing instead of raising an error or, worse, showing everything.
CURRENT_ORG = "NULLIF(current_setting('app.current_org_id', true), '')::uuid"
CURRENT_USER = "NULLIF(current_setting('app.current_user_id', true), '')::uuid"

CURRENT_KEY_HASH = "NULLIF(current_setting('app.current_key_hash', true), '')"


def enable_rls(table: str, org_column: str = "organisation_id") -> RunSQL:
    """Limit reads and writes on a table to the current organisation.

    Every migration that creates a tenant-owned table must include this. The
    test suite fails if one is forgotten.
    """
    return RunSQL(
        sql=f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            CREATE POLICY tenant_isolation ON {table}
                USING ({org_column} = {CURRENT_ORG})
                WITH CHECK ({org_column} = {CURRENT_ORG});
        """,
        reverse_sql=f"""
            DROP POLICY tenant_isolation ON {table};
            ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
        """,
    )
