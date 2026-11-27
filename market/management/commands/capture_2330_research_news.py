"""Capture government-licensed official declarations without the website cache."""
import json
from datetime import datetime, time
from pathlib import Path
import sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from market.services.research_news import ResearchNewsStore
from market.services.research_news_capture import capture
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_total_return import TAIPEI


class Command(BaseCommand):
    help = "Plan or capture one official TWSE bulletin for 2330 into the local research archive."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--scheduled", action="store_true",
                            help="Only run within the existing 19:55–20:00 TWSE trading-day window.")

    def handle(self, *args, **options):
        archive = Path(settings.BASE_DIR) / "work/v3-news-observations.sqlite3"
        if options["execute"] and (
            not getattr(settings, "INTRADAY_READ_ONLY_CACHE", False) or archive.is_symlink()
        ):
            raise CommandError("Reviewed local research archive and read-only settings required")
        try:
            if options["scheduled"]:
                now = datetime.now(TAIPEI)
                calendar = ResearchCalendarStore(archive.parent / "v3-calendar-observations.sqlite3")
                status = None
                if not time(19, 55) <= now.time() < time(20):
                    status = "skipped_outside_evening_window"
                elif not calendar.path.is_file():
                    status = "blocked_calendar_unavailable"
                else:
                    days = calendar.sessions_as_of(exchange="TWSE", since=now.date(),
                                                   until=now.date(), prediction_at=now)
                    if days["status"] != "available":
                        status = "blocked_calendar_unavailable"
                    elif now.date() not in days["sessions"]:
                        status = "skipped_non_trading_day"
                if status:
                    self.stdout.write(json.dumps(dict(status=status, requests=0, inserted=0, mysql_writes=0)))
                    return
            report = capture(ResearchNewsStore(archive), execute=options["execute"])
        except (OSError, ValueError, sqlite3.Error) as error:
            raise CommandError("Official 2330 news research archive unavailable") from error
        self.stdout.write(json.dumps(report, ensure_ascii=False))
