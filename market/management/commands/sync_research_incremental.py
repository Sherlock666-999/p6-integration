"""Explicit, bounded daily history synchronization into a research archive."""

import json
import re
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.utils import timezone

from market.models import Instrument
from market.providers.intraday import IntradayProviderError
from market.providers.trading_calendar import TradingCalendarError
from market.services.historical import build_historical_provider
from market.services.research_daily_sync import sync_daily_batch
from market.services.research_price_store import ResearchPriceStore
from market.services.research_sources import research_sessions, shared_daily_fetch, retained_research_sessions
from market.services.research_calendar import ResearchCalendarStore
import sqlite3


class Command(BaseCommand):
    help = "Plan or explicitly execute bounded daily research synchronization."

    def add_arguments(self, parser):
        parser.add_argument("--archive", required=True, type=Path)
        parser.add_argument("--exchange", required=True, choices=["TWSE", "TPEX"])
        parser.add_argument("--symbols", required=True, nargs="+")
        parser.add_argument("--since", required=True, type=date.fromisoformat)
        parser.add_argument("--until", required=True, type=date.fromisoformat)
        parser.add_argument("--max-requests", type=int, default=3)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--execute", action="store_true")
        parser.add_argument("--source-authorized", action="store_true")
        parser.add_argument("--allow-control-writes", action="store_true")
        parser.add_argument("--readonly-control", action="store_true",
                            help="Use the handed-off private shared control, never formal ProviderControl writes")
        parser.add_argument('--calendar-archive', type=Path)

    def handle(self, *args, **options):
        symbols = list(dict.fromkeys(options["symbols"]))
        if any(not re.fullmatch(r"[A-Za-z0-9._-]{1,12}", symbol) for symbol in symbols):
            raise CommandError("Invalid stock symbol")
        budget = options["max_requests"]
        if not 1 <= budget <= 10 or len(symbols) > budget:
            raise CommandError("Request budget must be 1..10 and cover every requested symbol")
        execute = options["execute"]
        readonly_control = options['readonly_control']
        if execute and getattr(settings, 'INTRADAY_READ_ONLY_CACHE', False) and not readonly_control:
            raise CommandError('Read-only execution requires --readonly-control; formal writes remain forbidden')
        if readonly_control and (options['allow_control_writes'] or not getattr(settings, 'INTRADAY_READ_ONLY_CACHE', False)
                or not getattr(settings, 'FUGLE_READONLY_CONTROL_PATH', None)):
            raise CommandError('Read-only shared control requires explicit read-only settings and no formal write approval')
        if execute and not (options["source_authorized"] and (options["allow_control_writes"] or readonly_control)):
            raise CommandError("Execution requires source authorization and provider-control write approval")
        try:
            plan = (retained_research_sessions(ResearchCalendarStore(options['calendar_archive']),
                options['exchange'],options['since'],options['until'],as_of=timezone.now())
                if options['calendar_archive'] else
                research_sessions(options["exchange"], options["since"], options["until"]))
        except (ValueError, TradingCalendarError, sqlite3.Error) as error:
            raise CommandError(str(error)) from error
        if not execute:
            self.stdout.write(json.dumps({
                "status": "dry_run", "exchange": options["exchange"], "symbols": symbols,
                "sessions": [day.isoformat() for day in plan["sessions"]],
                "calendar_sources": plan["calendar_sources"], "max_requests": budget,
                "minimum_price_requests": len(symbols) if plan["sessions"] else 0,
            }, ensure_ascii=True))
            return
        if not plan["sessions"]:
            self.stdout.write(json.dumps({"status": "no_sessions", "requests": 0}))
            return
        known = set(Instrument.objects.filter(
            exchange=options["exchange"], symbol__in=symbols, active=True,
            asset_type=Instrument.AssetType.ORDINARY_STOCK,
        ).values_list("symbol", flat=True))
        if known != set(symbols):
            raise CommandError("Requested symbols must be active ordinary stocks in the selected market")
        try:
            provider = build_historical_provider()
            fetch = shared_daily_fetch(provider=provider)
        except IntradayProviderError as error:
            raise CommandError(error.code) from error
        archive = ResearchPriceStore(options["archive"])
        archive.initialize()
        results = []
        for symbol in symbols:
            if budget <= 0:
                results.append({"symbol": symbol, "status": "request_budget_exhausted"})
                continue
            result = sync_daily_batch(
                archive, exchange=options["exchange"], symbol=symbol, source=provider.name,
                sessions=plan["sessions"], fetch=fetch, max_requests=budget, dry_run=False,
                calendar_sources=plan["calendar_sources"],
            )
            budget -= result["requests"]
            results.append({"symbol": symbol, **result})
        self.stdout.write(json.dumps({"results": results}, ensure_ascii=True))
        if any(row["status"] != "committed" for row in results):
            raise CommandError("Synchronization incomplete; inspect the structured results and resume")
