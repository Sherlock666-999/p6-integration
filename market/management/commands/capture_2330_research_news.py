"""Capture government-licensed official declarations without the website cache."""
import json
from datetime import datetime, time, timedelta
from pathlib import Path
import sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from market.providers.research_official import OfficialResearchProvider
from market.services.research_news import ResearchNewsStore
from market.services.research_news_capture import capture
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_fundamentals import ResearchFundamentalStore
from market.services.research_p4_institutional import capture_prior_flow
from market.services.research_public_feeds import ResearchPublicFeedStore, sync_official_feed
from market.services.research_total_return import TAIPEI


def _control(action):
    try:
        return action()
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ArithmeticError):
        # A failure after HTTP may have consumed the source budget. Its own
        # journal remains authoritative and other sources are independent.
        return dict(status="blocked_local_evidence", requests=None)


def _index_store(path):
    if path.is_symlink():
        raise ValueError("Market control requires the canonical local archive")
    store = ResearchPublicFeedStore(path)
    store.initialize()
    return store


def _market(path):
    store = _index_store(path)
    key = "twse_total_return"
    result = sync_official_feed(store, source_key=key, provider=OfficialResearchProvider())
    if result["status"] == "not_due":
        state = next((item for item in store.status() if item["source_key"] == key), None)
        if not state or not state["last_success_at"] or state["error_code"]:
            return dict(result, status="cooldown")
    return result


def _institutional(path, calendar, now):
    if path.is_symlink():
        raise ValueError("Institutional control requires the canonical local archive")
    recent = calendar.sessions_as_of(exchange="TWSE", since=now.date()-timedelta(days=14),
                                     until=now.date(), prediction_at=now)
    if recent["status"] != "available" or len(recent["sessions"]) < 2:
        return dict(status="blocked_prior_official_session", requests=0)
    for source in recent.get("sources", []):
        validate_calendar_supplements(source, as_of=now)
    return capture_prior_flow(ResearchFundamentalStore(path), session=recent["sessions"][-2])


def _monthly_revenue(path, now):
    index = _index_store(path)
    with index._connect("ro") as connection:
        last_attempt = connection.execute("""SELECT started_at,status FROM research_job_run
            WHERE job_key='official-feed:twse_2330_monthly_revenue'
            ORDER BY rowid DESC LIMIT 1""").fetchone()
    if last_attempt and datetime.fromisoformat(last_attempt[0]).astimezone(TAIPEI).date().isocalendar()[:2] == now.date().isocalendar()[:2]:
        return dict(status="not_due" if last_attempt[1] == "committed" else "blocked_source", requests=0)
    return sync_official_feed(index, source_key="twse_2330_monthly_revenue", provider=OfficialResearchProvider())


class Command(BaseCommand):
    help = "Plan or capture one official TWSE bulletin for 2330 into the local research archive."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--scheduled", action="store_true",
                            help="Only run within the existing 19:55–20:00 TWSE trading-day window.")
        parser.add_argument("--with-prior-finmind", action="store_true",
                            help="One anonymous prior-session FinMind report for private P4 use.")
        windows = parser.add_mutually_exclusive_group()
        windows.add_argument("--post-cutoff", action="store_true",
                            help="Collect after the prediction cutoff for later signals only.")
        windows.add_argument("--evening-cycle", action="store_true",
                             help="Use the integrated evening window with the actual availability clock.")

    def handle(self, *args, **options):
        archive = Path(settings.BASE_DIR) / "work/v3-news-observations.sqlite3"
        if (options["post_cutoff"] or options["evening_cycle"]) and not (options["scheduled"] and options["execute"]):
            raise CommandError("Extended capture windows require scheduled execute mode")
        start = time(20) if options["post_cutoff"] else time(19, 55)
        stop = time(23) if options["post_cutoff"] or options["evening_cycle"] else time(20)
        if options["with_prior_finmind"] and not (options["scheduled"] and options["execute"]):
            raise CommandError("FinMind opt-in applies only to the authorized evening job")
        if options["execute"] and (
            not getattr(settings, "INTRADAY_READ_ONLY_CACHE", False) or archive.is_symlink()
        ):
            raise CommandError("Reviewed local research archive and read-only settings required")
        try:
            if options["scheduled"]:
                now = datetime.now(TAIPEI)
                calendar = ResearchCalendarStore(archive.parent / "v3-calendar-observations.sqlite3")
                status = None
                if not start <= now.time() < stop:
                    status = "skipped_outside_evening_window"
                elif not calendar.path.is_file():
                    status = "blocked_calendar_unavailable"
                else:
                    days = calendar.sessions_as_of(exchange="TWSE", since=now.date(),
                                                   until=now.date(), prediction_at=now)
                    if days["status"] != "available":
                        status = "blocked_calendar_unavailable"
                    else:
                        for source in days.get("sources", []):
                            validate_calendar_supplements(source, as_of=now)
                        if now.date() not in days["sessions"]:
                            status = "skipped_non_trading_day"
                if status:
                    self.stdout.write(json.dumps(dict(status=status, requests=0, inserted=0, mysql_writes=0)))
                    return
            if options["scheduled"] and options["execute"]:
                report = _control(lambda: capture(ResearchNewsStore(archive), execute=True))
                index_archive = archive.parent / "v3-public-official-feeds.sqlite3"
                if datetime.now(TAIPEI).time() < stop:
                    report["market_control"] = _control(lambda: _market(index_archive))
                if options["with_prior_finmind"] and datetime.now(TAIPEI).time() < stop:
                    flow_archive = archive.parent / "v3-fundamental-observations.sqlite3"
                    report["institutional_control"] = _control(lambda: _institutional(flow_archive, calendar, now))
                after_controls = datetime.now(TAIPEI)
                if after_controls.time() < stop:
                    report["monthly_revenue_control"] = _control(lambda: _monthly_revenue(index_archive, after_controls))
            else:
                report = capture(ResearchNewsStore(archive), execute=options["execute"])
        except (OSError, ValueError, sqlite3.Error) as error:
            raise CommandError("Official 2330 news research archive unavailable") from error
        self.stdout.write(json.dumps(report, ensure_ascii=False))
