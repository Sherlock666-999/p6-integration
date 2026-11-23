"""Daily official company announcements, matched only by market and code."""

import csv
import hashlib
import io
from datetime import datetime, timedelta, timezone as datetime_timezone
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from market.models import CompanyAnnouncement, GlobalNewsSyncLog, GlobalNewsSyncState, Instrument
from market.management.commands.sync_company_profiles import roc_date

TAIPEI = ZoneInfo("Asia/Taipei")
SOURCES = {
    "TWSE": ("twse-announcements", "上市公司每日重大訊息", "https://mopsfin.twse.com.tw/opendata/t187ap04_L.csv"),
    "TPEX": ("tpex-announcements", "上櫃公司每日重大訊息", "https://mopsfin.twse.com.tw/opendata/t187ap04_O.csv"),
}


def parse_announcements(content):
    text = content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    required = {"公司代號", "公司名稱", "主旨", "發言日期", "發言時間", "說明"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("invalid official announcement CSV")
    return rows


def event_time(row):
    day = roc_date(row["發言日期"])
    raw = row["發言時間"].strip().zfill(6)
    if not day or not raw.isdecimal() or len(raw) != 6:
        return None
    try:
        return datetime(day.year, day.month, day.day, int(raw[:2]), int(raw[2:4]), int(raw[4:]), tzinfo=TAIPEI)
    except ValueError:
        return None


def _announcement_key(exchange, symbol, published_at):
    identity = f"{exchange}|{symbol}|{published_at.astimezone(datetime_timezone.utc).isoformat()}"
    return hashlib.sha256(identity.encode()).hexdigest()


def sync_due_announcements(now=None):
    now = now or timezone.now()
    logs = []
    for exchange, (key, name, url) in SOURCES.items():
        state, _ = GlobalNewsSyncState.objects.get_or_create(source_key=key, defaults={"source_name": name, "feed_url": url})
        if state.next_attempt_at and state.next_attempt_at > now:
            continue
        log = GlobalNewsSyncLog.objects.create(source_key=key, source_name=name, started_at=timezone.now(), status="running")
        state.last_attempt_at = log.started_at
        try:
            with urlopen(Request(url, headers={"User-Agent": "TaiwanStockObserver/1.1"}), timeout=20) as response:
                data = response.read(8_000_001)
                if len(data) > 8_000_000:
                    raise ValueError("CSV too large")
                rows = parse_announcements(data)
                status = response.status
            inserted = 0
            duplicates = 0
            changed_instruments = set()
            with transaction.atomic():
                for row in rows:
                    published = event_time(row)
                    symbol = row["公司代號"].strip()
                    title = row["主旨"].strip()
                    if not published or not symbol or len(symbol) > 12 or not title:
                        continue
                    key_hash = _announcement_key(exchange, symbol, published)
                    announcement, created = CompanyAnnouncement.objects.get_or_create(event_key=key_hash, defaults={
                        "exchange": exchange, "symbol": symbol, "company_name": row["公司名稱"].strip()[:200],
                        "title": title, "description": row["說明"].strip(), "published_at": published, "source_url": url,
                    })
                    if not created:
                        updates = []
                        for field, value in (
                            ("company_name", row["公司名稱"].strip()[:200]),
                            ("title", title),
                            ("description", row["說明"].strip()),
                            ("source_url", url),
                        ):
                            if getattr(announcement, field) != value:
                                setattr(announcement, field, value)
                                updates.append(field)
                        if updates:
                            announcement.save(update_fields=updates)
                    if created or updates:
                        changed_instruments.add((exchange, symbol))
                    inserted += int(created)
                    duplicates += int(not created)
            if changed_instruments:
                from market.services.stock_evaluations import queue_news_evaluation
                for changed_exchange, changed_symbol in changed_instruments:
                    instrument = Instrument.objects.filter(
                        exchange=changed_exchange, symbol=changed_symbol, active=True,
                        asset_type=Instrument.AssetType.ORDINARY_STOCK,
                    ).first()
                    if instrument:
                        queue_news_evaluation(instrument)
            finished = timezone.now()
            state.last_success_at = finished
            state.last_http_status = status
            state.last_error_code = ""
            state.failure_count = 0
            state.last_fetched_count = len(rows)
            state.last_inserted_count = inserted
            state.next_attempt_at = finished + timedelta(days=1)
            log.status, log.http_status = "success", status
            log.fetched_count, log.inserted_count, log.duplicate_count = len(rows), inserted, duplicates
        except Exception as exc:
            finished = timezone.now()
            state.failure_count += 1
            state.last_error_code = type(exc).__name__[:64]
            state.next_attempt_at = finished + timedelta(minutes=min(60, 2 ** min(state.failure_count, 5)))
            log.status, log.error_code = "failed", state.last_error_code
        log.finished_at = finished
        state.save()
        log.save()
        logs.append(log)
    return logs
