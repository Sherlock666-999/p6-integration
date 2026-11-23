"""Report verified artifact hashes and research status from the local registry."""

import json
import sqlite3
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_registry import ResearchRegistry


class Command(BaseCommand):
    help = "Inspect local research run reports and their artifact checksums."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--include-reports", action="store_true")

    def handle(self, *args, **options):
        try:
            runs = ResearchRegistry(options["archive"]).status()
        except (sqlite3.Error, ValueError) as error:
            raise CommandError("Research registry unavailable or integrity check failed") from error
        if not options["include_reports"]:
            runs = [{key: value for key, value in run.items() if key not in {"report", "manifest"}}
                    for run in runs]
        self.stdout.write(json.dumps({
            "runs": runs, "production_predictions_enabled": False,
            "status": "research_reports_only",
        }))
