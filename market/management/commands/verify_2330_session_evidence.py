"""Read-only verification of retained Taiwan 2330 research signals."""
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand

from market.services import research_2330_entry_runtime as entry
from market.services.fugle_minute_permission import AFTER_CLOSE_CAPTURE_START
from market.services.research_2330_entry_settlement import _day_minutes
from market.services.research_2330_entry_training import daily_rows, private_path
from market.services.research_2330_evening_cycle import read_cycle_status
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_features import ResearchFeatureStore
from market.services.research_historical_minute_shadow import WINDOW
from market.services.research_intraday_inputs import FEATURE_VERSION, validate_intraday_input
from market.services.research_price_store import _utc
from market.services.research_shadow import ResearchShadowStore
from market.services.research_total_return import TAIPEI


def _m1(root, signal, now):
    path = private_path(root, "v3-intraday-feature-observations.sqlite3")
    if not path.is_file():
        return []
    snapshot = ResearchFeatureStore(path).load_feature(
        exchange="TWSE", symbol="2330", prediction_at=signal, feature_version=FEATURE_VERSION)
    if not snapshot:
        return []
    created = datetime.fromisoformat(snapshot["created_at"])
    features = snapshot["features"]
    if (not signal <= created <= min(now, signal + WINDOW)
            or features["prediction_at"] != _utc(signal)
            or features["source_cutoff"] != snapshot["source_cutoff"]
            or features["input_sha256"] != snapshot["input_sha256"]):
        raise ValueError("Saved M1 observation is outside its evidence contract")
    validate_intraday_input(features, receipt_root=root)
    return [{key: snapshot[key] for key in ("created_at", "source_cutoff", "feature_sha256")}]


def _entry(root, signal, now):
    path = private_path(root, entry.ARCHIVE)
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        rows = connection.execute(entry.SELECT + " WHERE signal_at=? AND created_at<=? ORDER BY horizon,version LIMIT 33",
                                  (_utc(signal), _utc(now))).fetchall()
    if len(rows) > 32:
        raise ValueError("Unexpected number of retained entry versions")
    if not rows:
        return []
    runs = entry.model_runs(root, signal)
    result = []
    for raw in rows:
        record = entry.read_record(raw, runs)
        result.append({key: record[key] for key in ("horizon", "version", "created_at")} | {"sha256": raw[-1]})
    return result


def _daily(root, signal, now):
    path = private_path(root, "v3-prospective-predictions.sqlite3")
    if not path.is_file():
        return []
    store = ResearchShadowStore(path)
    with store._connect("ro") as connection:
        receipts = connection.execute("""
            SELECT record_sha256 FROM research_shadow_prediction
            WHERE exchange='TWSE' AND symbol='2330' AND signal_at=? AND created_at<=?
            ORDER BY horizon,model_id,model_version LIMIT 33
        """, (_utc(signal), _utc(now))).fetchall()
    if len(receipts) > 32:
        raise ValueError("Unexpected number of retained daily versions")
    result = []
    for (checksum,) in receipts:
        item = store.prediction_by_sha(checksum, as_of=now)
        record = item["record"]
        result.append({key: record[key] for key in ("horizon", "model_id", "model_version", "prediction_at")}
                      | {"sha256": checksum})
    return result


def _day_k_at_signal(root, signal, now):
    day = signal.astimezone(TAIPEI).date()
    bar = daily_rows(root, [day], min(signal, now)).get(day)
    if bar is None:
        return []
    return [{"source": bar.source, "available_at": _utc(bar.available_at), "completed_at": _utc(bar.bar_end_at)}]


def _completed_minutes(root, signal, now):
    day = signal.astimezone(TAIPEI).date()
    rows, bars, digest = _day_minutes(root, day, now)
    if len(bars) != 266 or not digest:
        return []
    return [{"verified_minutes": len(bars), "original_receipts_sha256": digest,
             "available_at": _utc(max(row.available_at for row in rows))}]


def verify(root, *, day, now):
    day = day or now.astimezone(TAIPEI).date()
    report = {"market_date": day.isoformat(), "as_of": now.isoformat(), "symbol": "TWSE:2330",
              "research_only": True, "phases": {}}
    if day > now.astimezone(TAIPEI).date():
        return report | {"status": "future_session"}
    try:
        calendar = ResearchCalendarStore(private_path(root, "v3-calendar-observations.sqlite3"))
        available = calendar.sessions_as_of(exchange="TWSE", since=day, until=day, prediction_at=now)
        for source in available.get("sources", []):
            validate_calendar_supplements(source, as_of=now)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        return report | {"status": "calendar_unavailable"}
    if available["status"] != "available" or day not in available["sessions"]:
        return report | {"status": "closed_session" if available["status"] == "available" else "calendar_unavailable"}
    for name, clock, window, reader in (
        ("m1_snapshot", time(10, 30), WINDOW, _m1),
        ("official_day_k_at_cutoff", time(20), timedelta(0), _day_k_at_signal),
        ("next_session_entry", time(20), timedelta(minutes=5), _entry),
        ("daily_predictions", time(20), timedelta(minutes=5), _daily),
        ("completed_minutes_after_close", AFTER_CLOSE_CAPTURE_START, timedelta(minutes=3), _completed_minutes),
    ):
        signal = datetime.combine(day, clock, TAIPEI)
        records = []
        if now < signal:
            status = "awaiting_signal"
        else:
            try:
                records = reader(root, signal, now)
                status = "verified_records_found" if records else (
                    "awaiting_deadline" if now <= signal + window else "no_verified_record")
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, ArithmeticError):
                status = "validation_failed"
        report["phases"][name] = {"status": status, "signal_at": signal.isoformat(), "records": records}
    end_of_day = datetime.combine(day, time.max, TAIPEI)
    report["evening_cycle"] = read_cycle_status(root, as_of=min(now, end_of_day))
    return report | {"status": "checked"}


class Command(BaseCommand):
    help = "Verify 2330 signals and their retained data witnesses without running a market job."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=date.fromisoformat, help="Taipei market date (defaults to today)")

    def handle(self, *args, **options):
        report = verify(Path(settings.BASE_DIR) / "work", day=options["date"], now=datetime.now(timezone.utc))
        self.stdout.write(json.dumps(report, ensure_ascii=False))
