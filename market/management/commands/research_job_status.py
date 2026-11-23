"""Read committed batch progress from an independent research archive."""

import json
import sqlite3
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_price_store import ResearchPriceStore


class Command(BaseCommand):
    help = "Show committed research sync cursors from a specified SQLite archive."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--runs", action="store_true")

    def handle(self, *args, archive, **options):
        try:
            store = ResearchPriceStore(archive)
            jobs = store.jobs()
            runs = store.runs() if options["runs"] else None
        except sqlite3.Error as exc:
            raise CommandError("The research price archive is missing or unreadable.") from exc
        self.stdout.write(json.dumps({
            "scope": "committed_research_batches",
            "jobs": jobs,
            **({"runs": runs} if runs is not None else {}),
        }, ensure_ascii=True))
