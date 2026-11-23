import json
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from django.db import DatabaseError
from django.http import JsonResponse
from django.test import Client, RequestFactory, override_settings
from unittest.mock import patch

from market.middleware import ApiPolicyMiddleware



def test_health_and_database_readiness_without_database():
    client = Client()
    assert client.get("/healthz").json() == {"status": "ok"}
    with patch("market.views.connection.cursor", side_effect=DatabaseError("offline")):
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_calculator_page_and_api_have_been_removed():
    client = Client()
    assert client.get("/calculation-guide/").status_code == 404
    response = client.post("/api/v1/calculate/", data="{}", content_type="application/json")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_search_empty_and_database_failures_are_controlled():
    client = Client()
    assert client.get("/api/v1/instruments/").json() == {"results": [], "count": 0}
    with patch("market.views.Instrument.objects.filter", side_effect=DatabaseError("offline")):
        response = client.get("/api/v1/instruments/?q=2330")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"

    response = client.get("/api/v1/instruments/?q=" + "x" * 51)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_QUERY"


def test_unknown_route_is_json_and_bad_symbol_is_rejected_before_db():
    client = Client()
    response = client.get("/api/v1/not-an-endpoint/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    response = client.get("/api/v1/quotes/!bad!/")
    assert response.status_code == 400


def test_unknown_quote_and_history_preserve_instrument_not_found():
    client = Client()
    for endpoint in ("quotes", "history"):
        with patch("market.views.Instrument.objects.filter") as query:
            query.return_value.order_by.return_value.first.return_value = None
            response = client.get(f"/api/v1/{endpoint}/9999/")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "INSTRUMENT_NOT_FOUND"
        assert response.json()["error"]["message"] == "找不到可用的普通股標的。"


def test_history_api_returns_real_ohlcv_as_decimal_strings_and_share_count_as_integer():
    instrument = SimpleNamespace(symbol="2330", exchange="TWSE")
    row = SimpleNamespace(
        trade_date=date(2026, 11, 17),
        open=Decimal("2100.0000"), high=Decimal("2160.0000"),
        low=Decimal("2090.0000"), close=Decimal("2150.0000"),
        volume_shares=15234000, source="FugleHistoricalProvider",
    )
    historical = SimpleNamespace(
        candles=[row], source="FugleHistoricalProvider",
        series=SimpleNamespace(
            row_count=1, data_start=date(2026, 11, 17), data_end=date(2026, 11, 17),
            status="ok", fetched_at=datetime(2026, 11, 18, tzinfo=timezone.utc), expires_at=None,
        ),
        refresh_status="cached", error_code=None, retry_after_seconds=None,
    )
    with patch("market.views.Instrument.objects.filter") as query, patch(
        "market.views.get_fugle_history", return_value=historical
    ):
        query.return_value.order_by.return_value.first.return_value = instrument
        response = Client().get("/api/v1/history/2330/?limit=1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "FugleHistoricalProvider"
    assert payload["results"] == [{
        "trade_date": "2026-11-17", "open": "2100.00", "high": "2160.00",
        "low": "2090.00", "close": "2150.00", "volume_shares": 15234000,
        "source": "FugleHistoricalProvider",
    }]


def test_middleware_preserves_existing_api_error_fields_on_404():
    payload = {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "保留原錯誤訊息。",
            "field_errors": {"symbol": "原欄位錯誤。"},
        }
    }
    original = JsonResponse(payload, status=404, json_dumps_params={"ensure_ascii": False})
    middleware = ApiPolicyMiddleware(lambda request: original)
    response = middleware(RequestFactory().get("/api/v1/synthetic-error/"))
    assert response.status_code == 404
    assert json.loads(response.content) == payload


@override_settings(API_RATE_LIMIT_COUNT=1, API_RATE_LIMIT_WINDOW_SECONDS=60)
def test_rate_limit_uses_remote_addr_and_retry_after():
    client = Client()
    address = "192.0.2.231"
    assert client.get("/api/v1/instruments/", REMOTE_ADDR=address).status_code == 200
    response = client.get("/api/v1/instruments/", REMOTE_ADDR=address)
    assert response.status_code == 429
    assert int(response["Retry-After"]) >= 1
    assert response.json()["error"]["code"] == "RATE_LIMITED"


