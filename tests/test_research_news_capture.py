"""P4 live-capture contracts using isolated synthetic wire responses."""
import csv
import io
import json
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
from django.core.management import call_command
from django.test import override_settings

from market.services.research_news import ResearchNewsStore
from market.services.research_news_ablation import audit, capture_history, feature_evidence
from market.services.research_news_capture import capture
from market.services.research_total_return import TAIPEI


NOW = datetime(2026, 11, 26, 19, 55, tzinfo=TAIPEI)


@pytest.mark.parametrize("failed", ["news", "market_control"])
def test_scheduled_source_archive_failure_does_not_discard_other_controls(failed, tmp_path, monkeypatch):
    from market.management.commands import capture_2330_research_news as job
    from market.services.research_2330_evening_cycle import _phase_result

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return (NOW + timedelta(minutes=15)).astimezone(tz)

    work = tmp_path / "work"
    work.mkdir()
    (work / "v3-calendar-observations.sqlite3").touch()
    monkeypatch.setattr(job, "datetime", Clock)
    monkeypatch.setattr(job.ResearchCalendarStore, "sessions_as_of", lambda *_args, **_kwargs: {
        "status": "available", "sessions": [NOW.date()]})
    calls = []

    def child(name):
        def run(*args, **kwargs):
            calls.append(name)
            if name == failed:
                raise sqlite3.DatabaseError("isolated source archive failure")
            return {"status": "committed", "requests": 1}
        return run

    for attr, name in (("capture", "news"), ("_market", "market_control"),
                       ("_institutional", "institutional_control"), ("_monthly_revenue", "monthly_revenue_control")):
        monkeypatch.setattr(job, attr, child(name))
    stream = io.StringIO()
    with override_settings(BASE_DIR=tmp_path, INTRADAY_READ_ONLY_CACHE=True):
        call_command("capture_2330_research_news", scheduled=True, execute=True, post_cutoff=True,
                     with_prior_finmind=True, stdout=stream)
    report = json.loads(stream.getvalue())
    broken = report if failed == "news" else report[failed]
    assert broken["status"] == "blocked_local_evidence" and broken["requests"] is None
    assert calls == ["news", "market_control", "institutional_control", "monthly_revenue_control"]
    assert report["institutional_control"]["status"] == report["monthly_revenue_control"]["status"] == "committed"
    phase = _phase_result("market_news", {"state": "checked", "reports": [report]})
    assert phase["state"] == "blocked"
    assert "blocked_local_evidence" in phase["business_statuses"]
    assert phase["source_checks"]["institutional"] == phase["source_checks"]["revenue"] == "committed"
    assert phase["source_checks"]["news" if failed == "news" else "market"] == "blocked_local_evidence"


def test_market_cooldown_without_success_is_not_reported_as_healthy(tmp_path, monkeypatch):
    from market.management.commands import capture_2330_research_news as job
    key = "twse_total_return"
    source = {"source_key": key, "last_success_at": None, "error_code": "UPSTREAM_HTTP_429"}
    monkeypatch.setattr(job, "_index_store", lambda *_: Mock(status=lambda: [source]))
    monkeypatch.setattr(job, "sync_official_feed", lambda *_args, **_kwargs: {"status": "not_due", "requests": 0})
    assert job._market(tmp_path)["status"] == "cooldown"
    source.update(last_success_at=NOW.isoformat(), error_code=None)
    assert job._market(tmp_path)["status"] == "not_due"


@pytest.mark.parametrize("previous,expected", [("committed", "not_due"), ("failed", "blocked_source")])
def test_weekly_revenue_reuses_only_a_successful_attempt(previous, expected, tmp_path, monkeypatch):
    from market.management.commands import capture_2330_research_news as job

    path = tmp_path / "official.sqlite3"
    store = job._index_store(path)
    key = "official-feed:twse_2330_monthly_revenue"
    token = store.claim_job(key, now=NOW, seconds=120)
    run = store.start_run(key, {}, now=NOW, lease_token=token)
    store.finish_run(run, now=NOW, result={"status": previous})
    store.release_job(key, token)
    no_request = Mock(side_effect=AssertionError("Weekly retry budget must remain unchanged"))
    monkeypatch.setattr(job, "sync_official_feed", no_request)
    assert job._monthly_revenue(path, NOW+timedelta(minutes=5)) == {"status": expected, "requests": 0}
    no_request.assert_not_called()


def bulletin(*, symbol="2330", report="1151126", published="154900"):
    file = io.StringIO()
    writer = csv.writer(file)
    writer.writerow(("出表日期", "公司代號", "公司名稱", "主旨", "發言日期", "發言時間", "說明"))
    writer.writerow((report, symbol, "測試公司", "公告營收", "1151126", published,
                     "公司公告十月營收為新台幣一百億元，受海外需求增加影響，較前月成長百分之五。"))
    return file.getvalue().encode()


def test_captured_bulletin_is_versioned_available_from_receipt_not_announcement(tmp_path):
    store = ResearchNewsStore(tmp_path / "v3-news-observations.sqlite3")
    fetch = Mock(return_value=bulletin())
    dry = capture(store, fetch=fetch, clock=lambda: NOW)
    assert dry["requests"] == 0 and not store.path.exists()
    report = capture(store, execute=True, fetch=fetch, clock=lambda: NOW)
    assert report["inserted"] == report["requests"] == 1
    assert report["article_text_persisted"] is False
    assert report["full_news_coverage_verified"] is False
    repeat = capture(store, execute=True, fetch=fetch, clock=lambda: NOW + timedelta(minutes=1))
    assert repeat["requests"] == repeat["inserted"] == 0
    assert fetch.call_count == 1
    old = NOW - timedelta(seconds=1)
    assert not capture_history(store, old)
    assert store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=old) == []
    rows = store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW)
    assert len(rows) == 1 and rows[0]["event_topics"]
    assert "一百億元" not in str(rows)
    clock = NOW + timedelta(minutes=5)
    features = feature_evidence(store, capture_history(store, clock), clock)
    assert features["all_source_coverage"] == "unknown"
    assert features["official_response_sha256"] == report["response_sha256"]
    assert set(features["features"]) == {"1", "3", "7"}
    assert features["features"]["7"]["event_topic_counts"]
    results = audit(tmp_path, cutoff=clock)
    assert results["fit_calls"] == 0
    assert all(item["metrics"] is None for item in results["horizons"].values())


def test_bulletin_received_after_cutoff_cannot_be_used_in_that_signal(tmp_path):
    store = ResearchNewsStore(tmp_path / "events.sqlite3")
    cutoff = NOW + timedelta(minutes=5)
    receipt = cutoff + timedelta(seconds=1)
    report = capture(store, execute=True, fetch=bulletin, clock=lambda: receipt)
    assert report["status"] == "committed"
    assert not capture_history(store, cutoff)
    assert store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=cutoff) == []
    assert len(capture_history(store, receipt)) == 1


def test_observed_empty_stock_snapshot_is_unknown_direction_not_neutral(tmp_path):
    store = ResearchNewsStore(tmp_path / "events.sqlite3")
    result = capture(store, execute=True, fetch=lambda: bulletin(symbol="2603"), clock=lambda: NOW)
    assert result["status"] == "committed" and result["scoped_events"] == result["inserted"] == 0
    clock = NOW + timedelta(minutes=5)
    features = feature_evidence(store, capture_history(store, clock), clock)
    assert features["official_scoped_events"] == 0
    assert features["features"]["7"]["news_score"] is None
    assert features["all_source_coverage"] == "unknown"


def test_stale_or_future_dated_bulletin_cannot_mark_coverage(tmp_path):
    for index, body in enumerate((bulletin(report="1151125"), bulletin(published="225500"))):
        store = ResearchNewsStore(tmp_path / f"stale-{index}.sqlite3")
        report = capture(store, execute=True, fetch=lambda: body, clock=lambda: NOW)
        assert report["status"] == "blocked_source" and report["inserted"] == 0
        assert not capture_history(store, NOW)
        assert store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW) == []


def test_403_requires_review_and_429_honors_retry_after(tmp_path):
    for code in (403, 429):
        store = ResearchNewsStore(tmp_path / f"status-{code}.sqlite3")
        fetch = Mock(side_effect=HTTPError("https://example.test", code, "test", {"Retry-After":"180000"}, None))
        first = capture(store, execute=True, fetch=fetch, clock=lambda: NOW)
        assert first["http_status"] == code
        next_day = capture(store, execute=True, fetch=fetch, clock=lambda: NOW + timedelta(days=1))
        assert next_day["status"] == ("blocked_permission" if code == 403 else "cooldown")
        fetch.assert_called_once()
