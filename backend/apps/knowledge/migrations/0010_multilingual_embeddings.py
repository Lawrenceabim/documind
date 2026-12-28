import pgvector.django
from django.db import migrations


class Migration(migrations.Migration):
    """Vectors of the multilingual model, which have another length.

    The old ones cannot be converted. Documents are found by keyword only until the
    worker has indexed them again.
    """

    dependencies = [("knowledge", "0009_search_in_each_language")]

    operations = [
        migrations.RemoveField(model_name="chunk", name="embedding"),
        migrations.AddField(
            model_name="chunk",
            name="embedding",
            field=pgvector.django.HalfVectorField(dimensions=768, null=True),
        ),
    ]
