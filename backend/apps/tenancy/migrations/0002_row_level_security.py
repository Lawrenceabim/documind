from django.db import migrations

from apps.tenancy.rls import CURRENT_USER, enable_rls


class Migration(migrations.Migration):
    dependencies = [("tenancy", "0001_initial")]

    operations = [
        enable_rls("tenancy_organisation", org_column="id"),
        enable_rls("tenancy_membership"),
        # Before an organisation is chosen, users can read their own memberships
        # and the organisations those point to. Read only: writes still need the
        # organisation context.
        migrations.RunSQL(
            sql=f"""
                CREATE POLICY own_memberships ON tenancy_membership
                    FOR SELECT USING (user_id = {CURRENT_USER});
                CREATE POLICY own_organisations ON tenancy_organisation
                    FOR SELECT USING (id IN (
                        SELECT organisation_id FROM tenancy_membership
                        WHERE user_id = {CURRENT_USER}
                    ));
            """,
            reverse_sql="""
                DROP POLICY own_organisations ON tenancy_organisation;
                DROP POLICY own_memberships ON tenancy_membership;
            """,
        ),
    ]
