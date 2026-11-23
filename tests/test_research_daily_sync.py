from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
import hashlib
import json
from io import StringIO
from django.core.management import call_command

from market.providers.historical import DailyCandle
from market.providers.intraday import IntradayProviderError
from market.services.research_daily_sync import sync_daily_batch
from market.services.research_price_store import ResearchPriceStore


DAY = date(2026, 11, 18)
NOW = datetime(2026, 11, 19, 8, tzinfo=timezone.utc)


def candle(day=DAY, close="101"):
    return DailyCandle(day, Decimal("100"), Decimal("102"), Decimal("99"),
                       Decimal(close), 1000)


@pytest.fixture
def store(tmp_path):
    archive = ResearchPriceStore(tmp_path / "archive.sqlite3")
    archive.initialize()
    return archive


def run(store, fetch, **options):
    return sync_daily_batch(
        store, exchange="TWSE", symbol="0050", source="fixture", sessions=[DAY],
        fetch=fetch, clock=lambda: NOW, **options,
    )


def test_dry_run_does_not_touch_archive_or_source(tmp_path):
    archive = ResearchPriceStore(tmp_path / "missing.sqlite3")
    def forbidden(*args):
        pytest.fail("dry run fetched data")
    result = run(archive, forbidden)
    assert result["status"] == "dry_run"
    assert result["requests"] == 0
    assert not archive.path.exists()


def test_live_job_lease_blocks_second_fetch_and_is_released_after_error(store):
    plan = run(store, lambda *args: None)
    token = store.claim_job(plan["job_key"], now=NOW)
    def forbidden(*args):
        pytest.fail("busy job fetched source")
    assert run(store, forbidden, dry_run=False)["status"] == "busy"
    store.release_job(plan["job_key"], token)
    def broken(*args):
        raise RuntimeError("interrupted")
    with pytest.raises(RuntimeError):
        run(store, broken, dry_run=False)
    assert store.claim_job(plan["job_key"], now=NOW)


def test_real_provider_shape_retries_and_saves_versions_at_observation_time(store):
    calls, sleeps = [], []
    def fetch(*args):
        calls.append(args)
        if len(calls) == 1:
            raise IntradayProviderError("UPSTREAM_RATE_LIMITED", 3,
                                         retry_after_at=NOW + timedelta(seconds=5))
        return [candle()]
    result = run(store, fetch, dry_run=False, sleep=sleeps.append, jitter=lambda: 0)
    assert result["status"] == "committed"
    assert result["requests"] == 2
    assert result["inserted"] == 1
    assert sleeps == [5]
    second = run(store, lambda *args: [candle()], dry_run=False)
    assert second["inserted"] == 0
    assert second["checkpoint"] == "2"
    revised = run(store, lambda *args: [candle(close="100.5")], dry_run=False)
    assert revised["inserted"] == 1
    assert store.coverage()[0]["revisions"] == 2
    assert store.as_of(exchange="TWSE", symbol="0050", timeframe="D", source="fixture",
                       start_at=NOW-timedelta(days=4), prediction_at=NOW-timedelta(seconds=1)) == []


def test_decimal_scale_does_not_create_a_new_source_revision(store):
    first = run(store, lambda *args: [candle(close="101.00")], dry_run=False)
    second = run(store, lambda *args: [candle(close="101.0")], dry_run=False)
    assert first["inserted"] == 1
    assert second["inserted"] == 0
    assert store.coverage()[0]["revisions"] == 1
    assert first["input_sha256"] == second["input_sha256"]
    assert len(store.runs()) == 2
    output = StringIO()
    call_command("research_job_status", archive=store.path, runs=True, stdout=output)
    assert len(json.loads(output.getvalue())["runs"]) == 2
    for row in store.runs():
        assert row["status"] == "committed"
        result = row["result"]
        canonical = json.dumps(
            {"job_key": row["job_key"], "versions": result["input_versions"]},
            sort_keys=True, separators=(",", ":"),
        )
        assert hashlib.sha256(canonical.encode()).hexdigest() == result["input_sha256"]


def test_calendar_provenance_is_saved_without_changing_batch_identity(store):
    provenance = [{"exchange": "TWSE", "year": 2026, "schedule_sha256": "fixture"}]
    result = run(store, lambda *args: [candle()], dry_run=False, calendar_sources=provenance)
    assert store.runs()[0]["plan"]["calendar_sources"] == provenance
    plan = run(store, lambda *args: [])
    assert plan["job_key"] == result["job_key"]


def test_source_reverting_to_an_older_value_is_a_new_visible_revision(store):
    moments = [NOW + timedelta(minutes=index) for index in range(4)]
    for moment, price in zip(moments, ("101", "100.5", "101", "101.00")):
        sync_daily_batch(
            store, exchange="TWSE", symbol="0050", source="fixture", sessions=[DAY],
            fetch=lambda *args, price=price: [candle(close=price)],
            dry_run=False, clock=lambda moment=moment: moment,
        )
    assert store.coverage()[0]["revisions"] == 3
    for moment, expected in zip(moments, ("101", "100.5", "101", "101")):
        row, = store.as_of(
            exchange="TWSE", symbol="0050", timeframe="D", source="fixture",
            start_at=NOW-timedelta(days=3), prediction_at=moment,
        )
        assert row.close == Decimal(expected)


def test_run_log_records_partial_and_redacts_unexpected_error_payload(store):
    partial = run(store, lambda *args: [], dry_run=False)
    assert partial["status"] == "partial"
    assert store.runs()[0]["result"]["missing_sessions"] == [DAY.isoformat()]
    def secret_failure(*args):
        raise RuntimeError("private-key-placeholder")
    with pytest.raises(RuntimeError):
        run(store, secret_failure, dry_run=False)
    saved = store.runs()[0]
    assert saved["status"] == "failed"
    assert saved["finished_at"] is not None
    assert "private-key-placeholder" not in json.dumps(saved)
    assert store.jobs() == []


@pytest.mark.parametrize("rows", [[], [DailyCandle(DAY, None, None, None, Decimal("100"), 2)]])
def test_missing_or_partial_source_does_not_advance_cursor(store, rows):
    result = run(store, lambda *args: rows, dry_run=False)
    assert result["status"] == "partial"
    assert result["missing_sessions"] == [DAY.isoformat()]
    assert store.jobs() == []
    assert store.coverage() == []


@pytest.mark.parametrize("code,budget,expected_calls", [
    ("UPSTREAM_PERMISSION_DENIED", 60, 1),
    ("UPSTREAM_TIMEOUT", 0, 1),
    ("UPSTREAM_TIMEOUT", 60, 2),
])
def test_failed_fetch_respects_request_and_wait_budgets(store, code, budget, expected_calls):
    calls = []
    def fail(*args):
        calls.append(args)
        raise IntradayProviderError(code, 3)
    result = run(store, fail, dry_run=False, max_requests=2,
                 max_wait_seconds=budget, sleep=lambda delay: None, jitter=lambda: 0)
    assert result["status"] == "failed"
    assert len(calls) == expected_calls
    assert store.jobs() == []


@pytest.mark.parametrize("rows", [
    [candle(), candle()],
    [candle(DAY+timedelta(days=1))],
    [candle(close="200")],
])
def test_invalid_source_batch_is_atomic(store, rows):
    with pytest.raises(ValueError):
        run(store, lambda *args: rows, dry_run=False)
    assert store.coverage() == []
    assert store.jobs() == []
