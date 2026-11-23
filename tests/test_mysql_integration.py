import os

import pytest
from config.test_database_guard import validate_disposable_test_database
from django.db import NotSupportedError, connection
from django.test.utils import setup_databases, teardown_databases


@pytest.fixture(scope="session")
def project_database():
    if os.environ.get("RUN_MYSQL_INTEGRATION") != "YES":
        pytest.skip("set RUN_MYSQL_INTEGRATION=YES to opt into disposable database tests")
    try:
        validate_disposable_test_database(
            connection.settings_dict, os.environ.get("MYSQL_TEST_ALLOW_DROP", "")
        )
    except ValueError as exc:
        pytest.fail(str(exc))

    original_name = connection.settings_dict["NAME"]
    connection.close()
    connection.settings_dict["NAME"] = ""
    try:
        try:
            connection.ensure_connection()
            cursor_context = connection.cursor()
        except NotSupportedError:
            if connection.connection is None:
                raise
            cursor_context = connection.connection.cursor()
        with cursor_context as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()[0]
    except Exception as exc:
        pytest.fail(f"Could not identify the configured MySQL server: {type(exc).__name__}")
    finally:
        connection.close()
        connection.settings_dict["NAME"] = original_name
    lowered = version.lower()
    if "mariadb" in lowered:
        numbers = tuple(int(part) for part in version.split("-", 1)[0].split("."))
        if numbers < (10, 4):
            pytest.skip(f"requires MariaDB 10.4+; configured server reports {version}")
    elif not version.startswith("8.4."):
        pytest.skip(f"requires MySQL 8.4 or the configured XAMPP MariaDB; server reports {version}")

    old_config = setup_databases(verbosity=0, interactive=False)
    try:
        yield version
    finally:
        teardown_databases(old_config, verbosity=0)


@pytest.fixture(autouse=True)
def clean_mysql_tables(project_database):
    # Each case has a fresh logical client budget. Requests within one case
    # still share the real rate limiter; never disable it or raise its limit.
    from market.middleware import _lock, _requests
    with _lock:
        _requests.clear()
    from market.models import (
        DailyPrice, HistoricalSeriesCache, Instrument, IntradayQuoteCache, MinuteCandle,
        MinuteCandleSubscription, MinuteCandleSyncState, ProviderControl, ProviderSymbolUse,
        QuoteCache, RefreshState,
    )

    MinuteCandle.objects.all().delete()
    MinuteCandleSubscription.objects.all().delete()
    MinuteCandleSyncState.objects.all().delete()
    HistoricalSeriesCache.objects.all().delete()
    IntradayQuoteCache.objects.all().delete()
    ProviderSymbolUse.objects.all().delete()
    ProviderControl.objects.all().delete()
    QuoteCache.objects.all().delete()
    DailyPrice.objects.all().delete()
    Instrument.objects.all().delete()
    RefreshState.objects.all().delete()


def test_demo_load_is_repeatable_and_does_not_replace_other_cache():
    from io import StringIO

    from django.core.management import call_command
    from django.utils import timezone

    from market.models import Instrument, QuoteCache

    instrument = Instrument.objects.create(
        symbol="2330", name="保留名稱", exchange="TWSE", asset_type="ordinary_stock"
    )
    real_cache = QuoteCache.objects.create(
        instrument=instrument, source="OtherProvider", data_mode="after_hours",
        price="777.0000", status="ok", fetched_at=timezone.now(),
    )
    call_command("load_demo", stdout=StringIO())
    call_command("load_demo", stdout=StringIO())

    instrument.refresh_from_db()
    real_cache.refresh_from_db()
    assert instrument.name == "保留名稱"
    assert real_cache.price == 777
    assert QuoteCache.objects.filter(source="DemoProvider", data_mode="demo").count() == 4
    assert QuoteCache.objects.filter(source="DemoProvider", data_mode="demo", trade_date__isnull=False).count() == 0


def test_two_clients_and_repeated_stock_selection_share_one_evaluation_version():
    from unittest.mock import patch

    from django.test import Client
    from market.models import Instrument, StockEvaluation, StockEvaluationRevision
    from market.services.stock_evaluations import process_stock_evaluations

    instrument = Instrument.objects.create(
        symbol="9876", name="測試電子", exchange="TWSE", asset_type="ordinary_stock"
    )
    clients = [Client(), Client()]
    url = "/api/v1/news/?symbol=9876&market=TWSE&limit=30"
    with patch("market.services.global_news.build_news_payload", return_value={
        "symbol": "9876", "market": "TWSE", "overall_sentiment": "無足夠資料",
        "overall_explanation": "隔離測試資料。", "unique_event_count": 0,
        "evidence_strength": "不足", "period_days": 7, "results": [], "count": 0,
    }) as builder:
        responses = [clients[index % 2].get(url) for index in range(10)]
        assert all(response.status_code == 200 for response in responses)
        assert all(response.json()["overall_sentiment"] == "待評估" for response in responses)
        assert all(response.json()["evaluation"]["news"]["status"] == "queued" for response in responses)
        state = StockEvaluation.objects.get(instrument=instrument)
        assert state.news_calculation_count == 0

        process_stock_evaluations()
        state.refresh_from_db()
        assert state.news_status == "ready" and state.news_version == 1
        assert state.news_calculation_count == 1
        assert state.entry_status == "unavailable" and state.entry_version == 1
        assert state.entry_calculation_count == 1
        assert state.entry_result["missing"]
        assert builder.call_count == 1

        refreshed = [clients[index % 2].get(url).json() for index in range(10)]
        assert all(row["evaluation"]["news"]["version"] == 1 for row in refreshed)
        assert all(row["evaluation"]["news"]["calculation_count"] == 1 for row in refreshed)
        assert process_stock_evaluations() == []
        assert builder.call_count == 1
        assert StockEvaluationRevision.objects.filter(evaluation=state, kind="news").count() == 1
        assert StockEvaluationRevision.objects.filter(evaluation=state, kind="entry").count() == 1


def test_entry_page_reads_saved_result_and_recalculates_once_per_changed_minute_input():
    from datetime import date, datetime, time, timedelta
    from decimal import Decimal
    from django.test import Client
    from zoneinfo import ZoneInfo

    from market.models import Instrument, MinuteCandle, StockEvaluation
    from market.services.stock_evaluations import process_stock_evaluations, queue_entry_if_input_changed

    instrument = Instrument.objects.create(
        symbol="T901", name="盤中測試股", exchange="TWSE", asset_type="ordinary_stock",
    )
    taipei = ZoneInfo("Asia/Taipei")
    days = []
    cursor = date(2026, 9, 1)
    while len(days) < 13:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor += timedelta(days=1)
    candles = []
    for session_index, trade_date in enumerate(days):
        for minute in range(270 if trade_date == days[-1] else 40):
            started = datetime.combine(trade_date, time(9, 0), tzinfo=taipei) + timedelta(minutes=minute)
            opened = Decimal("100") + Decimal(session_index) / Decimal("10") + Decimal(minute) / Decimal("100")
            close = opened + Decimal("0.01")
            candles.append(MinuteCandle(
                instrument=instrument, started_at=started, trade_date=trade_date,
                open=opened, high=close + Decimal("0.1"), low=opened - Decimal("0.1"),
                close=close, volume_lots=100, completed=True,
            ))
    MinuteCandle.objects.bulk_create(candles)
    client = Client()
    url = "/api/v1/intraday/analysis/T901/?market=TWSE"
    responses = [client.get(url) for _ in range(10)]
    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["evaluation"]["status"] == "queued" for response in responses)
    state = StockEvaluation.objects.get(instrument=instrument)
    assert state.entry_calculation_count == 0

    process_stock_evaluations()
    state.refresh_from_db()
    assert state.entry_version == 1 and state.entry_calculation_count == 1
    assert state.entry_result["last_session_rating"] is None
    assert state.entry_result["preliminary_last_session_rating"] in {"極度不推薦", "不推薦", "普通", "推薦", "極度推薦"}
    assert state.entry_result["rating"] is None
    assert state.entry_result["status"] == "綜合評級資料不足"
    assert state.entry_result["missing"]
    assert state.entry_result["confidence"] == "待驗證"

    from market.services.minute_candles import build_entry_evaluation
    late_close = datetime.combine(days[-1], time(13, 30, 30), tzinfo=taipei)
    late_result, _, _ = build_entry_evaluation(instrument, now=late_close)
    assert late_result["rating"] is None
    assert late_result["status"] == "綜合評級資料不足"
    assert late_result["last_session_rating"] is None
    assert late_result["preliminary_last_session_rating"] in {"極度不推薦", "不推薦", "普通", "推薦", "極度推薦"}

    [client.get(url) for _ in range(10)]
    assert process_stock_evaluations() == []
    state.refresh_from_db()
    assert state.entry_calculation_count == 1

    last = candles[-1]
    new_time = last.started_at + timedelta(minutes=1)
    MinuteCandle.objects.create(
        instrument=instrument, started_at=new_time, trade_date=last.trade_date,
        open=last.close, high=last.close + Decimal("0.1"), low=last.close - Decimal("0.1"),
        close=last.close + Decimal("0.01"), volume_lots=100, completed=True,
    )
    queue_entry_if_input_changed(instrument)
    process_stock_evaluations()
    state.refresh_from_db()
    assert state.entry_calculation_count == 2
    queue_entry_if_input_changed(instrument)
    assert process_stock_evaluations() == []
    state.refresh_from_db()
    assert state.entry_calculation_count == 2


def test_same_yahoo_article_correction_retracts_old_score_and_keeps_revision_reason():
    from datetime import timedelta
    from unittest.mock import patch

    from django.utils import timezone
    from market.models import (
        CompanyAnnouncement, GlobalNewsEvent, Instrument, StockEvaluation, StockEvaluationRevision,
        YahooStockNewsSyncState,
    )
    from market.providers.yahoo_stock_news import YahooItem
    from market.services.stock_evaluations import cached_evaluation_payload, process_stock_evaluations
    from market.services.yahoo_stock_news import _sync_one

    GlobalNewsEvent.objects.all().delete()
    CompanyAnnouncement.objects.filter(exchange="TWSE", symbol="2330").delete()
    instrument = Instrument.objects.create(
        symbol="2330", name="台積電", exchange="TWSE", asset_type="ordinary_stock"
    )
    now = timezone.now()
    url = "https://tw.stock.yahoo.com/news/p6-isolated-correction.html"
    first = YahooItem(
        "台積電10月營收年增20%", "公司公告2026年10月營收年增20%，合併營收達3,100億元。",
        url, now - timedelta(minutes=5),
    )
    corrected = YahooItem(
        "台積電供應合約最新狀況", "公司公告澄清，否認市場傳聞的新增合約；目前沒有新訂單，營收沒有變化。",
        url, now - timedelta(minutes=5),
    )
    yahoo_state = YahooStockNewsSyncState.objects.create(instrument=instrument)
    with patch("market.services.yahoo_stock_news.fetch_feed", side_effect=[
        ([first], 200, "", ""), ([corrected], 200, "", ""),
    ]):
        _sync_one(yahoo_state, now=now)
        cached_evaluation_payload(instrument)
        process_stock_evaluations()
        evaluation = StockEvaluation.objects.get(instrument=instrument)
        original = StockEvaluationRevision.objects.get(
            evaluation=evaluation, kind="news", version=1
        )
        original_item = original.result["results"][0]
        assert original_item["sentiment"] == "偏多"
        assert original_item["include_in_overall"] is True

        _sync_one(yahoo_state, now=timezone.now() + timedelta(minutes=16))
        pending = cached_evaluation_payload(instrument)
        assert pending["evaluation"]["news"]["stale"] is True
        process_stock_evaluations()
        evaluation.refresh_from_db()
        latest = evaluation.news_result["results"][0]
        assert latest["claim_status"] == "denied"
        assert latest["score"] is None and latest["include_in_overall"] is False
        assert evaluation.news_version == 2
        assert evaluation.news_change_reason == "evidence_correction"
        revisions = list(StockEvaluationRevision.objects.filter(
            evaluation=evaluation, kind="news"
        ).order_by("version"))
        assert [row.change_reason for row in revisions] == ["first_evaluation", "evidence_correction"]
        assert revisions[0].result["results"][0]["sentiment"] == "偏多"
        assert revisions[1].result["results"][0]["sentiment"] == "待確認"


def test_global_event_only_queues_related_saved_stocks_and_expired_window_reaggregates():
    from datetime import timedelta
    from unittest.mock import patch

    from django.utils import timezone
    from market.models import (
        GlobalNewsArticle, GlobalNewsEvent, Instrument, StockEvaluation,
        StockEvaluationRevision,
    )
    from market.services.stock_evaluations import (
        cached_evaluation_payload, process_stock_evaluations,
        queue_expired_evaluations, queue_saved_evaluations_for_global_events,
    )

    tsmc = Instrument.objects.create(
        symbol="2330", name="台積電", exchange="TWSE", asset_type="ordinary_stock"
    )
    bank = Instrument.objects.create(
        symbol="2881", name="富邦金", exchange="TWSE", asset_type="ordinary_stock"
    )
    with patch("market.services.global_news.build_news_payload", side_effect=lambda symbol, **kwargs: {
        "symbol": symbol, "market": "TWSE", "overall_sentiment": "無足夠資料",
        "overall_explanation": "隔離測試。", "unique_event_count": 0, "results": [], "count": 0,
    }):
        for instrument in (tsmc, bank):
            cached_evaluation_payload(instrument)
        process_stock_evaluations()

    now = timezone.now()
    event = GlobalNewsEvent.objects.create(
        event_key="p6-test-tsmc-event", title="NVIDIA AI supply chain update",
        category="supply_chain_ai", summary_zh="NVIDIA新聞稿確認台積電先進製程出貨。",
        fact_codes=["tsmc_ai_platform_shipments"], published_at=now - timedelta(seconds=10),
    )
    GlobalNewsArticle.objects.create(
        event=event, source_key="nvidia", source_name="NVIDIA",
        title=event.title, source_text="NVIDIA statement names TSMC and volume shipments.",
        original_url="https://nvidianews.nvidia.com/news/p6-isolated-event",
        url_sha256="p6-test-tsmc-url-hash", published_at=event.published_at,
    )
    queued = queue_saved_evaluations_for_global_events([event.pk])
    assert queued == [{"exchange": "TWSE", "symbol": "2330"}]
    assert StockEvaluation.objects.get(instrument=tsmc).news_status == "queued"
    assert StockEvaluation.objects.get(instrument=bank).news_status == "ready"
    with patch("market.services.global_news.build_news_payload", return_value={
        "symbol": "2330", "market": "TWSE", "overall_sentiment": "偏多",
        "overall_explanation": "隔離事件。", "unique_event_count": 1, "results": [], "count": 0,
    }):
        process_stock_evaluations()
    tsmc_state = StockEvaluation.objects.get(instrument=tsmc)
    assert tsmc_state.news_version == 2 and tsmc_state.news_change_reason == "new_evidence"

    tsmc_state.news_expires_at = timezone.now() - timedelta(seconds=1)
    tsmc_state.save(update_fields=["news_expires_at"])
    with patch("market.services.stock_evaluations.NEWS_PERIOD_DAYS", 0):
        assert queue_expired_evaluations() == 1
        tsmc_state.refresh_from_db()
        assert tsmc_state.news_status == "queued"
        assert tsmc_state.news_change_reason == "statistics_window_expired"
        with patch("market.services.global_news.build_news_payload", return_value={
            "symbol": "2330", "market": "TWSE", "overall_sentiment": "無足夠資料",
            "overall_explanation": "統計窗已到期。", "unique_event_count": 0, "results": [], "count": 0,
        }):
            process_stock_evaluations()
        tsmc_state.refresh_from_db()
        assert tsmc_state.news_version == 3
        assert tsmc_state.news_change_reason == "statistics_window_expired"
        revisions = list(StockEvaluationRevision.objects.filter(
            evaluation=tsmc_state, kind="news"
        ).order_by("version").values_list("version", "change_reason"))
        assert revisions == [(1, "first_evaluation"), (2, "new_evidence"), (3, "statistics_window_expired")]


def test_database_constraints_and_nulls_keep_codes_and_dates():
    from datetime import date

    from django.db import IntegrityError, transaction
    from django.utils import timezone

    from market.models import DailyPrice, Instrument, QuoteCache, RefreshState

    instrument = Instrument.objects.create(
        symbol="0050", name="零股代碼測試", exchange="TWSE", asset_type="ordinary_stock"
    )
    row = DailyPrice.objects.create(
        instrument=instrument, trade_date=date(2026, 10, 10), close=None,
        volume_shares=None, source="fixture", fetched_at=timezone.now(),
    )
    assert Instrument.objects.get(pk=instrument.pk).symbol == "0050"
    assert row.close is None and row.volume_shares is None
    with pytest.raises(IntegrityError), transaction.atomic():
        DailyPrice.objects.create(
            instrument=instrument, trade_date=date(2026, 10, 10), source="duplicate",
            fetched_at=timezone.now(),
        )
    QuoteCache.objects.create(instrument=instrument, source="DemoProvider", data_mode="demo")
    with pytest.raises(IntegrityError), transaction.atomic():
        QuoteCache.objects.create(instrument=instrument, source="DemoProvider", data_mode="demo")
    RefreshState.objects.create(provider="demo", scope="all")
    with pytest.raises(IntegrityError), transaction.atomic():
        RefreshState.objects.create(provider="demo", scope="all")


def test_quote_update_retains_last_good_and_ignores_stale_responses():
    from datetime import timedelta
    from decimal import Decimal

    from django.utils import timezone

    from market.models import Instrument, QuoteCache
    from market.services.quotes import record_quote_update

    instrument = Instrument.objects.create(
        symbol="2330", name="示範普通股", exchange="TWSE", asset_type="ordinary_stock"
    )
    now = timezone.now()
    cache, result = record_quote_update(
        instrument=instrument, source="DemoProvider", data_mode="demo", attempted_at=now,
        fetched_at=now, price=Decimal("100.00"),
    )
    assert result == "created" and cache.price == Decimal("100.00")
    cache, result = record_quote_update(
        instrument=instrument, source="DemoProvider", data_mode="demo",
        attempted_at=now + timedelta(seconds=3), fetched_at=now - timedelta(seconds=1), price=Decimal("1.00"),
    )
    assert result == "stale_response_ignored"
    assert cache.price == Decimal("100.00") and cache.status == QuoteCache.Status.STALE
    cache, result = record_quote_update(
        instrument=instrument, source="DemoProvider", data_mode="demo",
        attempted_at=now + timedelta(seconds=4), error_code="PROVIDER_ERROR",
    )
    assert result == "failed"
    assert cache.price == Decimal("100.00") and cache.status == QuoteCache.Status.UPDATE_FAILED


def test_db_api_search_quote_history_and_ordering():
    import json
    from datetime import date, timedelta

    from django.test import Client
    from django.utils import timezone

    from market.models import DailyPrice, Instrument, QuoteCache

    instrument = Instrument.objects.create(
        symbol="2330", name="示範晶片", exchange="TWSE", asset_type="ordinary_stock"
    )
    QuoteCache.objects.create(
        instrument=instrument, source="DemoProvider", data_mode="demo", price="100.0000",
        fetched_at=timezone.now(), status="ok", market_state="unknown",
    )
    for offset in range(5):
        DailyPrice.objects.create(
            instrument=instrument, trade_date=date(2026, 10, 1) + timedelta(days=offset),
            close=str(100 + offset), source="fixture", fetched_at=timezone.now(),
        )
    client = Client()
    assert client.get("/api/v1/instruments/?q=2330").json()["results"][0]["symbol"] == "2330"
    assert client.get("/api/v1/quotes/2330/").status_code == 503
    QuoteCache.objects.create(
        instrument=instrument, source="OpenDataProvider", data_mode="after_hours", price="100.0000",
        trade_date=date(2026, 10, 5), fetched_at=timezone.now(), status="ok",
    )
    assert client.get("/api/v1/quotes/2330/").json()["data_mode"] == "after_hours"
    history = client.get("/api/v1/history/2330/?limit=3").json()
    assert [row["trade_date"] for row in history["results"]] == [
        "2026-10-03", "2026-10-04", "2026-10-05"
    ]
    assert history["start_date"] == "2026-10-03"
    assert history["count"] == 3
    assert history["available_count"] == 5
    assert history["available_start_date"] == "2026-10-01"
    assert history["available_end_date"] == "2026-10-05"


def test_intraday_hot_stocks_use_latest_official_twse_daily_volume_without_fabrication():
    from datetime import date, timedelta

    from django.test import Client
    from django.utils import timezone
    from unittest.mock import patch

    from market.models import DailyPrice, Instrument
    from market.services.market_data import RefreshResult

    today = date(2026, 10, 12)
    ordinary = []
    for index in range(7):
        instrument = Instrument.objects.create(
            symbol=f"H{index:03d}", name=f"成交量測試 {index}",
            exchange=Instrument.Exchange.TWSE,
            asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        ordinary.append(instrument)
        DailyPrice.objects.create(
            instrument=instrument, trade_date=today, close="123.5000",
            volume_shares=(index + 1) * 100, source="OpenDataProvider", fetched_at=timezone.now(),
        )
        if index == 6:
            DailyPrice.objects.create(
                instrument=instrument, trade_date=today - timedelta(days=1), close="999.0000",
                volume_shares=999_999_999, source="OpenDataProvider", fetched_at=timezone.now(),
            )

    tpex = Instrument.objects.create(
        symbol="OTC1", name="櫃買排除", exchange=Instrument.Exchange.TPEX,
        asset_type=Instrument.AssetType.ORDINARY_STOCK,
    )
    DailyPrice.objects.create(
        instrument=tpex, trade_date=today, volume_shares=999_999_999,
        source="OpenDataProvider", fetched_at=timezone.now(),
    )
    etf = Instrument.objects.create(
        symbol="ETF1", name="ETF 排除", exchange=Instrument.Exchange.TWSE,
        asset_type=Instrument.AssetType.ETF,
    )
    DailyPrice.objects.create(
        instrument=etf, trade_date=today, volume_shares=999_999_999,
        source="OpenDataProvider", fetched_at=timezone.now(),
    )
    demo = Instrument.objects.create(
        symbol="DEMO", name="非官方來源排除", exchange=Instrument.Exchange.TWSE,
        asset_type=Instrument.AssetType.ORDINARY_STOCK,
    )
    DailyPrice.objects.create(
        instrument=demo, trade_date=today, volume_shares=999_999_999,
        source="FixtureIntradayProvider", fetched_at=timezone.now(),
    )

    with patch("market.views.refresh_if_needed", return_value=RefreshResult("disabled")):
        response = Client().get("/api/v1/intraday/hot/")
    body = response.json()
    assert response.status_code == 200
    assert body["rank_date"] == today.isoformat()
    assert body["ranking_basis"] == "volume_shares"
    assert body["source"] == "OpenDataProvider"
    assert [row["symbol"] for row in body["results"]] == ["H006", "H005", "H004", "H003", "H002"]
    assert all(row["exchange"] == "TWSE" for row in body["results"])


def test_intraday_hot_stocks_empty_result_stays_empty():
    from unittest.mock import patch

    from django.test import Client

    from market.services.market_data import RefreshResult

    with patch("market.views.refresh_if_needed", return_value=RefreshResult("disabled")):
        response = Client().get("/api/v1/intraday/hot/")
    assert response.status_code == 200
    assert response.json() == {
        "count": 0,
        "rank_date": None,
        "ranking_basis": "volume_shares",
        "source": "OpenDataProvider",
        "refresh_status": "disabled",
        "retry_after_seconds": None,
        "refresh_error_code": None,
        "results": [],
    }


def test_intraday_hot_stocks_reports_refresh_state_and_retry_after():
    from unittest.mock import patch

    from django.test import Client

    from market.services.market_data import RefreshResult

    result = RefreshResult("failed", "PROVIDER_ERROR", 1800)
    with patch("market.views.refresh_if_needed", return_value=result) as refresh:
        response = Client().get("/api/v1/intraday/hot/")

    refresh.assert_called_once()
    assert response.status_code == 200
    assert response.headers["Retry-After"] == "1800"
    assert response.json()["refresh_status"] == "failed"
    assert response.json()["retry_after_seconds"] == 1800
    assert response.json()["refresh_error_code"] == "PROVIDER_ERROR"


def _market_snapshot(fetched_at):
    from datetime import date
    from decimal import Decimal

    from market.providers.open_data import Company, DailyBar, MarketSnapshot

    return MarketSnapshot(
        trade_date=date(2026, 10, 8),
        companies=(Company("2330", "來源普通股"),),
        bars=(DailyBar(
            symbol="2330", open=Decimal("100.00"), high=Decimal("101.00"),
            low=Decimal("99.00"), close=Decimal("100.50"), volume_shares=123456,
        ),),
        fetched_at=fetched_at,
    )


class SnapshotProvider:
    name = "OpenDataProvider"
    data_mode = "after_hours"
    scope = "latest"

    def __init__(self, snapshot=None, error=None):
        self.snapshot = snapshot
        self.error = error
        self.calls = 0

    def fetch_snapshot(self, *, fetched_at=None):
        self.calls += 1
        if self.error:
            raise self.error
        return self.snapshot


def test_after_close_retries_stale_source_after_thirty_minutes_until_today_is_available():
    from dataclasses import replace
    from datetime import date, datetime, timedelta, timezone
    from unittest.mock import patch

    from market.models import DailyPrice
    from market.services.market_data import refresh_market_data

    at_1505 = datetime(2026, 10, 12, 7, 5, tzinfo=timezone.utc)
    at_1510 = at_1505 + timedelta(minutes=5)
    at_1536 = at_1505 + timedelta(minutes=31)
    at_1540 = at_1505 + timedelta(minutes=35)
    provider = SnapshotProvider(_market_snapshot(at_1505))

    with patch("market.services.market_data.timezone.now", return_value=at_1505):
        first = refresh_market_data(provider=provider, now=at_1505)
    assert first.status == "updated"
    assert DailyPrice.objects.get(source="OpenDataProvider").trade_date == date(2026, 10, 8)

    with patch("market.services.market_data.timezone.now", return_value=at_1510):
        blocked = refresh_market_data(provider=provider, now=at_1510)
    assert blocked.status == "cooldown"
    assert blocked.retry_after_seconds == 25 * 60
    assert provider.calls == 1

    provider.snapshot = replace(_market_snapshot(at_1536), trade_date=date(2026, 10, 12))
    with patch("market.services.market_data.timezone.now", return_value=at_1536):
        second = refresh_market_data(provider=provider, now=at_1536)
    assert second.status == "updated"
    assert provider.calls == 2
    assert DailyPrice.objects.order_by("trade_date").values_list("trade_date", flat=True).distinct().count() == 2

    with patch("market.services.market_data.timezone.now", return_value=at_1540):
        done = refresh_market_data(provider=provider, now=at_1540)
    assert done.status == "up_to_date"
    assert provider.calls == 2


def test_market_snapshot_upsert_is_idempotent_and_quote_never_falls_back_to_demo():
    from datetime import datetime, timedelta, timezone
    from unittest.mock import patch

    from django.test import Client
    from market.models import DailyPrice, Instrument, QuoteCache
    from market.services.market_data import refresh_market_data

    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    provider = SnapshotProvider(_market_snapshot(now))
    with patch("market.services.market_data.timezone.now", return_value=now):
        result = refresh_market_data(provider=provider, now=now, allow_before_close=True)
    assert result.status == "updated"
    assert provider.calls == 1
    instrument = Instrument.objects.get(symbol="2330", exchange="TWSE")
    assert instrument.name == "來源普通股" and instrument.asset_type == "ordinary_stock"
    daily = DailyPrice.objects.get(instrument=instrument, source="OpenDataProvider")
    assert daily.trade_date.isoformat() == "2026-10-08"
    assert daily.volume_shares == 123456
    assert QuoteCache.objects.get(instrument=instrument, source="OpenDataProvider").price == 100.5

    retry_at = now + timedelta(minutes=31)
    with patch("market.services.market_data.timezone.now", return_value=retry_at):
        result = refresh_market_data(provider=provider, now=retry_at, allow_before_close=True)
    assert result.status == "updated"
    assert provider.calls == 2
    assert DailyPrice.objects.filter(instrument=instrument, trade_date=daily.trade_date).count() == 1

    QuoteCache.objects.create(
        instrument=instrument, source="DemoProvider", data_mode="demo", price="600.0000",
        fetched_at=now, status="ok",
    )
    response = Client().get("/api/v1/quotes/2330/")
    assert response.status_code == 200
    assert response.json()["source"] == "OpenDataProvider"
    assert response.json()["data_mode"] == "after_hours"
    assert response.json()["trade_date"] == "2026-10-08"
    assert response.json()["last_trade_at"] is None
    assert response.json()["provider_asof"] is None


@pytest.mark.parametrize("error_code,retry_after,expected_cooldown", [
    ("UPSTREAM_TIMEOUT", None, 1800),
    ("UPSTREAM_RATE_LIMITED", 120, 1800),
    ("UPSTREAM_RATE_LIMITED", 90 * 24 * 60 * 60, 90 * 24 * 60 * 60),
    ("UPSTREAM_RATE_LIMITED", 10**21, 1800),
    ("UPSTREAM_RATE_LIMITED", float("inf"), 1800),
    ("UPSTREAM_RATE_LIMITED", float("nan"), 1800),
    ("SOURCE_FORMAT_CHANGED", None, 1800),
    ("EMPTY_MARKET_DATA", None, 1800),
])
def test_failed_refresh_retains_last_good_quote_and_obeys_cooldown(error_code, retry_after, expected_cooldown):
    from datetime import datetime, date, timedelta, timezone

    from django.test import Client
    from market.models import DailyPrice, Instrument, QuoteCache, RefreshState
    from market.providers.open_data import ProviderFailure
    from market.services.market_data import refresh_market_data

    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    instrument = Instrument.objects.create(
        symbol="2330", name="原名稱", exchange="TWSE", asset_type="ordinary_stock"
    )
    cache = QuoteCache.objects.create(
        instrument=instrument, source="OpenDataProvider", data_mode="after_hours", price="99.0000",
        trade_date=date(2026, 10, 7), fetched_at=now, status="ok",
    )
    daily = DailyPrice.objects.create(
        instrument=instrument, trade_date=date(2026, 10, 7), open="98.0000", close="98.0000",
        volume_shares=100, source="OpenDataProvider", fetched_at=now,
    )
    provider = SnapshotProvider(error=ProviderFailure(error_code, retry_after))
    result = refresh_market_data(provider=provider, now=now, allow_before_close=True)
    assert result.status == "failed" and result.error_code == error_code
    cache.refresh_from_db()
    assert cache.price == 99 and cache.trade_date.isoformat() == "2026-10-07"
    assert cache.status == QuoteCache.Status.UPDATE_FAILED
    assert cache.last_error_code == error_code
    daily.refresh_from_db()
    assert daily.trade_date == date(2026, 10, 7) and daily.close == 98 and daily.fetched_at == now
    state = RefreshState.objects.get(provider="OpenDataProvider", scope="latest")
    assert (state.next_retry_at - now).total_seconds() == expected_cooldown

    response = Client().get("/api/v1/quotes/2330/")
    assert response.status_code == 200
    assert response.json()["price"] == "99.00"
    assert response.json()["service_status"] == "update_failed"
    assert response.json()["last_error_code"] == error_code

    blocked = refresh_market_data(
        provider=provider, now=now + timedelta(minutes=5), allow_before_close=True
    )
    assert blocked.status == "cooldown"
    assert provider.calls == 1


@pytest.mark.parametrize("retry_header", [
    "1000000000000000000000", "NaN", "Infinity", "not-a-date", "0" * 65,
])
def test_unrepresentable_retry_after_releases_lease_and_retains_last_good_rows(retry_header):
    from datetime import date, datetime, timezone
    from email.message import Message
    from urllib.error import HTTPError

    from market.models import DailyPrice, Instrument, QuoteCache, RefreshState
    from market.providers.open_data import OpenDataProvider
    from market.services.market_data import refresh_market_data

    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    instrument = Instrument.objects.create(
        symbol="2330", name="原名稱", exchange="TWSE", asset_type="ordinary_stock"
    )
    cache = QuoteCache.objects.create(
        instrument=instrument, source="OpenDataProvider", data_mode="after_hours",
        price="99.0000", trade_date=date(2026, 10, 8), fetched_at=now, status="ok",
    )
    daily = DailyPrice.objects.create(
        instrument=instrument, trade_date=date(2026, 10, 8), open="98.0000", close="99.0000",
        volume_shares=123, source="OpenDataProvider", fetched_at=now,
    )
    headers = Message()
    headers["Retry-After"] = retry_header

    def opener(request, timeout):
        raise HTTPError(request.full_url, 429, "rate limited", headers, None)

    provider = OpenDataProvider(opener=opener, sleeper=lambda _delay: None, jitter=lambda: 0)
    result = refresh_market_data(provider=provider, now=now, allow_before_close=True)
    assert result.status == "failed" and result.error_code == "UPSTREAM_RATE_LIMITED"
    assert result.retry_after_seconds == 1800

    state = RefreshState.objects.get(provider="OpenDataProvider", scope="latest")
    assert state.lease_token is None and state.lease_until is None
    assert (state.next_retry_at - now).total_seconds() == 1800
    assert state.last_error_code == "UPSTREAM_RATE_LIMITED"
    cache.refresh_from_db()
    daily.refresh_from_db()
    assert (cache.price, cache.trade_date, cache.fetched_at) == (99, date(2026, 10, 8), now)
    assert cache.status == QuoteCache.Status.UPDATE_FAILED
    assert (daily.close, daily.trade_date, daily.fetched_at) == (99, date(2026, 10, 8), now)


def test_malformed_market_csv_preserves_existing_daily_price_and_quote():
    import csv
    from datetime import date, datetime, timezone
    from io import StringIO
    from pathlib import Path

    from market.models import DailyPrice, Instrument, QuoteCache, RefreshState
    from market.providers.open_data import OpenDataProvider
    from market.services.market_data import refresh_market_data

    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    instrument = Instrument.objects.create(
        symbol="0123", name="原名稱", exchange="TWSE", asset_type="ordinary_stock"
    )
    cache = QuoteCache.objects.create(
        instrument=instrument, source="OpenDataProvider", data_mode="after_hours",
        price="99.0000", trade_date=date(2026, 10, 7), fetched_at=now, status="ok",
    )
    daily = DailyPrice.objects.create(
        instrument=instrument, trade_date=date(2026, 10, 7), open="98.0000", close="99.0000",
        volume_shares=123, source="OpenDataProvider", fetched_at=now,
    )

    fixture_dir = Path(__file__).parent / "fixtures"
    company_csv = (fixture_dir / "twse_company_master.csv").read_bytes()
    market_rows = list(csv.reader(StringIO((fixture_dir / "twse_daily_market.csv").read_text(encoding="utf-8"))))
    market_rows[2] = market_rows[2][:3]
    stream = StringIO()
    csv.writer(stream).writerows(market_rows)
    broken_market_csv = stream.getvalue().encode("utf-8")

    class Response:
        status = 200

        def __init__(self, body, headers=None):
            self.body = body
            self.headers = headers or {}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return self.body

    def opener(request, timeout):
        if request.full_url == OpenDataProvider.company_url:
            return Response(company_csv)
        return Response(
            broken_market_csv,
            {"Content-Disposition": 'attachment; filename="STOCK_DAY_ALL_20261008.csv"'},
        )

    provider = OpenDataProvider(opener=opener, sleeper=lambda _delay: None, jitter=lambda: 0)
    result = refresh_market_data(provider=provider, now=now, allow_before_close=True)
    assert result.status == "failed" and result.error_code == "SOURCE_FORMAT_CHANGED"
    cache.refresh_from_db()
    daily.refresh_from_db()
    assert (cache.price, cache.trade_date, cache.fetched_at) == (99, date(2026, 10, 7), now)
    assert cache.status == QuoteCache.Status.UPDATE_FAILED
    assert (daily.close, daily.trade_date, daily.fetched_at) == (99, date(2026, 10, 7), now)
    state = RefreshState.objects.get(provider="OpenDataProvider", scope="latest")
    assert state.lease_token is None and state.lease_until is None


def test_expired_lease_cannot_commit_after_a_new_worker_claims_it():
    from datetime import timedelta
    from django.utils import timezone

    from market.models import DailyPrice, RefreshState
    from market.services.market_data import _apply_snapshot, _claim_lease

    now = timezone.now()
    provider = SnapshotProvider(_market_snapshot(now))
    state, first_token, status, *_ = _claim_lease(provider, now, allow_before_close=True)
    assert status == "claimed"
    RefreshState.objects.filter(pk=state.pk).update(lease_until=now - timedelta(seconds=1))
    _state, second_token, status, *_ = _claim_lease(
        provider, now + timedelta(seconds=1), allow_before_close=True
    )
    assert status == "claimed" and second_token != first_token
    snapshot = _market_snapshot(now)
    assert _apply_snapshot(provider, first_token, snapshot, now + timedelta(seconds=1)) is False
    assert DailyPrice.objects.count() == 0
    assert _apply_snapshot(provider, second_token, snapshot, now + timedelta(seconds=1)) is True
    assert DailyPrice.objects.count() == 1


def test_concurrent_refresh_requests_share_one_mysql_lease_and_fetch():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Lock

    from django.db import connections
    from django.utils import timezone
    from market.services.market_data import refresh_market_data

    now = timezone.now()
    started = Event()
    release = Event()
    count_lock = Lock()

    class SlowProvider(SnapshotProvider):
        def __init__(self):
            super().__init__(_market_snapshot(now))
            self.atomic_during_fetch = []

        def fetch_snapshot(self, *, fetched_at=None):
            with count_lock:
                self.calls += 1
            self.atomic_during_fetch.append(connections["default"].in_atomic_block)
            started.set()
            release.wait(timeout=5)
            return self.snapshot

    provider = SlowProvider()
    with ThreadPoolExecutor(max_workers=10) as pool:
        first = pool.submit(
            refresh_market_data, provider=provider, now=now, allow_before_close=True
        )
        assert started.wait(timeout=5)
        others = [pool.submit(
            refresh_market_data, provider=provider, now=now, allow_before_close=True
        ) for _ in range(9)]
        other_results = [future.result(timeout=5) for future in others]
        release.set()
        first_result = first.result(timeout=10)
    assert first_result.status == "updated"
    assert all(result.status == "busy" for result in other_results)
    assert provider.calls == 1
    assert provider.atomic_during_fetch == [False]


def _intraday_quote(symbol, *, asof, price, trade_at=None, is_close=False, is_trial=False, delayed=False):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from market.providers.intraday import IntradayQuote

    trade_at = asof if price is not None and trade_at is None else trade_at
    return IntradayQuote(
        symbol=symbol,
        provider_date=asof.astimezone(ZoneInfo("Asia/Taipei")).date(),
        last_trade_price=price,
        last_trade_at=trade_at,
        provider_asof=asof.astimezone(timezone.utc),
        is_trial=is_trial,
        is_open=not is_close,
        is_close=is_close,
        is_delayed_close=delayed,
    )


class _FakeIntradayProvider:
    name = "FugleRestProvider"
    data_mode = "realtime"

    def __init__(self, response):
        self.response = response
        self.calls = 0

    def fetch_quote(self, symbol):
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return self.response(symbol) if callable(self.response) else self.response


def _ordinary_instrument(symbol):
    from market.models import Instrument

    return Instrument.objects.create(
        symbol=symbol, name=f"P6 測試 {symbol}", exchange="TWSE", asset_type="ordinary_stock"
    )


def test_intraday_refresh_uses_mysql_shared_cache_and_ttl():
    from decimal import Decimal

    from django.utils import timezone
    from market.models import IntradayQuoteCache, ProviderControl, ProviderSymbolUse
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    provider = _FakeIntradayProvider(lambda symbol: _intraday_quote(
        symbol, asof=now, price=Decimal("123.45"),
    ))
    instrument = _ordinary_instrument("P601")

    first = get_intraday_quote(instrument, provider=provider, now=now)
    second = get_intraday_quote(instrument, provider=provider, now=timezone.now())

    assert first.status == "updated"
    assert first.cache.last_trade_price == Decimal("123.4500")
    assert first.cache.data_mode == "realtime"
    assert second.status == "cached"
    assert provider.calls == 1
    assert IntradayQuoteCache.objects.filter(instrument=instrument).count() == 1
    assert ProviderSymbolUse.objects.filter(provider=provider.name, symbol=instrument.symbol).count() == 1
    assert ProviderControl.objects.get(provider=provider.name).requests_in_window == 1


def test_no_trade_keeps_last_actual_trade_and_does_not_use_trial_or_previous_close():
    from datetime import timedelta
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from django.test import override_settings
    from django.utils import timezone
    from market.models import IntradayQuoteCache
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    later = now + timedelta(seconds=30)
    provider = _FakeIntradayProvider([
        _intraday_quote("P602", asof=now, price=Decimal("123.45")),
        _intraday_quote("P602", asof=later, price=None, is_trial=True, is_close=True),
    ])
    provider.fetch_quote = lambda symbol: provider._next(symbol)
    responses = iter(provider.response)
    provider._next = lambda symbol: next(responses)
    instrument = _ordinary_instrument("P602")

    # Keep the cache expiry deterministic when this test runs after the market close.
    with override_settings(INTRADAY_AFTER_CLOSE_RETRY_SECONDS=5):
        first = get_intraday_quote(instrument, provider=provider, now=now)
        second = get_intraday_quote(instrument, provider=provider, now=later)
    cached = IntradayQuoteCache.objects.get(instrument=instrument)

    assert first.status == "updated"
    assert second.status == "no_trade"
    assert cached.status == IntradayQuoteCache.Status.NO_TRADE
    assert cached.last_trade_price == Decimal("123.4500")
    assert cached.trade_date == timezone.localtime(now, ZoneInfo("Asia/Taipei")).date()
    assert cached.is_trial is True and cached.is_close is True


def test_provider_failure_retains_last_good_and_applies_shared_backoff():
    from datetime import timedelta
    from decimal import Decimal

    from django.utils import timezone
    from market.models import IntradayQuoteCache, ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    provider = _FakeIntradayProvider(lambda symbol: _intraday_quote(
        symbol, asof=now, price=Decimal("98.76"),
    ))
    instrument = _ordinary_instrument("P603")
    provider.response = IntradayProviderError("UPSTREAM_RATE_LIMITED", 120)
    from django.test import override_settings

    with override_settings(INTRADAY_AFTER_CLOSE_RETRY_SECONDS=5), pytest.MonkeyPatch.context() as patcher:
        provider.response = lambda symbol: _intraday_quote(
            symbol, asof=now, price=Decimal("98.76"),
        )
        get_intraday_quote(instrument, provider=provider, now=now)
        provider.response = IntradayProviderError("UPSTREAM_RATE_LIMITED", 120)
        patcher.setattr("market.services.intraday.timezone.now", lambda: now + timedelta(seconds=30))
        failed = get_intraday_quote(instrument, provider=provider, now=now + timedelta(seconds=30))
        cooldown = get_intraday_quote(instrument, provider=provider, now=now + timedelta(seconds=60))
    cached = IntradayQuoteCache.objects.get(instrument=instrument)

    assert failed.status == "failed" and failed.error_code == "UPSTREAM_RATE_LIMITED"
    assert failed.cache.status == IntradayQuoteCache.Status.UPDATE_FAILED
    assert cached.last_trade_price == Decimal("98.7600")
    assert cooldown.status == "provider_cooldown"
    assert cooldown.retry_after_seconds == 90
    assert ProviderControl.objects.get(provider=provider.name).last_error_code == "UPSTREAM_RATE_LIMITED"
    assert provider.calls == 2


def test_older_provider_asof_or_trade_never_replaces_newer_mysql_cache():
    from datetime import timedelta
    from decimal import Decimal

    from django.utils import timezone
    from market.models import IntradayQuoteCache
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    instrument = _ordinary_instrument("P604")
    IntradayQuoteCache.objects.create(
        instrument=instrument,
        source="FugleRestProvider",
        data_mode="realtime",
        provider_date=now.date(),
        trade_date=now.date(),
        last_trade_price=Decimal("777.00"),
        last_trade_at=now,
        provider_asof=now,
        fetched_at=now - timedelta(seconds=30),
        expires_at=now - timedelta(seconds=15),
        last_attempt_at=now - timedelta(seconds=30),
        status="ok",
    )
    provider = _FakeIntradayProvider(lambda symbol: _intraday_quote(
        symbol, asof=now - timedelta(seconds=5), price=Decimal("100.00"),
        trade_at=now - timedelta(seconds=5),
    ))

    result = get_intraday_quote(instrument, provider=provider, now=now)
    cached = IntradayQuoteCache.objects.get(instrument=instrument)

    assert result.status == "stale_response"
    assert cached.last_trade_price == Decimal("777.00")
    assert cached.provider_asof == now


def test_rest_active_symbol_limit_is_independent_of_five_stock_watchlist():
    from decimal import Decimal

    from django.test import override_settings
    from django.utils import timezone
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    provider = _FakeIntradayProvider(lambda symbol: _intraday_quote(
        symbol, asof=now, price=Decimal("10.00"),
    ))
    with override_settings(
        INTRADAY_MAX_ACTIVE_SYMBOLS=6,
        INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0,
        INTRADAY_MAX_REQUESTS_PER_MINUTE=60,
    ):
        results = [get_intraday_quote(_ordinary_instrument(f"P61{i}"), provider=provider, now=now) for i in range(7)]

    assert [result.status for result in results[:6]] == ["updated"] * 6
    assert results[6].status == "active_symbol_limit"
    assert provider.calls == 6


def test_after_close_retries_delayed_response_until_same_day_final_is_confirmed():
    from datetime import datetime, timedelta, timezone as datetime_timezone
    from decimal import Decimal

    from django.test import override_settings
    from market.services.intraday import _cache_for
    from market.services.intraday import get_intraday_quote

    now = datetime(2026, 10, 13, 5, 31, tzinfo=datetime_timezone.utc)
    instrument = _ordinary_instrument("P605")
    quotes = iter([
        _intraday_quote("P605", asof=now, price=Decimal("101.25"), is_close=False, delayed=True),
        _intraday_quote("P605", asof=now + timedelta(seconds=31), price=Decimal("101.50"), is_close=True),
    ])
    provider = _FakeIntradayProvider(lambda symbol: next(quotes))
    clock = [now + timedelta(seconds=1)]
    with override_settings(
        INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0,
        INTRADAY_AFTER_CLOSE_RETRY_SECONDS=30,
    ):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: clock[0])
            initial_cache = _cache_for(instrument, provider)
            assert initial_cache.last_attempt_at is None
            first = get_intraday_quote(instrument, provider=provider, now=now)
            second_now = now + timedelta(seconds=31)
            clock[0] = second_now + timedelta(seconds=1)
            second = get_intraday_quote(instrument, provider=provider, now=second_now)
            third = get_intraday_quote(instrument, provider=provider, now=second_now + timedelta(seconds=10))

    assert first.status == "updated"
    assert first.cache.is_delayed_close is True
    assert second.status == "updated"
    assert second.cache.is_close is True and second.cache.is_delayed_close is False
    assert third.status == "cached"
    assert provider.calls == 2


def test_after_close_timeout_retries_after_shared_cooldown():
    from datetime import datetime, timedelta, timezone as datetime_timezone
    from decimal import Decimal

    from django.test import override_settings
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import get_intraday_quote

    now = datetime(2026, 10, 13, 5, 31, tzinfo=datetime_timezone.utc)
    instrument = _ordinary_instrument("P609")
    final = _intraday_quote(
        "P609", asof=now + timedelta(seconds=31), price=Decimal("101.50"), is_close=True,
    )
    responses = iter([IntradayProviderError("UPSTREAM_TIMEOUT", 30), final])
    def fetch_response(symbol):
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    provider = _FakeIntradayProvider(fetch_response)
    clock = [now + timedelta(seconds=1)]
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: clock[0])
            failed = get_intraday_quote(instrument, provider=provider, now=now)
            retry_now = now + timedelta(seconds=31)
            clock[0] = retry_now + timedelta(seconds=1)
            retried = get_intraday_quote(instrument, provider=provider, now=retry_now)

    assert failed.status == "failed" and failed.error_code == "UPSTREAM_TIMEOUT"
    assert retried.status == "updated" and retried.cache.is_close is True
    assert provider.calls == 2


@pytest.mark.parametrize("day,held_at,opening", [
    (13, [(13, 16, 0), (14, 0, 59)], (14, 1, 0)),
    (16, [(16, 16, 0), (17, 16, 0), (19, 0, 59)], (19, 1, 0)),
])
def test_final_close_skips_midnight_weekend_until_next_opening(day, held_at, opening):
    from datetime import datetime, timezone as utc
    from decimal import Decimal
    from django.test import override_settings
    from market.models import ProviderControl
    from market.services.intraday import _claim_request, get_intraday_quote

    at = datetime(2026, 10, day, 6, tzinfo=utc.utc)
    opens = datetime(2026, 10, *opening, tzinfo=utc.utc)
    instrument = _ordinary_instrument("NCL01")
    responses = iter([
        _intraday_quote("NCL01", asof=at, price=Decimal("126.00"), is_close=True),
        _intraday_quote("NCL01", asof=opens, price=Decimal("127.00")),
    ])
    provider = _FakeIntradayProvider(lambda symbol: next(responses))
    clock = [at]
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: clock[0])
            first = get_intraday_quote(instrument, provider=provider, now=at)
            original = (first.cache.trade_date, first.cache.provider_date, first.cache.fetched_at, first.cache.last_attempt_at)
            control = ProviderControl.objects.get(provider=provider.name)
            for held in held_at:
                clock[0] = datetime(2026, 10, *held, tzinfo=utc.utc)
                cached = get_intraday_quote(instrument, provider=provider, now=clock[0])
                assert cached.status == "cached" and provider.calls == 1
                assert (cached.cache.trade_date, cached.cache.provider_date, cached.cache.fetched_at, cached.cache.last_attempt_at) == original
                token, _, status, _ = _claim_request(instrument, provider, cached.cache, clock[0])
                assert token is None and status == "market_closed"
                latest = ProviderControl.objects.get(provider=provider.name)
                assert (latest.requests_in_window, latest.next_request_at) == (control.requests_in_window, control.next_request_at)
            clock[0] = opens
            refreshed = get_intraday_quote(instrument, provider=provider, now=opens)
    assert refreshed.status == "updated" and provider.calls == 2
    assert refreshed.cache.trade_date == refreshed.cache.provider_date == opens.date()


def test_success_for_an_inflight_symbol_preserves_newer_global_backoff():
    from datetime import datetime, timedelta, timezone as datetime_timezone
    from decimal import Decimal

    from django.test import override_settings
    from django.utils import timezone
    from market.models import ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import (
        _cache_for, _claim_request, _apply_quote, _release_failure, get_intraday_quote,
    )

    attempted_a = datetime(2026, 10, 13, 5, 0, tzinfo=datetime_timezone.utc)
    attempted_b = attempted_a + timedelta(seconds=3)
    instrument_a = _ordinary_instrument("P610")
    instrument_b = _ordinary_instrument("P611")
    instrument_c = _ordinary_instrument("P612")
    provider = _FakeIntradayProvider(None)
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        cache_a = _cache_for(instrument_a, provider)
        cache_b = _cache_for(instrument_b, provider)
        token_a, cache_a, status_a, _ = _claim_request(instrument_a, provider, cache_a, attempted_a)
        token_b, cache_b, status_b, _ = _claim_request(instrument_b, provider, cache_b, attempted_b)
        assert status_a == status_b == "claimed"
        assert _release_failure(
            instrument_b, provider, cache_b, token_b, attempted_b,
            IntradayProviderError("UPSTREAM_RATE_LIMITED", 600), failure_at=attempted_b,
        )
        quote = _intraday_quote("P610", asof=attempted_a, price=Decimal("88.00"))
        assert _apply_quote(
            instrument_a, provider, cache_a, token_a, quote,
            attempted_a, attempted_a + timedelta(seconds=10),
        )
        clock = attempted_a + timedelta(seconds=11)
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: clock)
            third = get_intraday_quote(instrument_c, provider=provider, now=clock)

    control = ProviderControl.objects.get(provider=provider.name)
    assert control.backoff_until == attempted_b + timedelta(seconds=600)
    assert third.status == "provider_cooldown"
    assert third.retry_after_seconds == 592


@pytest.mark.parametrize("first_seconds,second_seconds", [(600, 30), (30, 600)])
def test_inflight_failures_preserve_longest_global_backoff(first_seconds, second_seconds):
    from datetime import datetime, timedelta, timezone as datetime_timezone

    from django.test import override_settings
    from market.models import ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import _cache_for, _claim_request, _release_failure

    started_a = datetime(2026, 10, 13, 5, 0, tzinfo=datetime_timezone.utc)
    started_b = started_a + timedelta(seconds=1)
    failed_a = started_a + timedelta(seconds=5)
    failed_b = started_a + timedelta(seconds=10)
    instrument_a = _ordinary_instrument("P613")
    instrument_b = _ordinary_instrument("P614")
    instrument_c = _ordinary_instrument("P615")
    provider = _FakeIntradayProvider(None)
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        cache_a = _cache_for(instrument_a, provider)
        cache_b = _cache_for(instrument_b, provider)
        cache_c = _cache_for(instrument_c, provider)
        token_a, cache_a, status_a, _ = _claim_request(instrument_a, provider, cache_a, started_a)
        token_b, cache_b, status_b, _ = _claim_request(instrument_b, provider, cache_b, started_b)
        assert status_a == status_b == "claimed"
        assert _release_failure(
            instrument_a, provider, cache_a, token_a, started_a,
            IntradayProviderError("UPSTREAM_RATE_LIMITED", first_seconds), failure_at=failed_a,
        )
        deadline_a = failed_a + timedelta(seconds=first_seconds)
        assert _release_failure(
            instrument_b, provider, cache_b, token_b, started_b,
            IntradayProviderError("UPSTREAM_TIMEOUT", second_seconds), failure_at=failed_b,
        )
        deadline_b = failed_b + timedelta(seconds=second_seconds)
        expected = max(deadline_a, deadline_b)
        control = ProviderControl.objects.get(provider=provider.name)
        assert control.backoff_until == expected
        _, _, status_c, retry_c = _claim_request(
            instrument_c, provider, cache_c, started_a + timedelta(seconds=40),
        )

    assert status_c == "provider_cooldown"
    assert retry_c == int((expected - (started_a + timedelta(seconds=40))).total_seconds())


def test_relative_retry_after_cooldown_starts_when_failure_is_received():
    from datetime import datetime, timedelta, timezone as datetime_timezone

    from django.test import override_settings
    from market.models import IntradayQuoteCache, ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import get_intraday_quote

    attempted_at = datetime(2026, 10, 13, 5, 0, tzinfo=datetime_timezone.utc)
    received_at = attempted_at + timedelta(seconds=10)
    instrument = _ordinary_instrument("P616")
    provider = _FakeIntradayProvider(IntradayProviderError("UPSTREAM_RATE_LIMITED", 600))
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: received_at)
            result = get_intraday_quote(instrument, provider=provider, now=attempted_at)

    cache = result.cache
    control = ProviderControl.objects.get(provider=provider.name)
    assert result.status == "failed" and result.retry_after_seconds == 600
    assert cache.last_attempt_at == attempted_at
    assert cache.status == IntradayQuoteCache.Status.UNAVAILABLE
    assert control.backoff_until == received_at + timedelta(seconds=600)


def test_http_date_retry_after_keeps_absolute_deadline_after_delayed_response():
    from datetime import datetime, timedelta, timezone as datetime_timezone

    from django.test import override_settings
    from market.models import ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import get_intraday_quote

    attempted_at = datetime(2026, 10, 13, 5, 0, tzinfo=datetime_timezone.utc)
    received_at = attempted_at + timedelta(seconds=10)
    retry_at = received_at + timedelta(seconds=600)
    instrument = _ordinary_instrument("P617")
    provider = _FakeIntradayProvider(IntradayProviderError(
        "UPSTREAM_RATE_LIMITED", 600, retry_after_at=retry_at,
    ))
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: received_at)
            result = get_intraday_quote(instrument, provider=provider, now=attempted_at)

    assert result.status == "failed"
    assert ProviderControl.objects.get(provider=provider.name).backoff_until == retry_at


@pytest.mark.parametrize("retry_seconds", [90 * 24 * 60 * 60, 10**30])
def test_service_keeps_long_backoff_and_caps_only_at_datetime_boundary(retry_seconds):
    from datetime import datetime, timedelta, timezone as datetime_timezone

    from django.test import override_settings
    from django.utils import timezone
    from market.models import ProviderControl
    from market.providers.intraday import IntradayProviderError
    from market.services.intraday import get_intraday_quote

    now = datetime(2026, 10, 13, 5, 0, tzinfo=datetime_timezone.utc)
    instrument = _ordinary_instrument(f"P62{retry_seconds % 10}")
    provider = _FakeIntradayProvider(IntradayProviderError("UPSTREAM_RATE_LIMITED", retry_seconds))
    max_delta = datetime.max.replace(tzinfo=datetime_timezone.utc) - now
    max_seconds = max_delta.days * 86_400 + max_delta.seconds
    expected = now + timedelta(seconds=min(retry_seconds, max_seconds))
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=0):
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setattr("market.services.intraday.timezone.now", lambda: now)
            failed = get_intraday_quote(instrument, provider=provider, now=now)

    assert failed.status == "failed"
    assert ProviderControl.objects.get(provider=provider.name).backoff_until == expected


def test_fixture_api_is_marked_demo_and_disabled_fugle_does_not_call_network():
    from django.test import Client, override_settings

    instrument = _ordinary_instrument("P606")
    client = Client()
    with override_settings(INTRADAY_QUOTE_MODE="fixture", DEBUG=True, INTRADAY_FIXTURE_TEST_MODE=True):
        response = client.get(f"/api/v1/intraday/quotes/{instrument.symbol}/")
    assert response.status_code == 200
    assert response.json()["data_mode"] == "demo"
    assert response.json()["source"] == "FixtureIntradayProvider"
    assert response.json()["price"] == "123.50"
    assert "fetched_at" in response.json() and "provider_asof" in response.json()

    with override_settings(INTRADAY_QUOTE_MODE="fugle", FUGLE_API_KEY="", DEBUG=True):
        missing_key = client.get(f"/api/v1/intraday/quotes/{instrument.symbol}/")
    assert missing_key.status_code == 503
    assert missing_key.json()["error"]["code"] == "API_KEY_NOT_CONFIGURED"


def test_public_fugle_mode_requires_explicit_authorization():
    from django.test import Client, override_settings

    instrument = _ordinary_instrument("P607")
    with override_settings(
        INTRADAY_QUOTE_MODE="fugle",
        FUGLE_API_KEY="fixture-only-never-sent",
        INTRADAY_PUBLIC_REALTIME_AUTHORIZED=False,
        DEBUG=False,
    ):
        response = Client().get(f"/api/v1/intraday/quotes/{instrument.symbol}/")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "PUBLIC_DISPLAY_NOT_AUTHORIZED"


def test_concurrent_intraday_requests_share_one_mysql_lease_and_fetch():
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal
    from threading import Event

    from django.db import close_old_connections
    from django.utils import timezone
    from market.services.intraday import get_intraday_quote

    now = timezone.now()
    started = Event()
    release = Event()

    class SlowProvider(_FakeIntradayProvider):
        def fetch_quote(self, symbol):
            self.calls += 1
            started.set()
            assert release.wait(timeout=5)
            return _intraday_quote(symbol, asof=now, price=Decimal("55.00"))

    provider = SlowProvider(None)
    instrument = _ordinary_instrument("P608")

    def request_quote():
        close_old_connections()
        try:
            return get_intraday_quote(instrument, provider=provider, now=now)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(request_quote)
        assert started.wait(timeout=5)
        second = pool.submit(request_quote)
        second_result = second.result(timeout=5)
        release.set()
        first_result = first.result(timeout=10)

    assert first_result.status == "updated"
    assert second_result.status == "busy"
    assert provider.calls == 1


def _history_candle(trade_date, close="123.50"):
    from decimal import Decimal

    from market.providers.historical import DailyCandle

    price = Decimal(close)
    return DailyCandle(
        trade_date=trade_date,
        open=price,
        high=price,
        low=price,
        close=price,
        volume_shares=123_456,
    )


def test_fugle_history_endpoint_caches_real_provider_series_and_reuses_it(monkeypatch):
    from django.test import Client, override_settings
    from django.utils import timezone

    from market.models import HistoricalSeriesCache, Instrument, ProviderControl
    from market.providers.historical import FugleHistoricalProvider

    instrument = Instrument.objects.create(
        symbol="HST1", name="歷史測試", exchange="TWSE", asset_type="ordinary_stock",
    )
    calls = []

    def fake_fetch(provider, symbol, from_date, to_date):
        calls.append((symbol, from_date, to_date))
        return [_history_candle(to_date)]

    monkeypatch.setattr(FugleHistoricalProvider, "fetch_daily_candles", fake_fetch)
    with override_settings(INTRADAY_QUOTE_MODE="fugle", FUGLE_API_KEY="test-key", DEBUG=True):
        first = Client().get("/api/v1/history/HST1/?limit=60")
        second = Client().get("/api/v1/history/HST1/?limit=60")

    assert first.status_code == 200
    assert first.json()["source"] == "FugleHistoricalProvider"
    assert first.json()["data_mode"] == "historical"
    assert first.json()["status"] == HistoricalSeriesCache.Status.OK
    assert first.json()["refresh_status"] == "updated"
    assert first.json()["count"] == 1
    assert first.json()["available_count"] == 1
    assert first.json()["available_start_date"] == first.json()["start_date"]
    assert first.json()["available_end_date"] == first.json()["end_date"]
    assert first.json()["results"][0]["close"] == "123.50"
    assert second.json()["refresh_status"] == "cached"
    assert len(calls) == 1
    assert calls[0][0] == "HST1"
    assert (calls[0][2] - calls[0][1]).days == 364
    assert ProviderControl.objects.get(provider="FugleRestProvider").requests_in_window == 1


def test_fugle_history_failure_keeps_last_good_rows_and_reports_error(monkeypatch):
    from datetime import timedelta
    from django.test import Client, override_settings
    from django.utils import timezone

    from market.models import HistoricalSeriesCache, Instrument, ProviderControl
    from market.providers.historical import FugleHistoricalProvider
    from market.providers.intraday import IntradayProviderError

    instrument = Instrument.objects.create(
        symbol="HST2", name="歷史保留測試", exchange="TWSE", asset_type="ordinary_stock",
    )
    monkeypatch.setattr(
        FugleHistoricalProvider,
        "fetch_daily_candles",
        lambda _provider, _symbol, _from_date, to_date: [_history_candle(to_date, "124.00")],
    )
    with override_settings(INTRADAY_QUOTE_MODE="fugle", FUGLE_API_KEY="test-key", DEBUG=True):
        initial = Client().get("/api/v1/history/HST2/?limit=60")
        series = HistoricalSeriesCache.objects.get(instrument=instrument)
        HistoricalSeriesCache.objects.filter(pk=series.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        ProviderControl.objects.filter(provider="FugleRestProvider").update(
            next_request_at=timezone.now() - timedelta(seconds=1), backoff_until=None,
        )

        def fail(_provider, _symbol, _from_date, _to_date):
            raise IntradayProviderError("UPSTREAM_TIMEOUT", 30)

        monkeypatch.setattr(FugleHistoricalProvider, "fetch_daily_candles", fail)
        failed = Client().get("/api/v1/history/HST2/?limit=60")
        cached = Client().get("/api/v1/history/HST2/?limit=60")

    assert initial.json()["count"] == 1
    assert failed.json()["count"] == 1
    assert failed.json()["status"] == HistoricalSeriesCache.Status.UPDATE_FAILED
    assert failed.json()["refresh_status"] == "failed"
    assert failed.json()["last_error_code"] == "UPSTREAM_TIMEOUT"
    assert failed.json()["available_count"] == 1
    assert failed.json()["available_start_date"] == initial.json()["available_start_date"]
    assert failed.json()["available_end_date"] == initial.json()["available_end_date"]
    assert cached.json()["count"] == 1
    assert cached.json()["results"][0]["close"] == "124.00"
    assert cached.json()["refresh_status"] == "cooldown"
    assert cached.json()["retry_after_seconds"] > 0


@pytest.mark.parametrize("start_second,expected_requests", [(10, 2), (59, 1)])
def test_history_and_quote_share_global_provider_spacing_and_minute_budget(start_second, expected_requests):
    from datetime import timedelta
    from decimal import Decimal
    from unittest.mock import patch

    from django.test import override_settings
    from django.utils import timezone
    from market.models import ProviderControl
    from market.services.historical import get_fugle_history
    from market.services.intraday import get_intraday_quote

    instrument = _ordinary_instrument("P606")
    # Exercise both one shared minute and an actual minute-boundary reset.
    now = timezone.now().replace(second=start_second, microsecond=0)

    class FakeHistoryProvider:
        name = "FugleHistoricalProvider"

        def fetch_daily_candles(self, symbol, from_date, to_date):
            assert symbol == instrument.symbol
            return [_history_candle(to_date)]

    quote_provider = _FakeIntradayProvider(lambda symbol: _intraday_quote(
        symbol, asof=now, price=Decimal("123.45"),
    ))
    clock = [now]
    with override_settings(INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=2), patch("django.utils.timezone.now", side_effect=lambda: clock[0]):
        history = get_fugle_history(instrument, provider=FakeHistoryProvider(), now=now)
        clock[0] = now + timedelta(seconds=1)
        early_quote = get_intraday_quote(
            instrument, provider=quote_provider, now=now + timedelta(seconds=1),
        )
        clock[0] = now + timedelta(seconds=2)
        allowed_quote = get_intraday_quote(
            instrument, provider=quote_provider, now=now + timedelta(seconds=2),
        )

    control = ProviderControl.objects.get(provider="FugleRestProvider")
    assert history.refresh_status == "updated"
    assert early_quote.status == "rate_limited"
    assert allowed_quote.status == "updated"
    assert quote_provider.calls == 1
    assert control.requests_in_window == expected_requests
