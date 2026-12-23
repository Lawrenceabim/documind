from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.tenancy.database import provision_app_role
from config.env import env_str


class Command(BaseCommand):
    help = "Apply migrations as the table owner, then set up the restricted role the app uses."

    def handle(self, *args: Any, **options: Any) -> None:
        call_command("migrate", interactive=False, verbosity=options["verbosity"])
        name = env_str("APP_DB_USER")
        provision_app_role(name, env_str("APP_DB_PASSWORD"))
        self.stdout.write(self.style.SUCCESS(f"Database ready. The app connects as {name}."))
