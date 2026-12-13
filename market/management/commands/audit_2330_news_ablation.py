"""Audit real retained same-date news and matured cash labels before any fit."""
import json
from pathlib import Path
import sqlite3
from django.core.management.base import BaseCommand, CommandError
from market.services.research_news_ablation import audit
from market.services.research_target_contracts import decode_profile


class Command(BaseCommand):
    help = "Read-only P4 coverage audit. No definitive metrics when matched inputs are unavailable."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--evaluate-frozen", action="store_true",
                            help="Evaluate only after the prospective holdout's frozen settlement cutoff.")
        parser.add_argument("--cost-profile", type=Path, action="append", default=[],
                            help="Reviewed date-effective exact cash cost profile. Repeat in date order.")

    def handle(self, *args, **options):
        try:
            profiles = []
            if len(options["cost_profile"]) > 3:
                raise ValueError("At most three date-effective cost files")
            for path in options["cost_profile"]:
                with path.open("rb") as stream:
                    raw = stream.read(10001)
                if len(raw) > 10000:
                    raise ValueError("Cost file exceeds the research budget")
                profiles.append(decode_profile(json.loads(raw.decode("utf-8-sig"))))
            report = audit(options["root"], evaluate_frozen=options["evaluate_frozen"], cost_profiles=profiles)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
            raise CommandError("P4 coverage archive could not be verified") from error
        self.stdout.write(json.dumps(report, ensure_ascii=False, allow_nan=False))
