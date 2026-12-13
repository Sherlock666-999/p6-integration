"""Save an actual-time 2330 research preview without starting a scheduled job."""
from datetime import datetime, timezone
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_2330_next_preview import build_preview, read_preview


class Command(BaseCommand):
    help = "Use retained daily data and frozen models to preview the next trading session."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        root = options["root"]
        now = datetime.now(timezone.utc)
        result = read_preview(root, as_of=now)
        if result is None:
            result = build_preview(root, now=now)
            if options["execute"] and result["status"] == "saved_research_preview":
                if datetime.now(timezone.utc) >= datetime.fromisoformat(result["expires_at"]):
                    raise CommandError("Preview expired during computation")
                path = root / f"v3-next-session-preview-{result['target_date']}.json"
                with path.open("x", encoding="utf-8") as stream:
                    json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
