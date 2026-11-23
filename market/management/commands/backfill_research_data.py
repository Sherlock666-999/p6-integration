"""Resume bounded historical gap filling through the existing sync command."""

import json
import re
import sqlite3
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.conf import settings

from market.providers.trading_calendar import TradingCalendarError
from market.services.research_gaps import daily_gap_plan
from market.services.research_price_store import ResearchPriceStore
from market.services.research_sources import research_sessions, retained_research_sessions
from market.services.research_calendar import ResearchCalendarStore


class Command(BaseCommand):
    help = "Plan or resume missing daily history with a global request budget."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--exchange", required=True, choices=["TWSE", "TPEX"])
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--since", type=date.fromisoformat, required=True)
        parser.add_argument("--until", type=date.fromisoformat, required=True)
        parser.add_argument("--max-requests", type=int, default=3)
        parser.add_argument("--refresh-sessions", type=int, default=0)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")
        parser.add_argument("--source-authorized", action="store_true")
        parser.add_argument("--allow-control-writes", action="store_true")
        parser.add_argument('--readonly-control', action='store_true')
        parser.add_argument('--calendar-archive',type=Path)

    def handle(self, *args, **options):
        since, until = options["since"], options["until"]
        symbols = list(dict.fromkeys(options["symbols"]))
        budget = options["max_requests"]
        if since > until or (until - since).days > 3660:
            raise CommandError("Backfill range must be ordered and at most 3660 days")
        if not 1 <= budget <= 10:
            raise CommandError("Request budget must be 1..10")
        if not 0 <= options["refresh_sessions"] <= 20:
            raise CommandError("Refresh sessions must be 0..20")
        if any(not re.fullmatch(r"[A-Za-z0-9._-]{1,12}", symbol) for symbol in symbols):
            raise CommandError("Invalid stock symbol")
        readonly = options['readonly_control']
        if readonly and (options['allow_control_writes'] or not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False)
                         or not getattr(settings,'FUGLE_READONLY_CONTROL_PATH',None) or not options['calendar_archive']):
            raise CommandError('Read-only backfill requires explicit shared control, retained calendars and no formal writes')
        if options['execute'] and getattr(settings,'INTRADAY_READ_ONLY_CACHE',False) and not readonly:
            raise CommandError('Read-only execution requires --readonly-control')
        if options["execute"] and not (
                options["source_authorized"] and (options["allow_control_writes"] or readonly)):
            raise CommandError("Execution requires source authorization and provider-control write approval")
        archive = options["archive"]
        store = ResearchPriceStore(archive) if archive.exists() else None
        sessions = set()
        cursor = since
        try:
            while cursor <= until:
                end = min(cursor + timedelta(days=179), until)
                plan = (retained_research_sessions(ResearchCalendarStore(options['calendar_archive']),
                    options['exchange'],cursor,end,as_of=timezone.now()) if options['calendar_archive'] else
                    research_sessions(options["exchange"], cursor, end))
                sessions.update(plan['sessions'])
                cursor = end + timedelta(days=1)
            gaps = daily_gap_plan(
                store, exchange=options["exchange"], symbols=symbols,
                source="FugleHistoricalProvider", sessions=sessions, as_of=timezone.now(),
                refresh_sessions=options["refresh_sessions"],
            )
        except (sqlite3.Error, TradingCalendarError, ValueError) as error:
            raise CommandError("Archive or official calendar unavailable") from error
        planned = sum(len(row["backfill_windows"]) for row in gaps)
        if not options["execute"]:
            self.stdout.write(json.dumps({
                "status": "dry_run", "gaps": gaps, "minimum_price_requests": planned,
                "max_requests": budget,
            }))
            return
        results = []
        incomplete = False
        for row in gaps:
            for window in row["backfill_windows"]:
                if budget <= 0:
                    incomplete = True
                    results.append({"symbol": row["symbol"], **window, "status": "budget_exhausted"})
                    continue
                output = StringIO()
                try:
                    call_command(
                        "sync_research_incremental", archive=archive,
                        exchange=options["exchange"], symbols=[row["symbol"]],
                        since=date.fromisoformat(window["since"]),
                        until=date.fromisoformat(window["until"]), max_requests=budget,
                        execute=True, source_authorized=True, allow_control_writes=not readonly,
                        readonly_control=readonly,calendar_archive=options['calendar_archive'],
                        stdout=output,
                    )
                except CommandError:
                    # A failed batch may already have consumed requests. Stop
                    # conservatively instead of guessing the remaining quota.
                    incomplete = True
                    self.stdout.write(json.dumps({
                        "status": "incomplete", "completed_windows": results,
                        "failed_symbol": row["symbol"], "window": window,
                    }))
                    raise
                batch = json.loads(output.getvalue())
                for item in batch.get("results", []):
                    budget -= item["requests"]
                    results.append(item)
        self.stdout.write(json.dumps({
            "status": "incomplete" if incomplete else "complete",
            "results": results, "remaining_request_budget": budget,
        }))
        if incomplete:
            raise CommandError("Backfill budget exhausted; rerun to resume remaining gaps")
