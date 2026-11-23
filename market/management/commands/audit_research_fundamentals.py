"""Read financial release coverage from an existing research archive."""

import json
import sqlite3
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_fundamentals import ResearchFundamentalStore


class Command(BaseCommand):
    help = "Report retained financial periods, revisions and unknown availability."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)

    def handle(self, *args, archive, **options):
        try:
            coverage = ResearchFundamentalStore(archive).release_coverage()
        except sqlite3.Error as error:
            raise CommandError("Financial research archive is missing or unreadable") from error
        self.stdout.write(json.dumps({
            "scope": "research_fundamental_releases", "series": coverage,
        }))
