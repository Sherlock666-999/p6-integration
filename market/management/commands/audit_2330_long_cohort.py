"""Recheck the frozen 2330 126-session cohort without modifying its archives."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from django.core.management.base import BaseCommand, CommandError

from market.services.research_long_cohort_audit import audit_2330_126_cohort


class Command(BaseCommand):
    help = "Revalidate the retained TWSE 2330 126-session cohort and write a new audit report."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--evidence", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)

    def handle(self, *args, **options):
        try:
            report = audit_2330_126_cohort(options["root"], options["evidence"],
                as_of=datetime.now(timezone.utc), training_cutoff=datetime.fromisoformat("2025-01-01T00:00:00+08:00"))
            with options["output"].open("x", encoding="utf-8") as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        except (KeyError, OSError, sqlite3.Error, TypeError, ValueError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps({key: report[key] for key in (
            "checked", "retained_settlements", "verified_original_benchmark_receipts", "qualified_training", "qualified_nonoverlapping_windows",
            "later_retained_settlements", "blocking_counts")}, ensure_ascii=False))
