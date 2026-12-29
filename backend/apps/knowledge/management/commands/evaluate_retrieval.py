import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.knowledge.evaluation import evaluate
from rag.evaluation import GoldenSetError, load_golden_set, report

_DATA = Path(settings.BASE_DIR) / "evaluation"


class Command(BaseCommand):
    help = (
        "Measure search quality on test questions with known answers. "
        "Stored documents are neither used nor changed."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--golden-set", type=Path, default=_DATA / "golden-set.json", help="Test questions."
        )
        parser.add_argument(
            "--corpus",
            type=Path,
            nargs="+",
            default=[_DATA / "corpus"],
            help="Folders with the documents. All of them are searched together.",
        )
        parser.add_argument("--output", type=Path, help="Also save the full results as JSON.")

    def handle(self, *args: Any, **options: Any) -> None:
        self.stderr.write("Indexing and searching. This takes a few minutes.")
        try:
            run = evaluate(load_golden_set(options["golden_set"]), *options["corpus"])
        except (GoldenSetError, OSError) as error:
            raise CommandError(str(error)) from error
        if output := options["output"]:
            output.write_text(json.dumps(run, ensure_ascii=False) + "\n", encoding="utf-8")
        self.stdout.write(report(run))
