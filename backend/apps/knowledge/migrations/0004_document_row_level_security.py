from django.db import migrations

from apps.tenancy.rls import enable_rls


class Migration(migrations.Migration):
    dependencies = [("knowledge", "0003_documents_and_chunks")]

    operations = [enable_rls("knowledge_document"), enable_rls("knowledge_chunk")]
