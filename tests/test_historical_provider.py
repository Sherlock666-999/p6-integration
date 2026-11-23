import json
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from market.providers.historical import FugleHistoricalProvider, parse_daily_candles
from market.providers.intraday import IntradayProviderError


FIXTURE = Path(__file__).parent / "fixtures" / "fugle_daily_history.json"


def payload():
    return json.loads(FIXTURE.read_text(encoding="utf-8"), parse_float=Decimal)


class FakeResponse(BytesIO):
    status = 200


@pytest.mark.parametrize('include,expected',[(False,'open,high,low,close,volume'),(True,'open,high,low,close,volume,turnover')])
def test_turnover_is_explicit_opt_in_without_changing_existing_price_parser(include,expected):
    from urllib.parse import urlsplit,parse_qs
    calls=[]
    def opener(request,timeout):
        calls.append(request)
        return FakeResponse(FIXTURE.read_bytes())
    rows=FugleHistoricalProvider('isolated-key',opener=opener,include_turnover=include).fetch_daily_candles(
        '2330',date(2026,10,8),date(2026,10,13))
    assert parse_qs(urlsplit(calls[0].full_url).query)['fields']==[expected]
    assert parse_qs(urlsplit(calls[0].full_url).query)['adjusted']==['false']
    assert rows[0].volume_shares==12345678


def test_parser_returns_ascending_daily_candles_with_exact_decimal_values():
    rows = parse_daily_candles(payload(), "2330", date(2026, 10, 8), date(2026, 10, 13))

    assert [row.trade_date for row in rows] == [date(2026, 10, 9), date(2026, 10, 12)]
    assert rows[0].close == Decimal("123.5")
    assert rows[0].volume_shares == 12_345_678


def test_request_uses_fixed_https_endpoint_and_keeps_key_only_in_header():
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return FakeResponse(FIXTURE.read_bytes())

    provider = FugleHistoricalProvider("server-key", timeout=4, opener=opener)
    rows = provider.fetch_daily_candles("2330", date(2026, 10, 8), date(2026, 10, 13))

    request, timeout = calls[0]
    assert request.full_url.startswith(provider.base_url + "2330?")
    assert "from=2026-10-08" in request.full_url
    assert "to=2026-10-13" in request.full_url
    assert "timeframe=D" in request.full_url
    assert request.get_header("X-api-key") == "server-key"
    assert "server-key" not in request.full_url
    assert timeout == 4
    assert len(rows) == 2


def test_missing_key_and_invalid_range_fail_before_network_call():
    called = False

    def opener(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("network must not be called")

    with pytest.raises(IntradayProviderError, match="API_KEY_NOT_CONFIGURED"):
        FugleHistoricalProvider("", opener=opener).fetch_daily_candles(
            "2330", date(2026, 10, 1), date(2026, 10, 2),
        )
    with pytest.raises(IntradayProviderError, match="INVALID_HISTORY_RANGE"):
        FugleHistoricalProvider("key", opener=opener).fetch_daily_candles(
            "2330", date(2025, 10, 13), date(2026, 10, 13),
        )
    with pytest.raises(IntradayProviderError, match="INVALID_HISTORY_RANGE"):
        FugleHistoricalProvider("key", opener=opener).fetch_daily_candles(
            "2330", datetime(2026, 10, 1), date(2026, 10, 2),
        )
    assert called is False


@pytest.mark.parametrize("change", [
    {"symbol": "2317"},
    {"timeframe": "1"},
    {"data": [{"date": "2026-10-14", "close": 125}]},
    {"data": [{"date": "2026-10-10", "open": 123, "high": 122, "low": 124, "close": 123, "volume": 1}]},
    {"data": [{"date": "2026-10-10", "open": 123, "high": 124, "low": 122, "close": 123, "volume": -1}]},
    {"data": [
        {"date": "2026-10-10", "close": 123},
        {"date": "2026-10-10", "close": 124},
    ]},
])
def test_parser_rejects_mismatched_or_malformed_candles(change):
    data = payload()
    data.update(change)

    with pytest.raises(IntradayProviderError):
        parse_daily_candles(data, "2330", date(2026, 10, 8), date(2026, 10, 13))


@pytest.mark.parametrize("status,code", [
    (401, "UPSTREAM_AUTHENTICATION_FAILED"),
    (403, "UPSTREAM_PERMISSION_DENIED"),
    (404, "UPSTREAM_NO_HISTORICAL_DATA"),
    (429, "UPSTREAM_RATE_LIMITED"),
])
def test_http_errors_are_classified_without_leaking_response_body(status, code):
    def opener(request, timeout):
        raise HTTPError(request.full_url, status, "private response detail", {"Retry-After": "7776000"}, None)

    with pytest.raises(IntradayProviderError, match=code) as error:
        FugleHistoricalProvider("key", opener=opener).fetch_daily_candles(
            "2330", date(2026, 10, 1), date(2026, 10, 2),
        )
    assert "private response detail" not in str(error.value)
    if status == 429:
        assert error.value.retry_after_seconds == 90 * 24 * 60 * 60
