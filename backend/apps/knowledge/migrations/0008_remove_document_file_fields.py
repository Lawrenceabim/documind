from django.db import migrations


class Migration(migrations.Migration):
    # Separate from the copy in 0007, because Postgres cannot change a table in the same
    # transaction that added rows referring to it.
    dependencies = [("knowledge", "0007_document_versions")]

    operations = [
        migrations.RemoveConstraint(
            model_name="document",
            name="document_status_valid",
        ),
        migrations.RemoveField(
            model_name="document",
            name="chunk_count",
        ),
        migrations.RemoveField(
            model_name="document",
            name="error",
        ),
        migrations.RemoveField(
            model_name="document",
            name="file",
        ),
        migrations.RemoveField(
            model_name="document",
            name="index_version",
        ),
        migrations.RemoveField(
            model_name="document",
            name="size_bytes",
        ),
        migrations.RemoveField(
            model_name="document",
            name="status",
        ),
    ]
