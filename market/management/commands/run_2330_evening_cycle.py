import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.services.research_2330_evening_cycle import PHASES, run_cycle
from market.services.windows_process_containment import contain_worker_process


class Command(BaseCommand):
    help = "Run the reviewed local TWSE 2330 evening pipeline on the actual clock."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        if not options["execute"]:
            self.stdout.write(json.dumps({"status": "plan", "phases": PHASES, "requests": 0}))
            return
        if not getattr(settings, "INTRADAY_READ_ONLY_CACHE", False):
            raise CommandError("Read-only acceptance settings required")
        try:
            contain_worker_process()
        except OSError as error:
            raise CommandError("Windows could not contain the evening worker. No phase was launched.") from error
        result = run_cycle(Path(settings.BASE_DIR))
        self.stdout.write(json.dumps(result, ensure_ascii=False))
        if result["status"] in {"failed", "blocked_calendar"}:
            raise CommandError("Evening work failed or the trading calendar is unavailable. See the private run report.")
