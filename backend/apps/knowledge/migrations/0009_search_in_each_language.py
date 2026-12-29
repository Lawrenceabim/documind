import django.contrib.postgres.search
from django.db import migrations, models

import apps.knowledge.models


class Migration(migrations.Migration):
    """Keyword search by the language of each document instead of always English.

    Passages keep the English rules until the worker has indexed their document again.
    """

    dependencies = [("knowledge", "0008_remove_document_file_fields")]

    operations = [
        migrations.AddField(
            model_name="chunk",
            name="search_config",
            field=apps.knowledge.models.SearchConfigField(default="english"),
        ),
        migrations.AlterField(
            model_name="chunk",
            name="search_config",
            field=apps.knowledge.models.SearchConfigField(default="simple"),
        ),
        # Postgres cannot change the expression of a generated column.
        migrations.RemoveField(model_name="chunk", name="search_vector"),
        migrations.AddField(
            model_name="chunk",
            name="search_vector",
            field=models.GeneratedField(
                db_persist=True,
                expression=django.contrib.postgres.search.SearchVector(
                    "text", config=models.F("search_config")
                ),
                output_field=django.contrib.postgres.search.SearchVectorField(),
            ),
        ),
    ]
