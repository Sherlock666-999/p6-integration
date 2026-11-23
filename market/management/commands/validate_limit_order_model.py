import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_limit_selection import validate_saved_selector_report


class Command(BaseCommand):
    help = "Validate saved research selector JSON; no DB, source calls, training publication or pickle."

    def add_arguments(self, parser):
        parser.add_argument("--report", type=Path, required=True)
        parser.add_argument("--recompute", action="store_true",
                            help="Rebuild the frozen training artifact and every historical decision from saved samples.")

    def handle(self, *args, **options):
        with options["report"].open("rb") as handle:
            raw = handle.read(64_000_001)
        if len(raw) > 64_000_000:
            raise CommandError("Selector report exceeds 64 MB research limit")
        try:
            # json.loads handles UTF-8 and PowerShell's UTF-16 byte-order marks.
            report = json.loads(raw)
            result = validate_saved_selector_report(report, recompute=options["recompute"])
        except (KeyError, ValueError, TypeError, ArithmeticError) as error:
            raise CommandError("Invalid selector report: " + str(error)) from error
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
        self.stdout.write(json.dumps(result, ensure_ascii=True))
