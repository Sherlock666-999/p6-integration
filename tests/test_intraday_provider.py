import json
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from market.providers.intraday import (
    FixtureIntradayProvider,
    FugleRestProvider,
    IntradayProviderError,
    _retry_after_seconds,
    parse_quote,
)

FIXTURES = Path(__file__).parent / "fixtures"


def payload(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"), parse_float=Decimal)


class FakeResponse(BytesIO):
    status = 200
    headers = {}


def test_fugle_uses_last_trade_not_last_price_or_trial_and_keeps_microseconds():
    quote = parse_quote(payload("fugle_quote_trade_vs_trial.json"), "2330")

    assert quote.last_trade_price == Decimal("123.45")
    assert quote.last_trade_at.isoformat() == "2026-10-12T05:25:00+00:00"
    assert quote.provider_asof.isoformat() == "2026-10-12T05:29:00+00:00"
    assert quote.provider_date.isoformat() == "2026-10-12"
    assert quote.is_trial is True
    assert quote.is_open is True


def test_no_trade_does_not_substitute_last_price_previous_close_or_last_trial():
    quote = parse_quote(payload("fugle_quote_no_trade.json"), "2330")

    assert quote.last_trade_price is None
    assert quote.last_trade_at is None
    assert quote.is_trial is True
    assert quote.is_close is True


@pytest.mark.parametrize("change", [
    {"lastUpdated": True},
    {"lastUpdated": 10**40},
    {"lastTrade": {"price": 0, "time": 1791782700000000}},
    {"lastTrade": {"price": 1.23456, "time": 1791782700000000}},
    {"isClose": "true"},
    {"date": "20261012"},
])
def test_malformed_response_fields_are_rejected(change):
    raw = (FIXTURES / "fugle_quote_trade_vs_trial.json").read_text(encoding="utf-8")
    data = json.loads(raw, parse_float=Decimal)
    data.update(change)

    with pytest.raises(IntradayProviderError, match="UPSTREAM_FORMAT_ERROR"):
        parse_quote(data, "2330")


def test_symbol_mismatch_is_rejected():
    data = payload("fugle_quote_trade_vs_trial.json")
    with pytest.raises(IntradayProviderError, match="UPSTREAM_SYMBOL_MISMATCH"):
        parse_quote(data, "2317")


def test_rest_request_uses_fixed_https_endpoint_and_server_side_header():
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        body = (FIXTURES / "fugle_quote_trade_vs_trial.json").read_bytes()
        return FakeResponse(body)

    provider = FugleRestProvider("secret-not-printed", timeout=4, opener=opener)
    quote = provider.fetch_quote("2330")

    request, timeout = calls[0]
    assert request.full_url == provider.base_url + "2330"
    assert request.get_header("X-api-key") == "secret-not-printed"
    assert timeout == 4
    assert quote.last_trade_price == Decimal("123.45")
    assert provider.data_mode == "realtime"


def test_missing_key_fails_before_network_call():
    called = False

    def opener(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("network must not be called without a key")

    with pytest.raises(IntradayProviderError, match="API_KEY_NOT_CONFIGURED"):
        FugleRestProvider("", opener=opener).fetch_quote("2330")
    assert called is False


@pytest.mark.parametrize("status,code", [(401, "UPSTREAM_AUTHENTICATION_FAILED"), (403, "UPSTREAM_PERMISSION_DENIED")])
def test_auth_and_permission_errors_are_distinct(status, code):
    def opener(request, timeout):
        raise HTTPError(request.full_url, status, "denied", {}, None)

    with pytest.raises(IntradayProviderError, match=code) as error:
        FugleRestProvider("key", opener=opener).fetch_quote("2330")
    assert error.value.retry_after_seconds == 3600


def test_429_honors_90_day_retry_after():
    def opener(request, timeout):
        raise HTTPError(request.full_url, 429, "rate limited", {"Retry-After": "7776000"}, None)

    with pytest.raises(IntradayProviderError, match="UPSTREAM_RATE_LIMITED") as error:
        FugleRestProvider("key", opener=opener).fetch_quote("2330")
    assert error.value.retry_after_seconds == 90 * 24 * 60 * 60


def test_retry_after_only_saturates_at_datetime_representability_boundary():
    now = datetime(2026, 10, 13, 0, 0, tzinfo=timezone.utc)
    maximum = datetime.max.replace(tzinfo=timezone.utc) - now
    max_seconds = maximum.days * 86_400 + maximum.seconds

    assert _retry_after_seconds("7776000", now=now) == 90 * 24 * 60 * 60
    assert _retry_after_seconds("9" * 100, now=now) == max_seconds


def test_429_http_date_keeps_its_absolute_retry_deadline(monkeypatch):
    now = datetime(2026, 10, 13, 1, 0, 10, tzinfo=timezone.utc)
    target = now.replace(minute=10)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)

    monkeypatch.setattr("market.providers.intraday.datetime", FrozenDateTime)

    def opener(request, timeout):
        raise HTTPError(
            request.full_url, 429, "rate limited",
            {"Retry-After": format_datetime(target, usegmt=True)}, None,
        )

    with pytest.raises(IntradayProviderError, match="UPSTREAM_RATE_LIMITED") as error:
        FugleRestProvider("key", opener=opener).fetch_quote("2330")

    assert error.value.retry_after_seconds == 600
    assert error.value.retry_after_at == target


def test_timeout_is_classified_without_retrying_in_the_same_request():
    calls = 0

    def opener(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise TimeoutError("do not include this raw text in the API response")

    with pytest.raises(IntradayProviderError, match="UPSTREAM_TIMEOUT"):
        FugleRestProvider("key", opener=opener).fetch_quote("2330")
    assert calls == 1


def test_fixture_provider_is_explicitly_marked_as_demo_mode():
    provider = FixtureIntradayProvider()
    quote = provider.fetch_quote("2330")

    assert provider.data_mode == "demo"
    assert provider.name == "FixtureIntradayProvider"
    assert quote.last_trade_price == Decimal("123.50")


def test_fixture_provider_date_uses_taipei_calendar_day(monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime(2026, 10, 12, 16, 30, tzinfo=timezone.utc)
            return value if tz is None else value.astimezone(tz)

    monkeypatch.setattr("market.providers.intraday.datetime", FrozenDateTime)
    quote = FixtureIntradayProvider().fetch_quote("2330")

    assert quote.provider_asof.date().isoformat() == "2026-10-12"
    assert quote.provider_date.isoformat() == "2026-10-13"
