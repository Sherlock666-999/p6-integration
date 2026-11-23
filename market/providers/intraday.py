import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request
from zoneinfo import ZoneInfo

from market.providers.fugle_http import fugle_urlopen


_SYMBOL = re.compile(r"^[A-Za-z0-9._-]{1,12}$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class IntradayProviderError(Exception):
    def __init__(self, code, retry_after_seconds=30, *, retry_after_at=None):
        super().__init__(code)
        self.code = code
        self.retry_after_seconds = retry_after_seconds
        self.retry_after_at = retry_after_at


@dataclass(frozen=True)
class IntradayQuote:
    symbol: str
    provider_date: date
    last_trade_price: Decimal | None
    last_trade_at: datetime | None
    provider_asof: datetime
    is_trial: bool
    is_open: bool
    is_close: bool
    is_delayed_close: bool


class FugleRestProvider:
    """Fugle v1.0 stock intraday quote adapter; the API key stays server-side."""

    name = "FugleRestProvider"
    data_mode = "realtime"
    base_url = "https://api.fugle.tw/marketdata/v1.0/stock/intraday/quote/"

    def __init__(self, api_key, *, timeout=5, opener=None):
        self.api_key = api_key.strip() if isinstance(api_key, str) else ""
        self.timeout = timeout
        self.opener = opener or fugle_urlopen

    def fetch_quote(self, symbol):
        if not self.api_key:
            raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 3600)
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            raise IntradayProviderError("INVALID_SYMBOL", 0)
        if type(self.timeout) not in (int, float) or self.timeout <= 0 or self.timeout > 30:
            raise IntradayProviderError("INVALID_PROVIDER_TIMEOUT", 0)

        url = self.base_url + quote(symbol, safe="")
        request = Request(url, headers={
            "Accept": "application/json",
            "X-API-KEY": self.api_key,
            "User-Agent": "StockCostCalculator/1.0",
        })
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 300:
                    raise IntradayProviderError("UPSTREAM_HTTP_ERROR", 30)
                body = response.read(256_001)
            if len(body) > 256_000:
                raise IntradayProviderError("UPSTREAM_RESPONSE_TOO_LARGE", 30)
            payload = json.loads(body.decode("utf-8"), parse_float=Decimal, parse_constant=_reject_json_constant)
        except HTTPError as exc:
            if exc.code == 401:
                raise IntradayProviderError("UPSTREAM_AUTHENTICATION_FAILED", 3600) from None
            if exc.code == 403:
                raise IntradayProviderError("UPSTREAM_PERMISSION_DENIED", 3600) from None
            if exc.code == 429:
                retry_header = exc.headers.get("Retry-After")
                retry = _retry_after_seconds(retry_header)
                retry_at = _retry_after_datetime(retry_header)
                raise IntradayProviderError(
                    "UPSTREAM_RATE_LIMITED", retry, retry_after_at=retry_at,
                ) from None
            if exc.code == 404:
                raise IntradayProviderError("UPSTREAM_SYMBOL_NOT_FOUND", 300) from None
            raise IntradayProviderError("UPSTREAM_HTTP_ERROR", 30) from None
        except (TimeoutError, URLError, OSError) as exc:
            timed_out = isinstance(exc, TimeoutError) or (
                isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError)
            )
            raise IntradayProviderError("UPSTREAM_TIMEOUT" if timed_out else "UPSTREAM_CONNECTION_FAILED", 30) from None
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None

        return parse_quote(payload, symbol)


class FixtureIntradayProvider:
    """Deterministic demonstration source. Its responses are never marked realtime."""

    name = "FixtureIntradayProvider"
    data_mode = "demo"

    def fetch_quote(self, symbol):
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            raise IntradayProviderError("INVALID_SYMBOL", 0)
        now = datetime.now(timezone.utc)
        provider_date = now.astimezone(ZoneInfo("Asia/Taipei")).date()
        return IntradayQuote(
            symbol=symbol,
            provider_date=provider_date,
            last_trade_price=Decimal("123.50"),
            last_trade_at=now,
            provider_asof=now,
            is_trial=False,
            is_open=True,
            is_close=False,
            is_delayed_close=False,
        )


def _retry_after_seconds(value, *, now=None):
    if not value:
        return 60
    text = value.strip()
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    max_delta = datetime.max.replace(tzinfo=timezone.utc) - now
    max_seconds = max(0, max_delta.days * 86_400 + max_delta.seconds)

    if text.isascii() and text.isdigit():
        digits = text.lstrip("0") or "0"
        maximum_text = str(max_seconds)
        if len(digits) > len(maximum_text) or (
            len(digits) == len(maximum_text) and digits > maximum_text
        ):
            return max_seconds
        seconds = int(digits)
    else:
        try:
            seconds = int(text)
            if seconds < 0:
                return 60
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(text)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                delta = retry_at.astimezone(timezone.utc) - now
                seconds = max(0, delta.days * 86_400 + delta.seconds + bool(delta.microseconds))
            except (TypeError, ValueError, OverflowError):
                return 60
    return min(seconds, max_seconds)


def _retry_after_datetime(value):
    if not value:
        return None
    text = value.strip()
    try:
        int(text)
        return None
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(text)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return retry_at.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return None


def _reject_json_constant(_value):
    raise ValueError("non-standard JSON numeric constant")


def _as_datetime_microseconds(value):
    if type(value) is not int or value <= 0:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        return _UTC_EPOCH + timedelta(microseconds=value)
    except OverflowError:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None


def _as_price(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        price = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
    if not price.is_finite() or price <= 0 or price > Decimal("1000000") or price.as_tuple().exponent < -4:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return price


def _as_flag(payload, name):
    value = payload.get(name, False)
    if type(value) is not bool:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return value


def parse_quote(payload, requested_symbol):
    if not isinstance(payload, dict):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    if payload.get("symbol") != requested_symbol:
        raise IntradayProviderError("UPSTREAM_SYMBOL_MISMATCH", 30)
    raw_date = payload.get("date")
    if not isinstance(raw_date, str) or not _ISO_DATE.fullmatch(raw_date):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        provider_date = date.fromisoformat(raw_date)
    except ValueError:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None

    provider_asof = _as_datetime_microseconds(payload.get("lastUpdated"))
    last_trade = payload.get("lastTrade")
    if last_trade is None:
        last_trade_price = None
        last_trade_at = None
    elif isinstance(last_trade, dict):
        last_trade_price = _as_price(last_trade.get("price"))
        last_trade_at = _as_datetime_microseconds(last_trade.get("time"))
    else:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)

    return IntradayQuote(
        symbol=requested_symbol,
        provider_date=provider_date,
        last_trade_price=last_trade_price,
        last_trade_at=last_trade_at,
        provider_asof=provider_asof,
        is_trial=_as_flag(payload, "isTrial"),
        is_open=_as_flag(payload, "isOpen"),
        is_close=_as_flag(payload, "isClose"),
        is_delayed_close=_as_flag(payload, "isDelayedClose"),
    )
