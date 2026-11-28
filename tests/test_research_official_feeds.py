from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO, StringIO
import json
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from django.core.management import call_command
import pytest

from market.providers.open_data import ProviderFailure
from market.providers.research_official import OfficialResearchProvider, SOURCES, parse_feed, source_date
from market.services.research_public_feeds import ResearchPublicFeedStore, official_input_readiness, sync_official_feed


NOW = datetime(2026, 11, 20, 7, tzinfo=timezone.utc)


def index_rows(value="100.01"):
    return [{"Date": "1151119", "TAIEXTotalReturnIndex": value}]


class FakeProvider:
    def __init__(self):
        self.rows, self.calls, self.error = index_rows(), 0, None

    def fetch(self, key, *, clock):
        self.calls += 1
        if self.error:
            raise self.error
        return {"rows": parse_feed(key, self.rows, fetched_at=clock()), "fetched_at": clock(),
                "response_sha256": "a"*64, "http_status": 200}


def test_official_date_formats_and_close_only_benchmark_do_not_invent_open():
    for raw in ("1151119", "20261119", "115/11/19", "2026-11-19"):
        assert source_date(raw) == date(2026, 11, 19)
    result = parse_feed("twse_total_return", index_rows(), fetched_at=NOW)[0]
    assert result["close"] == "100.01"
    assert result["open"] is None
    assert result["return_basis"] == "total_return_index"
    with pytest.raises(ValueError, match="completed"):
        parse_feed("twse_total_return", [{"Date": "1151121", "TAIEXTotalReturnIndex": "100"}], fetched_at=NOW)
    with pytest.raises(ValueError, match="float"):
        parse_feed("twse_total_return", index_rows(100.01), fetched_at=NOW)


def test_forecast_and_reference_cash_fields_remain_distinct_from_action_ledger():
    twse = parse_feed("twse_exright_forecast", [{"Date": "1151201", "Code": "2330", "CashDividend": "6",
        "StockDividendRatio": "0.1", "SubscriptionRatio": "0", "Exdividend": "息"}], fetched_at=NOW)[0]
    tpex = parse_feed("tpex_exright_forecast", [{"ExRrightsExDividendDate": "1151201", "SecuritiesCompanyCode": "6488",
        "CashDividend": "--", "StockDividendRatio": "0.1", "SubscriptionRatioToNewSharesIssued": "0"}], fetched_at=NOW)[0]
    reference = parse_feed("tpex_exright_reference", [{"Date": "1151120", "SecuritiesCompanyCode": "6488",
        "CashDividend": "999", "CashDivdend": "5.7", "StockDivdendThousandShares": "0"}], fetched_at=NOW)[0]
    assert twse["cash_per_share"] == "6"
    assert tpex["cash_per_share"] is None
    assert reference["cash_per_share"] == "5.7"  # 'CashDividend' is ex-price adjustment, not cash/share.
    for item in (twse, tpex, reference):
        assert item["usable_for_total_return"] is False
        assert item["share_factor"] is None
        assert item["announced_at"] is None


def test_monthly_revenue_capture_retains_only_scoped_company_and_original_decimal():
    rows = [{"公司代號": "2603"}, {"公司代號": "2330", "資料年月": "11510",
             "出表日期": "1151120", "營業收入-去年同月增減(%)": "-3.121"}]
    item, = parse_feed("twse_2330_monthly_revenue", rows, fetched_at=NOW)
    assert item["event_key"] == "2330:2026-10-31"
    assert item["month_yoy_pct"] == "-3.121" and item["published_at"] is None
    rows[1]["出表日期"] = "1151121"
    with pytest.raises(ValueError, match="value or date"):
        parse_feed("twse_2330_monthly_revenue", rows, fetched_at=NOW)


def test_provider_bounded_decode_and_schema_failure_are_sanitized():
    class Response(BytesIO):
        status = 200
        def geturl(self):
            return SOURCES["twse_total_return"]["url"]
    def opener(_request, **kwargs):
        assert kwargs["timeout"] == 12
        return Response(json.dumps(index_rows()).encode())
    output = OfficialResearchProvider(opener=opener).fetch("twse_total_return", clock=lambda: NOW)
    assert output["rows"][0]["close"] == "100.01"
    assert len(output["response_sha256"]) == 64
    provider = OfficialResearchProvider(opener=lambda *_args, **_kwargs: Response(b"x"*2_000_001))
    with pytest.raises(ProviderFailure, match="TOO_LARGE"):
        provider.fetch("twse_total_return", clock=lambda: NOW)
    provider = OfficialResearchProvider(opener=lambda *_args, **_kwargs: Response(b"[{invalid} private-payload"))
    with pytest.raises(ProviderFailure, match="FORMAT_CHANGED") as error:
        provider.fetch("twse_total_return", clock=lambda: NOW)
    assert "private-payload" not in str(error.value)


def test_throttle_and_failure_keep_last_good_versions_and_first_seen(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    provider = FakeProvider()
    query = dict(source_key="twse_total_return")
    assert sync_official_feed(store, **query, provider=provider, clock=lambda: NOW)["inserted"] == 1
    assert sync_official_feed(store, **query, provider=provider, clock=lambda: NOW)["status"] == "not_due"
    assert provider.calls == 1
    assert store.observations_as_of(**query, prediction_at=NOW-timedelta(seconds=1)) == []
    first = store.observations_as_of(**query, prediction_at=NOW)[0]
    later = NOW+timedelta(hours=12)
    assert sync_official_feed(store, **query, provider=provider, clock=lambda: later)["inserted"] == 0
    assert store.observations_as_of(**query, prediction_at=later)[0]["available_at"] == first["available_at"]
    provider.error = ProviderFailure("UPSTREAM_RATE_LIMITED", 10000)
    later += timedelta(hours=12)
    assert sync_official_feed(store, **query, provider=provider, clock=lambda: later)["status"] == "failed"
    assert store.observations_as_of(**query, prediction_at=later)[0] == first
    assert datetime.fromisoformat(store.status()[0]["next_attempt_at"]) == later+timedelta(seconds=10000)
    assert store.runs()[0]["status"] == "failed"


def test_strict_event_lookup_needs_observation_and_committed_http_receipt(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    key = "twse_total_return"
    committed = NOW + timedelta(seconds=2)
    token = store.claim_job("official-feed:"+key, now=NOW, seconds=120)
    run = store.start_run("official-feed:"+key, {}, now=NOW, lease_token=token)
    store.reserve(key, token=token, now=NOW)
    result = FakeProvider().fetch(key, clock=lambda: NOW)
    store.commit_feed(key, result, token=token, run_id=run, committed_at=committed)
    query = dict(source_key=key, event_keys=["2026-11-19"], require_committed=True)
    assert store.observations_for_events(**query, prediction_at=NOW) == []
    row, = store.observations_for_events(**query, prediction_at=committed)
    assert row["available_at"] == row["first_seen_at"]
    assert row["committed_at"] == committed.isoformat(timespec="microseconds")
    assert row["response_sha256"] == "a"*64
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_public_feed SET members_sha256=?", ("b"*64,))
    with pytest.raises(ValueError, match="receipt"):
        store.observations_for_events(**query, prediction_at=committed)


def test_late_revision_does_not_hide_earlier_committed_market_value_at_cutoff(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    key = "twse_total_return"
    job = "official-feed:" + key
    provider = FakeProvider()
    next_fetch = NOW + timedelta(hours=12)
    for when, value in ((NOW, "100.01"), (next_fetch, "101.01")):
        provider.rows = index_rows(value)
        token = store.claim_job(job, now=when, seconds=120)
        try:
            store.reserve(key, token=token, now=when)
            run = store.start_run(job, {}, now=when, lease_token=token)
            fetched = provider.fetch(key, clock=lambda: when)
            store.commit_feed(key, fetched, token=token, run_id=run, committed_at=when+timedelta(seconds=2))
        finally:
            store.release_job(job, token)
    query = dict(source_key=key, event_keys=["2026-11-19"], require_committed=True)
    before, = store.observations_for_events(**query, prediction_at=next_fetch+timedelta(seconds=1))
    after, = store.observations_for_events(**query, prediction_at=next_fetch+timedelta(seconds=2))
    assert before["close"] == "100.01"
    assert after["close"] == "101.01"
    assert before["committed_at"] == (NOW+timedelta(seconds=2)).isoformat(timespec="microseconds")


def test_revisions_restore_previous_content_without_reviving_old_first_seen(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    provider = FakeProvider()
    revisions = []
    for index, value in enumerate(("100.01", "101.01", "100.01")):
        now = NOW+timedelta(hours=12*index)
        provider.rows = index_rows(value)
        assert sync_official_feed(store, source_key="twse_total_return", provider=provider, clock=lambda: now)["inserted"] == 1
        row = store.observations_as_of(source_key="twse_total_return", prediction_at=now)[0]
        revisions.append(row["revision"])
    assert len(set(revisions)) == 3
    assert store.observations_as_of(source_key="twse_total_return", prediction_at=NOW)[0]["close"] == "100.01"


def test_empty_latest_notice_list_is_not_historical_action_completeness(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    provider = FakeProvider()
    provider.rows = [{"Date": "1151201", "Code": "2330", "CashDividend": "6"}]
    query = dict(source_key="twse_exright_forecast")
    sync_official_feed(store, **query, provider=provider, clock=lambda: NOW)
    provider.rows = []
    later = NOW+timedelta(hours=12)
    sync_official_feed(store, **query, provider=provider, clock=lambda: later)
    assert store.observations_as_of(**query, prediction_at=later, latest_members_only=True) == []
    assert len(store.observations_as_of(**query, prediction_at=later)) == 1
    assert store.observations_as_of(**query, prediction_at=NOW, latest_members_only=True)[0]["usable_for_total_return"] is False


def test_lease_expiry_prevents_stale_worker_commit(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    token = store.claim_job("official-feed:twse_total_return", now=NOW, seconds=1)
    store.reserve("twse_total_return", token=token, now=NOW)
    result = FakeProvider().fetch("twse_total_return", clock=lambda: NOW+timedelta(seconds=2))
    with pytest.raises(ValueError, match="lease"):
        store.commit_feed("twse_total_return", result, token=token)
    older_result = FakeProvider().fetch("twse_total_return", clock=lambda: NOW)
    with pytest.raises(ValueError, match="lease"):
        store.commit_feed("twse_total_return", older_result, token=token, committed_at=NOW+timedelta(seconds=2))
    assert store.observations_as_of(source_key="twse_total_return", prediction_at=NOW+timedelta(days=1)) == []


def test_cli_default_plan_does_not_create_store_or_fetch(tmp_path):
    path = tmp_path / "official.sqlite3"
    with patch("market.management.commands.sync_research_official_feeds.OfficialResearchProvider") as provider:
        call_command("sync_research_official_feeds", archive=path, sources=["twse_total_return"], stdout=StringIO())
        assert not path.exists()
        provider.assert_not_called()


def test_429_is_one_request_and_keeps_retry_after():
    calls = []
    def opener(*_args, **_kwargs):
        calls.append(1)
        raise HTTPError(SOURCES["twse_total_return"]["url"], 429, "limit", {"Retry-After": "3600"}, None)
    with pytest.raises(ProviderFailure) as error:
        OfficialResearchProvider(opener=opener).fetch("twse_total_return", clock=lambda: NOW)
    assert len(calls) == 1
    assert error.value.retry_after_seconds == 3600


def test_readiness_is_point_in_time_and_does_not_convert_notices_to_cash_labels(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    provider = FakeProvider()
    sync_official_feed(store, source_key="twse_total_return", provider=provider, clock=lambda: NOW)
    before = store.path.read_bytes()
    report = official_input_readiness(store, prediction_at=NOW)
    benchmark = next(row for row in report["feeds"] if row["source_key"] == "twse_total_return")
    assert benchmark["known_rows"] == 1
    assert benchmark["missing_reason"] == "official_benchmark_has_no_open_levels"
    assert benchmark["usable_for_labels"] is False
    earlier = official_input_readiness(store, prediction_at=NOW-timedelta(seconds=1))
    assert all(row["known_rows"] == 0 for row in earlier["feeds"])
    assert store.path.read_bytes() == before


def test_feed_membership_and_observation_tampering_are_detected(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    sync_official_feed(store, source_key="twse_total_return", provider=FakeProvider(), clock=lambda: NOW)
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_public_feed SET members_json='[]'")
    with pytest.raises(ValueError, match="membership integrity"):
        store.observations_as_of(source_key="twse_total_return", prediction_at=NOW, latest_members_only=True)
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_public_observation SET payload_json='{}'")
    with pytest.raises(ValueError, match="observation integrity"):
        store.observations_as_of(source_key="twse_total_return", prediction_at=NOW)


def test_readiness_command_reports_close_only_input_without_writing_archives(tmp_path):
    from market.services.research_price_store import ResearchPriceStore
    price = ResearchPriceStore(tmp_path / "price.sqlite3")
    price.initialize()
    official = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    official.initialize()
    sync_official_feed(official, source_key="twse_total_return", provider=FakeProvider(), clock=lambda: NOW)
    before = [store.path.read_bytes() for store in (price, official)]
    output = StringIO()
    with patch("market.management.commands.audit_long_horizon_data.timezone.now", return_value=NOW):
        call_command("audit_long_horizon_data", price_archive=price.path, public_feed_archive=official.path, stdout=output)
    result = json.loads(output.getvalue())
    assert result["actual_long_backtest_results"] is None
    assert result["public_official_inputs"]["feeds"][0]["known_rows"] == 1
    assert [store.path.read_bytes() for store in (price, official)] == before


def test_cross_origin_redirect_and_unreviewed_sources_are_refused():
    class Response(BytesIO):
        status = 200
        def geturl(self):
            return "https://unreviewed.example/"
    provider = OfficialResearchProvider(opener=lambda *_args, **_kwargs: Response(b"[]"))
    with pytest.raises(ProviderFailure, match="ORIGIN"):
        provider.fetch("twse_total_return", clock=lambda: NOW)
    with pytest.raises(ValueError, match="allow-list"):
        provider.fetch("tpex_total_return", clock=lambda: NOW)


def test_run_completion_and_rows_are_one_atomic_commit(tmp_path):
    store = ResearchPublicFeedStore(tmp_path / "official.sqlite3")
    store.initialize()
    token = store.claim_job("official-feed:twse_total_return", now=NOW, seconds=120)
    store.reserve("twse_total_return", token=token, now=NOW)
    result = FakeProvider().fetch("twse_total_return", clock=lambda: NOW)
    with pytest.raises(ValueError, match="already finished"):
        store.commit_feed("twse_total_return", result, token=token, run_id="missing-run")
    assert store.observations_as_of(source_key="twse_total_return", prediction_at=NOW) == []
    assert store.status()[0]["last_success_at"] is None
    run = store.start_run("official-feed:twse_total_return", {}, now=NOW, lease_token=token)
    store.commit_feed("twse_total_return", result, token=token, run_id=run)
    assert store.runs()[0]["status"] == "committed"
    assert store.runs()[0]["result"]["inserted"] == 1
