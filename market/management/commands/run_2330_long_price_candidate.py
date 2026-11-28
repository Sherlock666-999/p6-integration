"""Build an isolated 126-session research report from retained receipts."""
from datetime import datetime, timezone
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_long_price_candidate import build_price_candidate


class Command(BaseCommand):
    help = "Validate the frozen 2330 cohort and optionally fit the separate price-only research candidate."

    def add_arguments(self, parser):
        for name in ("root", "evidence", "raw-root", "supplement", "output"):
            parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        try:
            with options["output"].open("x", encoding="utf-8") as stream:
                report = build_price_candidate(options["root"], options["evidence"], options["raw_root"],
                    options["supplement"], now=datetime.now(timezone.utc), execute=options["execute"])
                json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        except (OSError, KeyError, ValueError) as error:
            raise CommandError(str(error)) from error
        fields = ("status", "selected", "signal_dates", "nonoverlapping_windows", "fit_calls", "verified_original_price_receipts")
        self.stdout.write(json.dumps({key: report[key] for key in fields}))
