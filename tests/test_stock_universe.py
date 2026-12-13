"""Five-stock boundaries, without a live database, provider or trained model."""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import connections
from django.test import Client, RequestFactory, override_settings

from market import page_views
from market.models import DailyPrice, Instrument, StockEvaluation
from market.services.company_announcements import _announcement_key
from market.services.core_v2_npa import live_weights
from market.services.market_data import RefreshResult
from market.services.news_intelligence import (
    SCHEMA, chart_events, confirm_publications, connect, current_events, persist_event,
    prepare, research_snapshot,
)
from market.services.news_intelligence_relationships import disclosed_counterparties
from market.services.news_intelligence_sources import SOURCES
from market.services.stock_evaluations import cached_evaluation_payload
from market.services.stock_universe import DEFAULT_STOCK, FOCUS_STOCKS, stock_choices


NOW = datetime(2026, 12, 7, 2, 30, tzinfo=timezone.utc)


def shell_context(url):
    with patch("market.page_views.render", side_effect=lambda request, page, context: context):
        return page_views.home(RequestFactory().get(url))


def test_default_order_and_market_are_one_server_side_selection():
    options = stock_choices()
    assert [(s["symbol"], s["market"], s["name"]) for s in options] == [
        ("2330", "TWSE", "台積電"), ("2303", "TWSE", "聯電"), ("6770", "TWSE", "力積電"),
        ("2454", "TWSE", "聯發科"), ("3711", "TWSE", "日月光投控"),
    ]
    for stock in options:
        context = shell_context("/?symbol=" + stock["symbol"])
        assert context["stock_choices"] == options
        assert (context["selected_symbol"], context["selected_market"]) == (stock["symbol"], stock["market"])
    with override_settings(P6_STOCK_UNIVERSE=(DEFAULT_STOCK, ("6488", "TPEX", "環球晶"))):
        assert shell_context("/?symbol=6488")["selected_market"] == "TPEX"
        assert Client().get("/research/?symbol=6488", secure=True).status_code == 200


@pytest.mark.parametrize("query", [
    "symbol=2603&market=TWSE", "symbol=2303&market=TPEX", "symbol=2303&symbol=6770", "symbol=2454&market=",
])
def test_old_links_cannot_select_another_stock_or_market(query):
    context = shell_context("/?" + query)
    assert (context["selected_symbol"], context["selected_market"]) == ("2330", "TWSE")
    response = Client().get("/research/?" + query, secure=True)
    assert response.status_code == 400 and b"v3-status.js" not in response.content


@pytest.mark.parametrize("bad", [(), (DEFAULT_STOCK, ("2330", "TPEX", "X")),
                                  (DEFAULT_STOCK, ("../x", "TWSE", "X")), FOCUS_STOCKS * 2])
def test_invalid_selection_configuration_fails_closed(bad):
    with override_settings(P6_STOCK_UNIVERSE=bad), pytest.raises(ImproperlyConfigured):
        stock_choices()


def test_ranking_filters_before_latest_date_and_limit_never_falls_back(monkeypatch):
    # Use a private in-memory alias even when the application is configured for MySQL.
    alias = "isolated_stock_ranking"
    database = connections.configure_settings({"default": {
        "ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"
    }})["default"]
    monkeypatch.setitem(connections.databases, alias, database)
    db = connections[alias]
    try:
        with db.schema_editor() as schema:
            schema.create_model(Instrument)
            schema.create_model(DailyPrice)
        def add(symbol, market, volume, day=7):
            item = Instrument.objects.using(alias).create(symbol=symbol, exchange=market,
                name=symbol, asset_type=Instrument.AssetType.ORDINARY_STOCK)
            DailyPrice.objects.using(alias).create(instrument=item, volume_shares=volume, fetched_at=NOW,
                trade_date=date(2026, 12, day), source="OpenDataProvider")

        def ranking():
            return Client().get("/api/v1/intraday/hot/?scope=selected", secure=True).json()

        with patch("market.views.refresh_if_needed", return_value=RefreshResult("disabled")) as refresh, \
             patch("django.db.router.db_for_read", return_value=alias):
            assert ranking()["results"] == []
            add("2303", "TPEX", 90000, 8)
            for number in range(6):
                add(str(8000 + number), "TWSE", 5000 + number, 8)
            assert ranking()["rank_date"] is None
            add("2330", "TWSE", 100)
            add("2303", "TWSE", 200)
            add("6770", "TWSE", 999, 6)
            result = ranking()
            assert refresh.call_count == 3
            assert result["rank_date"] == "2026-12-07"
            assert [r["symbol"] for r in result["results"]] == ["2303", "2330"]
            assert all(r["exchange"] == "TWSE" for r in result["results"])
            assert Client().get("/api/v1/intraday/hot/?scope=bad", secure=True).status_code == 400
    finally:
        db.close()
        del connections[alias]


@pytest.mark.parametrize("url", ["/api/v1/quotes/2303/", "/api/v1/intraday/quotes/2303/"])
def test_quote_identity_infers_selection_market_and_rejects_duplicates(url):
    with patch("market.views.Instrument.objects.filter") as query:
        query.return_value.order_by.return_value.first.return_value = None
        assert Client().get(url, secure=True).status_code == 404
        assert query.call_args.kwargs["exchange"] == "TWSE"
        assert Client().get(url + "?market=TWSE&market=TPEX", secure=True).status_code == 400
        query.assert_called_once()


def test_unregistered_forecasts_never_relabel_ledger_or_2330_research(tmp_path):
    (tmp_path / "2303-validation-v1.json").write_text(json.dumps(
        {"symbol":"2303","market":"TWSE","model_sha256":"unregistered-private-model"}))
    with override_settings(PROBABILISTIC_CORE_ROOT=tmp_path), \
         patch("market.probabilistic_views.ForecastRegistry.list", side_effect=AssertionError("unscoped ledger")):
        for symbol in ("2303", "6770", "2454", "3711"):
            response = Client().get(f"/api/v4/forecasts/{symbol}/?market=TWSE", secure=True)
            body = response.json()
            assert body["capabilities"]["listed"] is True and body["status"] == "model_unavailable"
            assert body["capabilities"]["news_adjustment"] == "uncalibrated"
            assert body["forecasts"] == {"opening": None, "intraday": None} and body["history"] == []
            assert body["historical_validation"] is body["quality_chart"] is body["npa_research"] is None
            assert b"unregistered-private-model" not in response.content
        other = Client().get("/api/v4/forecasts/2330/?market=TPEX", secure=True).json()
        assert other["capabilities"]["opening"] == "outside_selection"


def test_absent_or_wrong_market_validation_is_not_an_active_model(tmp_path):
    with override_settings(PROBABILISTIC_CORE_ROOT=tmp_path):
        for metadata in (None, {"symbol":"2330"}, {"symbol":"2330","market":"TPEX"},
                         {"symbol":"2303","market":"TWSE"}):
            if metadata:
                (tmp_path / "2330-validation-v1.json").write_text(json.dumps(metadata))
            body = Client().get("/api/v4/forecasts/2330/?view=summary", secure=True).json()
            assert body["status"] == "model_unavailable" and body["capabilities"]["validation"] == "not_observed"


def test_official_revenue_is_scoped_and_one_response_serves_five_stocks():
    source = next(s for s in SOURCES if s.kind == "monthly_revenue")
    rows = [{"公司代號": symbol, "資料年月": "11511", "出表日期": "1151207",
             "營業收入-當月營收": str(1000 + i), "營業收入-去年同月增減(%)":"25"}
            for i, symbol in enumerate(["2330","2303","6770","2454","3711","2603"])]
    results = list(prepare(source, json.dumps(rows).encode(), NOW))
    assert len({item["event_id"] for item in results}) == 5
    assert [item["symbol"] for item in results] == [s for s, _, _ in FOCUS_STOCKS]
    assert [item["facts"]["revenue_thousand_twd"] for item in results] == [str(i) for i in range(1000,1005)]
    assert all(item["direction_score"] is None for item in results)
    assert list(disclosed_counterparties("TWSE","2454","與聯電簽署供貨協議")) == [("TWSE","2303","供貨")]
    assert not list(disclosed_counterparties("TWSE","2454","否認與聯電簽署供貨協議"))


def test_confirmed_events_do_not_borrow_calibration_or_another_issuer(tmp_path):
    path = tmp_path / "news.sqlite3"
    publish, seen = NOW - timedelta(minutes=8), NOW - timedelta(minutes=6)
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT INTO source_run(source,started_at,finished_at,status) VALUES(?,?,?,?)",
                       ("twse-announcements",publish.isoformat(),seen.isoformat(),"new_events"))
            for symbol in ("2303","2330"):
                persist_event(db,"twse-announcements",dict(
                    market="TWSE",symbol=symbol,event_id=_announcement_key("TWSE",symbol,publish),
                    title=symbol,published_at=publish.isoformat(),direction_score=.5,
                    claim_status="reported",evidence_strength="strong",research_eligible=True,
                    relation="direct",event_impact="material_operations"),seen,seen)
        assert live_weights(path,"TWSE","2303",NOW)["announcements"] is None
        confirm_publications(db,clock=lambda:NOW)
        event, = chart_events(db,path,"TWSE","2303",NOW)
        assert event["title"] == "2303" and event["reactions"] is None
        assert not chart_events(db,path,"TPEX","2303",NOW)
        weights = live_weights(path,"TWSE","2303",NOW)
        assert weights["coverage"] == "uncalibrated" and weights["announcements"] == 1
        assert weights["positive"] is weights["negative"] is None and weights["applied_to_core"] is False
        assert live_weights(path,"TWSE","2454",NOW)["announcements"] is None
        with db:
            db.execute("UPDATE event_revision SET payload=json_set(payload,'$.symbol','2330') WHERE symbol='2303'")
        assert not current_events(db,"TWSE","2303",as_of=NOW,limit=10)
        with pytest.raises(ValueError,match="Cross-instrument"):
            research_snapshot(path,"TWSE","2303",NOW,confirmed=True)


@override_settings(INTRADAY_READ_ONLY_CACHE=True)
def test_mislabelled_legacy_news_is_never_retagged():
    stock = Instrument(symbol="2303",exchange="TWSE",name="聯電")
    bad = StockEvaluation(instrument=stock,news_result={"symbol":"2330","market":"TWSE",
                          "overall_sentiment":"偏多","results":["wrong company"]})
    with patch("market.services.stock_evaluations.StockEvaluation.objects.filter") as state, \
         patch("market.services.stock_evaluations.CompanyProfile.objects.filter") as profiles:
        state.return_value.first.return_value = bad
        profiles.return_value.first.return_value = None
        payload = cached_evaluation_payload(stock)
    assert payload["results"] == [] and payload["evaluation"]["news"]["status"] == "unavailable"
    assert payload["overall_sentiment"] == "待評估"
