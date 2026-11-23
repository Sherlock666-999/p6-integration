"""Inspect the independent V3 price archive without touching Django's database."""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services.research_price_store import ResearchPriceStore
from market.services.research_gaps import daily_gap_plan
from market.services.research_sources import research_sessions
from market.providers.trading_calendar import TradingCalendarError
from django.utils import timezone


class Command(BaseCommand):
    help = "Report stored price bar coverage and known availability from a V3 SQLite archive."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--since", type=date.fromisoformat)
        parser.add_argument("--until", type=date.fromisoformat)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"])
        parser.add_argument("--symbols", nargs="+")
        parser.add_argument("--source", default="FugleHistoricalProvider")

    def handle(self, *args, archive, **options):
        requested = [options[key] for key in ("since", "until", "exchange", "symbols")]
        if any(requested) and not all(requested):
            raise CommandError("Gap auditing requires since, until, exchange and symbols")
        try:
            store = ResearchPriceStore(archive)
            series = store.coverage()
        except sqlite3.Error as exc:
            raise CommandError("The research price archive is missing or unreadable.") from exc
        result = {
            "scope": "research_price_archive",
            "status": "data_present" if series else "empty",
            "series": series,
        }
        if all(requested):
            since, until = options["since"], options["until"]
            if since > until or (until - since).days > 3660:
                raise CommandError("Gap audit requires an ordered range of at most 3660 days")
            sessions, evidence = set(), []
            cursor = since
            try:
                while cursor <= until:
                    end = min(cursor + timedelta(days=179), until)
                    plan = research_sessions(options["exchange"], cursor, end)
                    sessions.update(plan["sessions"])
                    evidence.extend(plan["calendar_sources"])
                    cursor = end + timedelta(days=1)
            except TradingCalendarError as error:
                raise CommandError(error.code) from error
            cutoff = timezone.now()
            result["gaps"] = daily_gap_plan(
                store, exchange=options["exchange"], symbols=options["symbols"],
                source=options["source"], sessions=sessions, as_of=cutoff,
            )
            result["calendar_sources"] = evidence
            result["as_of"] = cutoff.isoformat()
        self.stdout.write(json.dumps(result, ensure_ascii=True))
