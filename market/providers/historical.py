import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

from market.providers.fugle_http import fugle_urlopen
from market.providers.intraday import (
    IntradayProviderError,
    _reject_json_constant,
    _retry_after_datetime,
    _retry_after_seconds,
)


_SYMBOL = re.compile(r"^[A-Za-z0-9._-]{1,12}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_VOLUME = 2**63 - 1


@dataclass(frozen=True)
class DailyCandle:
    trade_date: date
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal
    volume_shares: int | None


class FugleHistoricalProvider:
    """Fugle daily historical candles; the API key stays on the server."""

    name = "FugleHistoricalProvider"
    rate_limit_scope = "FugleRestProvider"
    base_url = "https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/"

    def __init__(self, api_key, *, timeout=5, opener=None, include_turnover=False):
        self.api_key = api_key.strip() if isinstance(api_key, str) else ""
        self.timeout = timeout
        self.opener = opener or fugle_urlopen
        if type(include_turnover) is not bool:
            raise ValueError('include_turnover must be a boolean')
        self.include_turnover = include_turnover

    def fetch_daily_candles(self, symbol, from_date, to_date):
        if not self.api_key:
            raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 3600)
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            raise IntradayProviderError("INVALID_SYMBOL", 0)
        if type(from_date) is not date:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        if type(to_date) is not date:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        if from_date > to_date or (to_date - from_date).days >= 365:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        if type(self.timeout) not in (int, float) or self.timeout <= 0 or self.timeout > 30:
            raise IntradayProviderError("INVALID_PROVIDER_TIMEOUT", 0)

        query = urlencode({
            "from": from_date.isoformat(),
            "to": to_date.isoformat(),
            "timeframe": "D",
            "adjusted": "false",
            "fields": "open,high,low,close,volume" + (",turnover" if self.include_turnover else ""),
            "sort": "asc",
        })
        url = f"{self.base_url}{quote(symbol, safe='')}?{query}"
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
                body = response.read(1_000_001)
            if len(body) > 1_000_000:
                raise IntradayProviderError("UPSTREAM_RESPONSE_TOO_LARGE", 30)
            payload = json.loads(
                body.decode("utf-8"),
                parse_float=Decimal,
                parse_constant=_reject_json_constant,
            )
        except HTTPError as exc:
            if exc.code == 401:
                raise IntradayProviderError("UPSTREAM_AUTHENTICATION_FAILED", 3600) from None
            if exc.code == 403:
                raise IntradayProviderError("UPSTREAM_PERMISSION_DENIED", 3600) from None
            if exc.code == 429:
                retry_header = exc.headers.get("Retry-After")
                raise IntradayProviderError(
                    "UPSTREAM_RATE_LIMITED",
                    _retry_after_seconds(retry_header),
                    retry_after_at=_retry_after_datetime(retry_header),
                ) from None
            if exc.code == 404:
                raise IntradayProviderError("UPSTREAM_NO_HISTORICAL_DATA", 3600) from None
            raise IntradayProviderError("UPSTREAM_HTTP_ERROR", 30) from None
        except (TimeoutError, URLError, OSError) as exc:
            timed_out = isinstance(exc, TimeoutError) or (
                isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError)
            )
            code = "UPSTREAM_TIMEOUT" if timed_out else "UPSTREAM_CONNECTION_FAILED"
            raise IntradayProviderError(code, 30) from None
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None

        return parse_daily_candles(payload, symbol, from_date, to_date)


def _decimal(value, *, required):
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
    if (
        not result.is_finite()
        or result <= 0
        or result > Decimal("1000000")
        or result.as_tuple().exponent < -4
    ):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return result


def _volume(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        decimal_value = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
    if (
        not decimal_value.is_finite()
        or decimal_value < 0
        or decimal_value != decimal_value.to_integral_value()
        or decimal_value > _MAX_VOLUME
    ):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return int(decimal_value)


def parse_daily_candles(payload, requested_symbol, from_date, to_date):
    if not isinstance(payload, dict):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    if payload.get("symbol") != requested_symbol:
        raise IntradayProviderError("UPSTREAM_SYMBOL_MISMATCH", 30)
    if payload.get("timeframe") != "D":
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    raw_rows = payload.get("data")
    if not isinstance(raw_rows, list) or len(raw_rows) > 400:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)

    candles = []
    seen_dates = set()
    for row in raw_rows:
        if not isinstance(row, dict):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        raw_date = row.get("date")
        if not isinstance(raw_date, str) or not _DATE.fullmatch(raw_date):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        try:
            trade_date = date.fromisoformat(raw_date)
        except ValueError:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
        if trade_date < from_date or trade_date > to_date or trade_date in seen_dates:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        seen_dates.add(trade_date)

        opened = _decimal(row.get("open"), required=False)
        high = _decimal(row.get("high"), required=False)
        low = _decimal(row.get("low"), required=False)
        close = _decimal(row.get("close"), required=True)
        if high is not None and low is not None and low > high:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        if high is not None and any(value is not None and value > high for value in (opened, close)):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        if low is not None and any(value is not None and value < low for value in (opened, close)):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)

        candles.append(DailyCandle(
            trade_date=trade_date,
            open=opened,
            high=high,
            low=low,
            close=close,
            volume_shares=_volume(row.get("volume")),
        ))

    return sorted(candles, key=lambda candle: candle.trade_date)
