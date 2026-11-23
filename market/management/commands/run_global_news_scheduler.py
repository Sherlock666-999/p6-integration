import json
import signal
import threading
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import DatabaseError

from market.services.global_news import seconds_until_next_sync, sync_due_sources
from market.services.company_announcements import sync_due_announcements
from market.services.yahoo_stock_news import sync_due_stock_news
from market.services.company_profiles import sync_due_company_profiles
from market.services.company_fundamentals import sync_fundamentals
from market.services.minute_candles import sync_active_minute_candles
from market.services.entry_market_data import sync_market_index_candles, sync_due_institutional_flows
from market.services.stock_evaluations import (
    process_stock_evaluations,
    queue_saved_evaluations_for_global_events,
)


class Command(BaseCommand):
    help = "常駐同步官方全球新聞；休眠後會在恢復時檢查並補抓到期來源。"

    @staticmethod
    def _write_flushed(stream, message):
        stream.write(message)
        target = getattr(stream, "_out", stream)
        if hasattr(target, "flush"):
            target.flush()

    def add_arguments(self, parser):
        parser.add_argument("--poll-seconds", type=int, default=30)

    def handle(self, *args, **options):
        poll_seconds = max(5, min(options["poll_seconds"], 60))
        stopping = threading.Event()
        previous = {}

        def stop(_signum, _frame):
            stopping.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, stop)
        self._write_flushed(self.stdout, "GLOBAL_NEWS_SCHEDULER=started interval_seconds=900 poll_seconds=" + str(poll_seconds))
        try:
            while not stopping.is_set():
                try:
                    minute_records = sync_active_minute_candles()
                    for record in minute_records:
                        if record.get("updated"):
                            self._write_flushed(self.stdout, "MINUTE_CANDLE_SYNC=" + json.dumps(
                                record, ensure_ascii=False
                            ))
                    for record in sync_market_index_candles():
                        if record.get("updated") or record.get("error_code"):
                            self._write_flushed(self.stdout, "MARKET_INDEX_SYNC=" + json.dumps(record, ensure_ascii=False))
                    for record in sync_due_institutional_flows():
                        if record.get("updated") or record.get("error_code"):
                            self._write_flushed(self.stdout, "INSTITUTIONAL_FLOW_SYNC=" + json.dumps(record, ensure_ascii=False))
                    global_records = sync_due_sources()
                    records = global_records + sync_due_announcements() + sync_due_stock_news()
                    changed_events = {
                        event_id
                        for record in global_records
                        for event_id in getattr(record, "changed_event_ids", ())
                    }
                    affected_evaluations = queue_saved_evaluations_for_global_events(changed_events)
                    if changed_events:
                        self._write_flushed(self.stdout, "STOCK_EVALUATION_INVALIDATION=" + json.dumps({
                            "changed_global_events": len(changed_events),
                            "queued_instruments": affected_evaluations,
                        }, ensure_ascii=False))
                    profile_sync = sync_due_company_profiles()
                    if profile_sync:
                        records.append(profile_sync)
                    fundamental_records = sync_fundamentals()
                    for record in fundamental_records:
                        if record.get("updated") or record.get("error_code"):
                            self._write_flushed(self.stdout, "FUNDAMENTAL_SYNC=" + json.dumps(record, ensure_ascii=False))
                    evaluation_runs = process_stock_evaluations()
                    for record in records:
                        self._write_flushed(self.stdout, json.dumps({
                            "source": record.source_key,
                            "started_at_taipei": record.started_at.astimezone(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds"),
                            "finished_at_taipei": record.finished_at.astimezone(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds") if record.finished_at else None,
                            "status": record.status,
                            "http_status": record.http_status,
                            "fetched": record.fetched_count,
                            "inserted": record.inserted_count,
                            "duplicates": record.duplicate_count,
                            "error_code": record.error_code or None,
                        }, ensure_ascii=False))
                    for run in evaluation_runs:
                        self._write_flushed(self.stdout, "STOCK_EVALUATION=" + json.dumps(
                            run, ensure_ascii=False
                        ))
                except DatabaseError:
                    self._write_flushed(self.stderr, "GLOBAL_NEWS_DATABASE_UNAVAILABLE retry_seconds=30")
                    stopping.wait(30)
                    continue

                try:
                    until_due = seconds_until_next_sync()
                except DatabaseError:
                    until_due = poll_seconds
                delay = poll_seconds if until_due == 0 else min(poll_seconds, max(1, until_due))
                stopping.wait(delay)
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
        self._write_flushed(self.stdout, "GLOBAL_NEWS_SCHEDULER=stopped")
