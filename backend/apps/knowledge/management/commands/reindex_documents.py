from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.knowledge.services import queue_outdated_documents
from apps.tenancy.database import bypasses_rls


class Command(BaseCommand):
    help = "Queue documents that were indexed by an older version. Run as the table owner."

    def handle(self, *args: Any, **options: Any) -> None:
        if not bypasses_rls():
            # Row-level security would hide every document, which looks like success.
            raise CommandError("Connect as the table owner, not as the app role.")
        count = queue_outdated_documents()
        self.stdout.write(self.style.SUCCESS(f"Documents queued for indexing: {count}"))
