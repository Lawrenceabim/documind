from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.knowledge.services import fill_missing_hashes, queue_outdated_documents
from apps.tenancy.database import bypasses_rls


class Command(BaseCommand):
    help = "Bring documents from older releases up to date. Run as the table owner."

    def handle(self, *args: Any, **options: Any) -> None:
        if not bypasses_rls():
            # Row-level security would hide every document, which looks like success.
            raise CommandError("Connect as the table owner, not as the app role.")
        hashed = fill_missing_hashes()
        count = queue_outdated_documents()
        self.stdout.write(self.style.SUCCESS(f"Files hashed for duplicate detection: {hashed}"))
        self.stdout.write(self.style.SUCCESS(f"Documents queued for indexing: {count}"))
