"""Synthetic receipts only. No exchange, production database or prediction access."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import sqlite3

from django.test import override_settings
import pytest

from market.providers.research_daily_quotes import parse_twse_daily_csv
from market.providers.research_official import parse_feed
from market.services import focus_twse_evidence as service
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.stock_universe import FOCUS_STOCKS


DAY = date(2024, 12, 13)
FETCH = datetime(2024, 12, 13, 11, 59, 59, tzinfo=timezone.utc)
COMMIT = FETCH + timedelta(seconds=2)
SCOPE = tuple(symbol for symbol, _, _ in FOCUS_STOCKS)
REQUEST = dict(since=DAY, until=DAY, as_of=COMMIT)


@pytest.fixture
def store(tmp_path):
    calendar = ResearchCalendarStore(tmp_path / service.CALENDAR)
    calendar.initialize()
    available = FETCH - timedelta(days=30)
    calendar.append_calendar(dict(exchange="TWSE", year=2024, closed_dates=["2024-12-11"],
                                  source_url="https://www.twse.com.tw/synthetic",
                                  fetched_at=available.isoformat()), observed_at=available)
    feeds = ResearchPublicFeedStore(tmp_path / service.FEED)
    feeds.initialize()
    return feeds


def record(store, *, key=service.DAILY, symbols=SCOPE, volume="1000", high="11.00",
           when=FETCH, committed=COMMIT, journal=True):
    if key == service.DAILY:
        body = ("日期,證券代號,開盤價,最高價,最低價,收盤價,成交股數\n" + "".join(
            f"1131213,{symbol},10.00,{high},9.50,10.10,{volume}\n" for symbol in symbols)).encode()
        rows = parse_twse_daily_csv(body, fetched_at=when,
                                    content_disposition="attachment; filename=STOCK_DAY_ALL_20241213.csv")
    else:
        body = json.dumps([dict(Date="1131213", Code=s, Exdividend="息", CashDividend="1.234567")
                           for s in symbols]).encode()
        rows = parse_feed(key, json.loads(body), fetched_at=when)
    digest = hashlib.sha256(body).hexdigest()
    job = "official-feed:" + key
    token = store.claim_job(job, now=when, seconds=120)
    store.reserve(key, token=token, now=when)
    run = store.start_run(job, {}, now=when, lease_token=token) if journal else None
    store.commit_feed(key, dict(rows=rows, http_status=200, fetched_at=when, response_sha256=digest),
                      token=token, committed_at=committed, run_id=run)
    store.release_job(job, token)
    return digest


def test_cli_reads_one_shared_receipt_with_exact_clocks_and_no_writes(tmp_path, store, capsys):
    digest = record(store)
    record(store, key=service.NOTICES, symbols=("2303",))
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert service.main(["--root", str(tmp_path), "--since", DAY.isoformat(), "--until", DAY.isoformat(),
                         "--as-of", COMMIT.isoformat()]) == 0
    result = json.loads(capsys.readouterr().out)
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert result["status"] == "inventory_only" and tuple(result["stocks"]) == SCOPE
    assert result["requests"] == result["writes"] == result["fit_calls"] == 0
    assert not result["historical_pit_certified"] and not result["production_predictions_enabled"]
    assert result["corporate_action_coverage"] == "unknown"
    for name, data in result["stocks"].items():
        bar, = data["bars"]
        assert bar["response_sha256"] == digest and bar["close"] == "10.10"
        assert bar["received_at"] == FETCH.isoformat(timespec="microseconds")
        assert bar["committed_at"] == COMMIT.isoformat(timespec="microseconds")
        assert bar["committed_after_2000"] and not data["missing_ohlcv"]
        if name == "2303":
            notice, = data["retained_notices"]
            assert notice["cash_per_share"] == "1.234567" and not notice["usable_for_total_return"]
        else:
            assert data["retained_notices"] == []


def test_no_backdating_or_unjournaled_prices(tmp_path, store):
    record(store)
    before = service.audit(tmp_path, since=DAY, until=DAY, as_of=COMMIT-timedelta(seconds=1))
    assert all(data["missing_ohlcv"] == [DAY.isoformat()] for data in before["stocks"].values())
    record(store, when=FETCH+timedelta(days=1), committed=COMMIT+timedelta(days=1),
           symbols=("2303",), high="12.00", journal=False)
    later = service.audit(tmp_path, since=DAY, until=DAY, as_of=COMMIT+timedelta(days=1))
    assert later["stocks"]["2303"]["bars"][0]["high"] == "11.00"


def test_missing_is_per_symbol_excludes_closed_days_and_zero_volume(tmp_path, store):
    record(store, symbols=("2303", "5347"), volume="0")
    report = service.audit(tmp_path, since=date(2024, 12, 9), until=date(2024, 12, 15),
                           as_of=COMMIT+timedelta(days=3))
    assert report["sessions"] == ["2024-12-09", "2024-12-10", "2024-12-12", "2024-12-13"]
    assert "5347" not in report["stocks"]
    assert report["stocks"]["2303"]["missing_ohlcv"] == report["sessions"]
    assert report["stocks"]["2303"]["excluded"][0]["reason"] == "incomplete_or_zero_volume"
    assert not report["stocks"]["2330"]["excluded"]


def test_respects_configured_subset_no_other_symbol(tmp_path, store):
    record(store, symbols=("2330",))
    with override_settings(P6_STOCK_UNIVERSE=FOCUS_STOCKS[:2]):
        result = service.audit(tmp_path, **REQUEST)
        assert result["symbols"] == ["2330", "2303"]
        assert result["stocks"]["2303"]["bars"] == []
        assert result["stocks"]["2303"]["missing_ohlcv"] == [DAY.isoformat()]
        with pytest.raises(ValueError):
            service.audit(tmp_path, symbols=["3711"], **REQUEST)


def test_chunks_bounded_at_21_queries_including_sparse_sessions(tmp_path, store, monkeypatch):
    record(store)
    calls = []
    original = ResearchPublicFeedStore.observations_for_events

    def traced(self, **kwargs):
        assert kwargs["require_committed"]
        calls.append(len(kwargs["event_keys"]))
        return original(self, **kwargs)

    monkeypatch.setattr(ResearchPublicFeedStore, "observations_for_events", traced)
    result = service.audit(tmp_path, since=date(2024, 12, 2), until=DAY, as_of=COMMIT)
    assert max(calls) == 21 and sum(calls) == len(result["sessions"])*len(SCOPE)*2
    assert len(result["stocks"]["2303"]["bars"]) == 1


def test_bad_quote_or_membership_is_rejected(tmp_path, store):
    record(store, high="10.00")
    with pytest.raises(ValueError, match="OHLC"):
        service.audit(tmp_path, **REQUEST)
    with sqlite3.connect(store.path) as connection:
        connection.execute("UPDATE research_public_feed SET members_sha256=?", ("a"*64,))
    with pytest.raises(ValueError, match="receipt|membership"):
        service.audit(tmp_path, **REQUEST)


def test_absent_archives_do_not_create_files(tmp_path, capsys):
    assert service.main(["--root", str(tmp_path), "--since", DAY.isoformat(), "--until", DAY.isoformat()]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "missing_archives"
    assert not list(tmp_path.iterdir())


def test_wal_without_sidecars_fails_closed_before_opening(tmp_path, store):
    connection = sqlite3.connect(store.path)
    try:
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    finally:
        connection.close()
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError, match="WAL"):
        service.audit(tmp_path, **REQUEST)
    assert before == set(tmp_path.iterdir())


def test_missing_calendar_year_is_not_an_empty_success(tmp_path, store):
    result = service.audit(tmp_path, since=date(2023, 12, 1), until=date(2023, 12, 4), as_of=COMMIT)
    assert result["reason"] == "official_calendar_unavailable" and "stocks" not in result


@pytest.mark.parametrize("change", [
    {"since": DAY - timedelta(days=93)}, {"since": DAY + timedelta(days=1)},
    {"as_of": FETCH.replace(tzinfo=None)}, {"as_of": FETCH - timedelta(hours=8)},
    {"as_of": datetime.now(timezone.utc) + timedelta(days=1)},
    {"symbols": ["2303", "2303"]}, {"symbols": ["5347"]}, {"symbols": []},
])
def test_reject_invalid_scope_or_cutoff(tmp_path, change):
    with pytest.raises(ValueError):
        service.audit(tmp_path, **{**REQUEST, **change})
