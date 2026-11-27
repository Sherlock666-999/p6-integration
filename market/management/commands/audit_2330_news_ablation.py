"""Audit real retained same-date news and matured cash labels before any fit."""
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand, CommandError
from market.services.research_news_ablation import audit


class Command(BaseCommand):
    help = "Read-only P4 coverage audit. No definitive metrics when matched inputs are unavailable."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)

    def handle(self, *args, **options):
        try:
            report = audit(options["root"])
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
            raise CommandError("P4 coverage archive could not be verified") from error
        self.stdout.write(json.dumps(report, ensure_ascii=False, allow_nan=False))
