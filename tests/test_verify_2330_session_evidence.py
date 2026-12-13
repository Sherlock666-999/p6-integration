from datetime import date, datetime
import hashlib
import json
from types import SimpleNamespace

from market.management.commands import verify_2330_session_evidence as check
from market.services.research_price_store import _utc
from market.services.research_shadow import ResearchShadowStore
from market.services.research_total_return import TAIPEI


DAY = date(2026, 11, 30)
NOW = datetime(2026, 11, 30, 20, 12, tzinfo=TAIPEI)


def test_session_witness_reads_exact_scope_and_rejects_corrupt_prediction(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [DAY]}))
    path = tmp_path / "v3-prospective-predictions.sqlite3"
    store = ResearchShadowStore(path)
    store.initialize()
    signal = _utc(datetime(2026, 11, 30, 20, tzinfo=TAIPEI))
    created = _utc(datetime(2026, 11, 30, 20, 1, tzinfo=TAIPEI))
    with store._connect("rw") as connection:
        for symbol in ("2330", "2881"):
            record = dict(exchange="TWSE", symbol=symbol, model_id="fixture", model_version="v1", horizon=3,
                          signal_at=signal, prediction_at=created, mode="prospective_shadow",
                          validation_status="research_only", servable=False)
            raw = json.dumps(record)
            connection.execute("""INSERT INTO research_shadow_prediction
                (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                ("TWSE", symbol, "fixture", "v1", 3, signal, raw, hashlib.sha256(raw.encode()).hexdigest(), created))
    before = path.read_bytes()
    report = check.verify(tmp_path, day=DAY, now=NOW)
    phases = report["phases"]
    assert phases["daily_predictions"]["status"] == "verified_records_found"
    assert len(phases["daily_predictions"]["records"]) == 1
    assert phases["m1_snapshot"]["status"] == phases["next_session_entry"]["status"] == "no_verified_record"
    assert path.read_bytes() == before
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_shadow_prediction SET record_json='{}' WHERE symbol='2330'")
    report = check.verify(tmp_path, day=DAY, now=NOW)
    assert report["phases"]["daily_predictions"]["status"] == "validation_failed"
    assert report["phases"]["daily_predictions"]["records"] == []


def test_future_session_does_not_open_any_archive(tmp_path, monkeypatch):
    def unavailable(_):
        raise AssertionError("No archive access for an unobserved session")

    monkeypatch.setattr(check, "ResearchCalendarStore", unavailable)
    assert check.verify(tmp_path, day=date(2026, 12, 1), now=NOW)["status"] == "future_session"


def test_snapshot_created_after_m1_window_is_not_launch_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [DAY]}))
    (tmp_path / "v3-intraday-feature-observations.sqlite3").touch()
    monkeypatch.setattr(check, "ResearchFeatureStore", lambda _: SimpleNamespace(
        load_feature=lambda **_: {"created_at": "2026-11-30T10:45:00+08:00", "features": {}}))
    phase = check.verify(tmp_path, day=DAY, now=NOW)["phases"]["m1_snapshot"]
    assert phase["status"] == "validation_failed"
    assert phase["records"] == []


def test_evening_witness_separates_cutoff_day_bar_and_original_completed_minutes(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [DAY]}))
    late = datetime(2026, 11, 30, 20, 1, tzinfo=TAIPEI)
    bar = SimpleNamespace(available_at=late)
    checked_cutoffs = []

    def day_rows(root, days, cutoff):
        assert root == tmp_path and days == [DAY]
        checked_cutoffs.append(cutoff)
        return {DAY: bar} if cutoff >= late else {}

    monkeypatch.setattr(check, "daily_rows", day_rows)
    minute_rows = [SimpleNamespace(available_at=late)] * 266
    monkeypatch.setattr(check, "_day_minutes", lambda *_: (minute_rows, [object()] * 266, "a" * 64))
    report = check.verify(tmp_path, day=DAY, now=NOW)
    assert checked_cutoffs == [datetime(2026, 11, 30, 20, tzinfo=TAIPEI)]
    assert report["phases"]["official_day_k_at_cutoff"]["records"] == []
    assert report["phases"]["completed_minutes_after_close"]["records"] == [
        {"verified_minutes": 266, "original_receipts_sha256": "a" * 64, "available_at": _utc(late)},
    ]
    assert report["evening_cycle"] is None
