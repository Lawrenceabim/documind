from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.accounts.models import User
from apps.knowledge.models import Document, DocumentVersion, KnowledgeBase
from apps.knowledge.services import add_document, delete_document, update_document
from apps.tenancy.context import set_current_user, tenant_context
from apps.tenancy.models import Membership, Organisation, Role
from config.celery import app as celery_app

_UNREAD = (DocumentVersion.Status.PENDING, DocumentVersion.Status.FAILED)


class Command(BaseCommand):
    help = (
        "Create the account and the documents of the public demo, or bring them up to date. "
        "Indexes here and now, so it needs no worker and no Redis."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("folders", nargs="+", type=Path, help="Everything in them is public.")
        parser.add_argument("--organisation", default="Demo")
        parser.add_argument("--knowledge-base", default="Cybersecurity rules")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEMO_EMAIL:
            raise CommandError("Set DEMO_EMAIL first.")
        paths = [p for folder in options["folders"] for p in _files(folder)]
        if len({p.name for p in paths}) < len(paths):
            raise CommandError("Two files have the same name.")
        celery_app.conf.task_always_eager = True

        organisation = _organisation(options["organisation"])
        with tenant_context(organisation.id):
            knowledge_base, _ = KnowledgeBase.objects.get_or_create(
                organisation=organisation, name=options["knowledge_base"]
            )
            for document in Document.objects.filter(knowledge_base=knowledge_base):
                if document.name not in {p.name for p in paths}:
                    delete_document(document)
                    self.stdout.write(f"Removed {document.name}")
                elif document.versions.filter(status__in=_UNREAD).exists():
                    # The last run was interrupted, and the stored file may be gone.
                    delete_document(document)
        for path in paths:
            self.stdout.write(f"Indexing {path.name}")
            # One transaction for each file. Indexing starts when it ends.
            with tenant_context(organisation.id):
                _store(knowledge_base, path)

        with tenant_context(organisation.id):
            versions = DocumentVersion.objects.filter(document__knowledge_base=knowledge_base)
            unread = [v for v in versions if v.status in _UNREAD]
        if unread:
            raise CommandError("\n".join(f"{v.name}: {v.error or 'not indexed'}" for v in unread))
        self.stdout.write(self.style.SUCCESS(f"The demo has {len(paths)} documents."))


def _files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        raise CommandError(f"There is no folder {folder}.")
    return sorted(path for path in folder.iterdir() if path.is_file())


def _store(knowledge_base: KnowledgeBase, path: Path) -> None:
    file = SimpleUploadedFile(path.name, path.read_bytes())
    document = Document.objects.filter(knowledge_base=knowledge_base, name=path.name).first()
    if document:
        update_document(document, file)
    else:
        add_document(knowledge_base=knowledge_base, upload=file)


@transaction.atomic
def _organisation(name: str) -> Organisation:
    """The one organisation that the demo account can see. Nobody owns it."""
    user = User.objects.filter(email=settings.DEMO_EMAIL).first()
    if user is None:
        # Without a password, so the only way in is the demo button.
        user = User.objects.create_user(settings.DEMO_EMAIL)
    elif user.has_usable_password() or user.is_staff or user.is_superuser:
        raise CommandError(f"{user.email} is a person's account. Choose another DEMO_EMAIL.")
    set_current_user(user.id)
    membership = Membership.objects.select_related("organisation").filter(user=user).first()
    if membership:
        return membership.organisation
    organisation = Organisation(name=name)
    with tenant_context(organisation.id):
        organisation.save(force_insert=True)
        Membership.objects.create(organisation=organisation, user=user, role=Role.VIEWER)
    return organisation
