"""Bounded follow-up recovery: isolated clocks, no provider network or real data."""
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import sqlite3
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.test import override_settings

from market.management.commands import run_2330_preview_followup as job
from market.providers.intraday import IntradayProviderError


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    clock = [datetime(2026, 11, 30, 12, 10, tzinfo=timezone.utc)]

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0].astimezone(tz) if tz else clock[0].replace(tzinfo=None)

    monkeypatch.setattr(job, "datetime", Frozen)
    monkeypatch.setattr(job, "reviewed_minute_permission", lambda *a, **k: {"sha256": "a"*64})
    ledger = tmp_path / "ledger"
    ledger.touch()
    monkeypatch.setattr(job, "configured_control", lambda *a: SimpleNamespace(path=ledger))
    preview = dict(target_date="2026-11-30", created_at="2026-11-28T05:00:00+00:00",
                   price_session="2026-11-27", input_sha256="b"*64)
    rows = [dict(horizon=h, exit_date=day, exploratory_price="2110" if h==3 else None,
                 fixed_discount_price="2165") for h,day in ((3,"2026-12-02"),(5,"2026-12-04"))]
    monkeypatch.setattr(job, "read_preview", lambda *a, **k: preview)
    monkeypatch.setattr(job, "read_reference_prices", lambda *a, **k: {"rows": rows})
    monkeypatch.setattr(job, "_day_minutes", lambda *a: ([], [], None))
    monkeypatch.setattr(job, "daily_capture_calendar", lambda *a: "trading_session")
    monkeypatch.setattr(job, "context_for_horizon", lambda root, slot, signal, h, **k:
                        dict(entry_date=preview["target_date"], exit_date=rows[0 if h==3 else 1]["exit_date"]))
    monkeypatch.setattr(job, "evaluate", lambda *a, **k: job.empty(
        "pending_maturity", "holding_period_not_mature", a[1]["context"]["exit_date"]))
    def run(**options):
        out = StringIO()
        with override_settings(INTRADAY_READ_ONLY_CACHE=True, FUGLE_API_KEY="isolated-test-key"):
            call_command("run_2330_preview_followup", root=tmp_path, execute=True, stdout=out, **options)
        return json.loads(out.getvalue())
    return clock, run


def test_pre_reservation_rejection_does_not_consume_single_attempt(prepared, tmp_path, monkeypatch):
    _, run = prepared
    errors = [IntradayProviderError("SHARED_PROVIDER_COOLDOWN", 30),
              IntradayProviderError("UPSTREAM_TIMEOUT", 30)]
    errors[1].fugle_request_attempted = True
    calls = []
    class Provider:
        def __init__(self, key):
            pass
        def fetch_intraday_receipt(self):
            calls.append(1)
            raise errors.pop(0)
    monkeypatch.setattr(job, "FugleMinuteCandleProvider", Provider)
    first = run()
    assert first["retry_unspent_attempt"] is True and first["requests"] == 0
    assert not list(tmp_path.glob("v3-2330-preview-minute-attempt-*"))
    assert len(list(tmp_path.glob("v3-2330-preview-deferred-*"))) == 1
    second = run()
    assert second["requests"] == 1 and second["retry_unspent_attempt"] is False
    third = run()
    assert third["source_status"] == "already_attempted_today" and third["requests"] == 0
    assert len(calls) == 2 and len(list(tmp_path.glob("v3-2330-preview-minute-attempt-*"))) == 1
    # Three invocations at an identical clock must retain three separate reports.
    reports = list(tmp_path.glob("v3-2330-preview-followup-*.json"))
    assert len(reports) == 3
    assert sorted(json.loads(path.read_text())["requests"] for path in reports) == [0, 0, 1]


def test_cross_day_recovery_is_retained_only_and_keeps_permission_gate(prepared, monkeypatch):
    clock, run = prepared
    clock[0] += timedelta(days=3)  # 12/03 is not an authorized capture endpoint.
    def unexpected(*a, **k):
        raise AssertionError("Recovery must not open a provider or shared request ledger")
    monkeypatch.setattr(job, "FugleMinuteCandleProvider", unexpected)
    monkeypatch.setattr(job, "configured_control", unexpected)
    assert run()["status"] == "outside_authorized_window"
    recovered = run(settle_retained_only=True)
    assert recovered["requests"] == 0 and recovered["source_status"] == "retained_only_no_http"
    assert recovered["settlement_status"] == "pending_maturity"
    assert recovered["settlement_complete"] is False
    def denied(*a, **k):
        raise ValueError("expired")
    monkeypatch.setattr(job, "reviewed_minute_permission", denied)
    assert run(settle_retained_only=True)["status"] == "blocked_source_permission"


def test_business_status_is_not_a_successful_process_exit(prepared, monkeypatch):
    _, run = prepared
    monkeypatch.setattr(job, "_day_minutes", lambda *a: ([], [object()]*266, None))
    def failed(*a, **k):
        return job.empty("blocked_data", "holding_action_coverage_missing", a[1]["context"]["exit_date"])
    monkeypatch.setattr(job, "evaluate", failed)
    report = run()
    assert report["status"] == "followup_checked"
    assert report["business_status"] == "blocked_data"
    assert report["settlement_complete"] is False
    assert report["outcome_states"]["blocked_data"] == 5


def test_daily_mode_requires_independent_grant_and_current_trading_session(prepared, tmp_path, monkeypatch):
    clock, run = prepared
    clock[0] += timedelta(days=1)
    grants = []
    def reviewed(key, path, **options):
        grants.append(path.name)
        if path.name != job.DAILY_GRANT:
            raise ValueError("wrong scope")
        return {"sha256":"c"*64}
    monkeypatch.setattr(job, "reviewed_minute_permission", reviewed)
    monkeypatch.setattr(job, "daily_capture_calendar", lambda *a: "trading_session")
    calls = []
    def capture(root, day, grant, permission, **kwargs):
        calls.append((day.isoformat(), grant.name))
        return dict(requests=1, source_status="received_266_bars")
    monkeypatch.setattr(job, "capture_completed_session", capture)
    monkeypatch.setattr(job, "run_settlement", lambda *a, **k: dict(
        settlement_complete=False,business_status="pending_maturity"))
    report = run(daily=True)
    assert report["status"] == "daily_followup_checked"
    assert grants == [job.DAILY_GRANT] and calls == [("2026-12-01",job.DAILY_GRANT)]
    assert report["business_status"] == "pending_maturity"
    monkeypatch.setattr(job, "daily_capture_calendar", lambda *a: "closed_session")
    assert run(daily=True)["requests"] == 0
    assert run(daily=True,settle_retained_only=True)["source_status"] == "retained_only_no_http"
    assert len(calls) == 1
    def denied(*a, **k):
        raise ValueError("no daily grant")
    monkeypatch.setattr(job, "reviewed_minute_permission", denied)
    assert run(daily=True)["status"] == "blocked_source_permission"


@pytest.mark.parametrize("attempted", [False, True])
def test_scheduled_retry_only_for_unspent_reservation(prepared, monkeypatch, attempted):
    clock, run = prepared
    calls = []
    pauses = []
    def capture(*args, **kwargs):
        calls.append(kwargs["now"])
        if len(calls) == 1:
            return dict(requests=int(attempted), source_status="UPSTREAM_TIMEOUT" if attempted else "SHARED_PROVIDER_COOLDOWN",
                        retry_unspent_attempt=not attempted, retry_after_seconds=30)
        return dict(requests=1, source_status="received_266_bars")
    def pause(seconds):
        pauses.append(seconds)
        clock[0] += timedelta(seconds=seconds)
    monkeypatch.setattr(job, "capture_completed_session", capture)
    monkeypatch.setattr(job, "sleep", pause)
    result = run(retry_unspent_once=True)
    assert result["requests"] == 1
    assert len(calls) == (1 if attempted else 2)
    assert len(pauses) == (0 if attempted else 1)
    if not attempted:
        assert result["retry_count"] == 1
        assert result["source_status"] == "received_266_bars"


def test_scheduled_retry_cannot_use_changed_grant(prepared, monkeypatch):
    clock, run = prepared
    calls = []
    def capture(*args, **kwargs):
        calls.append(1)
        return dict(requests=0, source_status="SHARED_PROVIDER_COOLDOWN",
                    retry_unspent_attempt=True, retry_after_seconds=30)
    def pause(seconds):
        clock[0] += timedelta(seconds=seconds)
        monkeypatch.setattr(job, "reviewed_minute_permission", lambda *a, **k: {"sha256": "b"*64})
    monkeypatch.setattr(job, "capture_completed_session", capture)
    monkeypatch.setattr(job, "sleep", pause)
    report = run(retry_unspent_once=True)
    assert report["requests"] == 0
    assert report["retry_status"] == "blocked_permission_changed"
    assert len(calls) == 1


def test_daily_capture_report_survives_settlement_failure(prepared,tmp_path,monkeypatch):
    _, run = prepared
    calls=[]
    def capture(*a,**k):
        calls.append(1)
        return dict(requests=1,source_status="received_266_bars")
    def broken(*a,**k):
        raise sqlite3.OperationalError("isolated locked archive")
    monkeypatch.setattr(job,"capture_completed_session",capture)
    monkeypatch.setattr(job,"run_settlement",broken)
    first=run(daily=True)
    second=run(daily=True)
    assert first["business_status"]==second["business_status"]=="blocked_settlement"
    assert not first["settlement_complete"] and first["requests"]==1
    reports=list(tmp_path.glob("v3-2330-daily-followup-*.json"))
    assert len(reports)==2
    assert all(json.loads(p.read_text(encoding="utf-8"))==first for p in reports)


def test_daily_permission_block_has_durable_zero_request_report(prepared,tmp_path,monkeypatch):
    _,run=prepared
    def denied(*a,**k):
        raise ValueError("expired")
    def forbidden(*a,**k):
        raise AssertionError("A denied grant cannot acquire data or evaluate")
    monkeypatch.setattr(job,"reviewed_minute_permission",denied)
    monkeypatch.setattr(job,"capture_completed_session",forbidden)
    monkeypatch.setattr(job,"run_settlement",forbidden)
    report=run(daily=True)
    assert report["status"]==report["business_status"]=="blocked_source_permission"
    assert report["requests"]==0 and not report["settlement_complete"]
    path,=tmp_path.glob("v3-2330-daily-followup-*.json")
    assert json.loads(path.read_text(encoding="utf-8"))==report


@pytest.mark.parametrize("calendar",["closed_session","blocked_calendar"])
def test_fixed_endpoint_checks_current_calendar_before_http(prepared,tmp_path,monkeypatch,calendar):
    _,run=prepared
    monkeypatch.setattr(job,"daily_capture_calendar",lambda *a:calendar)
    def forbidden(*a,**k):
        raise AssertionError("Closed or unknown session cannot fetch")
    monkeypatch.setattr(job,"capture_completed_session",forbidden)
    report=run()
    assert report["source_status"]==calendar and report["requests"]==0
    assert report["business_status"]=="blocked_capture"
    assert not list(tmp_path.glob("v3-2330-preview-minute-attempt-*"))


def test_corrupt_minute_archive_does_not_spend_request(prepared,tmp_path,monkeypatch):
    _,run=prepared
    def broken(*a,**k):
        raise sqlite3.DatabaseError("isolated invalid archive")
    def forbidden(*a,**k):
        raise AssertionError("Corrupt archive cannot spend a provider request")
    monkeypatch.setattr(job,"_day_minutes",broken)
    monkeypatch.setattr(job,"FugleMinuteCandleProvider",forbidden)
    report=run()
    assert report["source_status"]=="blocked_minute_archive" and report["requests"]==0
    assert report["business_status"]=="blocked_capture"
    assert not list(tmp_path.glob("v3-2330-preview-minute-attempt-*"))


def test_followup_preflight_creates_no_execution_report(prepared,tmp_path):
    stream=StringIO()
    before=set(tmp_path.iterdir())
    with override_settings(INTRADAY_READ_ONLY_CACHE=True,FUGLE_API_KEY="isolated-test-key"):
        call_command("run_2330_preview_followup",root=tmp_path,daily=True,stdout=stream)
    assert json.loads(stream.getvalue())["status"]=="ready_to_schedule"
    assert set(tmp_path.iterdir())==before


def test_frozen_inspection_reuses_settlement_without_capture_or_report(prepared, tmp_path, monkeypatch):
    clock, _ = prepared
    clock[0] = datetime(2026, 11, 29, 4, tzinfo=timezone.utc)

    def forbidden(*args, **kwargs):
        raise AssertionError("Inspection must not capture, reserve, or persist")

    for name in ("configured_control", "capture_with_bounded_retry", "persist_report"):
        monkeypatch.setattr(job, name, forbidden)
    observed = []

    def retained_preview(root, *, as_of):
        observed.append(as_of)
        return dict(target_date="2026-11-30", created_at="2026-11-28T05:00:00+00:00",
                    price_session="2026-11-27", input_sha256="b" * 64)

    monkeypatch.setattr(job, "read_preview", retained_preview)
    stream = StringIO()
    before = set(tmp_path.iterdir())
    with override_settings(INTRADAY_READ_ONLY_CACHE=True, FUGLE_API_KEY="isolated-test-key"):
        call_command("run_2330_preview_followup", root=tmp_path, inspect_retained=True, stdout=stream)
    report = json.loads(stream.getvalue())
    assert observed == clock
    assert report["requests"] == 0 and report["settlement_complete"] is False
    assert report["outcome_states"] == {"pending_maturity": 5}
    assert report["outcome_states_by_horizon"] == {"3": {"pending_maturity": 3}, "5": {"pending_maturity": 2}}
    assert [(row["horizon"], row["outcome"]["exit_date"]) for row in report["outcomes"]] == (
        [(3, "2026-12-02")] * 3 + [(5, "2026-12-04")] * 2)
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize("daily", [False, True])
def test_early_followup_does_not_attempt_minute_capture(prepared, tmp_path, monkeypatch, daily):
    clock, run = prepared
    clock[0] -= timedelta(seconds=1)

    def forbidden(*args, **kwargs):
        raise AssertionError("Minute capture is closed until 20:10 Taipei")

    monkeypatch.setattr(job, "capture_with_bounded_retry", forbidden)
    monkeypatch.setattr(job, "_day_minutes", forbidden)
    monkeypatch.setattr(job, "run_settlement", lambda *args, **kwargs: {
        "business_status": "pending_maturity", "settlement_complete": False,
    })
    result = run(daily=daily)
    assert result["requests"] == 0
    if daily:
        assert result["source_status"] == "retained_only_no_http"
    else:
        assert result["status"] == "outside_authorized_window"
    capture = job.capture_completed_session(tmp_path, clock[0].date(), None, None, now=clock[0])
    assert capture == {"requests": 0, "source_status": "outside_authorized_window"}
    assert not list(tmp_path.glob("v3-2330-preview-minute-attempt-*"))
