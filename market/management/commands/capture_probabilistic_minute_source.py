"""One narrowly timed research capture from the existing reviewed 2330 M1 endpoint."""
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import sqlite3

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.test.utils import override_settings

from market.services.fugle_minute_permission import SOURCE, reviewed_minute_permission
from market.services.fugle_readonly_control import configured_control
from market.services.probabilistic_minute_capture import TAIPEI, capture_slot_at
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_price_store import ResearchPriceStore


class Command(BaseCommand):
    help = "Default offline preflight; at a scheduled capture window, --execute permits one reviewed M1 request."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--permission-file", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        now = datetime.now(timezone.utc)
        slot = capture_slot_at(now)
        result = dict(
            status="outside_capture_window_no_backfill",
            forecast_slot=slot["forecast_slot"] if slot else None,
            requests=0,
            fit_calls=0,
            mysql_writes=0,
            quota_writes=0,
            research_only=True,
            servable=False,
        )
        if slot is None:
            self.stdout.write(json.dumps(result, ensure_ascii=False))
            return

        local_day = now.astimezone(TAIPEI).date()
        if local_day.weekday() >= 5:
            result["status"] = "market_closed"
            self.stdout.write(json.dumps(result, ensure_ascii=False))
            return

        try:
            root_input = options["root"]
            permission_input = options["permission_file"]
            if root_input.is_symlink() or permission_input.is_symlink():
                result["status"] = "blocked_research_scope"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return
            root = root_input.resolve()
            permission_file = permission_input.resolve()
            if (not root.is_dir() or permission_file.parent != root
                    or permission_file.name != "v3-m1-minute-permission.reviewed.json"
                    or not settings.INTRADAY_READ_ONLY_CACHE):
                result["status"] = "blocked_research_scope"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return

            calendar_path = root / "v3-calendar-observations.sqlite3"
            if not calendar_path.is_file():
                result["status"] = "blocked_calendar"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return
            calendar = ResearchCalendarStore(calendar_path).sessions_as_of(
                exchange="TWSE", since=local_day, until=local_day, prediction_at=now
            )
            if calendar["status"] != "available":
                result["status"] = "blocked_calendar"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return
            for source in calendar["sources"]:
                validate_calendar_supplements(source, as_of=now)
            if local_day not in calendar["sessions"]:
                result["status"] = "market_closed"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return

            reviewed_minute_permission(
                settings.FUGLE_API_KEY, permission_file, now=now, scope="m1"
            )
            control = configured_control(settings.FUGLE_API_KEY)
            if control is None or not control.path.is_file():
                result["status"] = "blocked_shared_account_ledger"
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return

            # Skip an extra request when this exact source already has a complete,
            # sufficiently recent bar for the upcoming prediction cutoff.
            cache_path = root / "v3-cached-minute-observations.sqlite3"
            if cache_path.is_file():
                rows = ResearchPriceStore(cache_path).as_of(
                    exchange="TWSE",
                    symbol="2330",
                    timeframe="1m",
                    source=SOURCE,
                    start_at=slot["capture_at"].replace(hour=0, minute=0, second=0, microsecond=0),
                    end_at=slot["capture_at"].replace(hour=23, minute=59, second=59, microsecond=0),
                    prediction_at=now,
                )
                usable = [row for row in rows if row.volume_shares and row.volume_shares > 0]
                latest = max(usable, key=lambda row: row.bar_end_at, default=None)
                if latest and slot["forecast_at"] - latest.bar_end_at <= timedelta(minutes=2):
                    result.update(status="existing_source_fresh", source_bar_at=latest.bar_end_at.isoformat())
                    self.stdout.write(json.dumps(result, ensure_ascii=False))
                    return

            result["status"] = "permission_preflight_ready"
            if not options["execute"]:
                self.stdout.write(json.dumps(result, ensure_ascii=False))
                return

            captured = StringIO()
            with override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=permission_file):
                call_command(
                    "sync_m1_minute_source",
                    root=root,
                    permission_file=permission_file,
                    execute=True,
                    stdout=captured,
                )
            source_result = json.loads(captured.getvalue())
            requests = source_result.get("requests", 0)
            if type(requests) is not int or requests not in (0, 1):
                raise ValueError("M1 capture exceeded its one-request contract")
            result.update(
                status=("source_receipt_saved" if source_result.get("status") == "source_receipt_saved"
                        else "source_capture_" + str(source_result.get("status", "unknown"))),
                requests=requests,
            )
            source = source_result.get("source")
            if isinstance(source, dict):
                result["saved_rows"] = source.get("inserted", source.get("complete_bars"))
        except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, json.JSONDecodeError):
            result["status"] = "capture_failed_safely"
        self.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))
