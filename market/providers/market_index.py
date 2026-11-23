"""Fugle index 1-minute candles, keeping index turnover in its native TWD unit."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import FugleMinuteCandleProvider, _price


@dataclass(frozen=True)
class IndexMinuteCandle:
    started_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    turnover_amount: int


class FugleIndexMinuteCandleProvider:
    """Uses the existing Fugle key and HTTP adapter; no browser or extra quota."""

    name = "FugleIndexMinuteCandleProvider"

    def __init__(self, api_key, *, timeout=8, opener=None):
        self._stock_provider = FugleMinuteCandleProvider(api_key, timeout=timeout, opener=opener)

    def fetch_intraday(self, index_code):
        payload = self._get(index_code, {"timeframe": "1", "sort": "asc"})
        return parse_index_minute_payload(payload, index_code, expected_timeframe="1")

    def fetch_historical(self, index_code, from_date, to_date):
        if type(from_date) is not date or type(to_date) is not date or from_date > to_date:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        if (to_date - from_date).days >= 365:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        payload = self._get(index_code, {
            "from": from_date.isoformat(), "to": to_date.isoformat(),
            "timeframe": "1", "fields": "open,high,low,close,volume", "sort": "asc",
        }, historical=True)
        rows = parse_index_minute_payload(payload, index_code, expected_timeframe="1")
        if any(row.started_at.date() < from_date or row.started_at.date() > to_date for row in rows):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        return rows

    def _get(self, index_code, params, *, historical=False):
        path = self._stock_provider.historical_url if historical else self._stock_provider.intraday_url
        return self._stock_provider._get(path + index_code + "?" + urlencode(params))


def _turnover(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
    if (not amount.is_finite() or amount < 0 or amount != amount.to_integral_value()
            or amount > Decimal("9223372036854775807")):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return int(amount)


def parse_index_minute_payload(payload, requested_code, *, expected_timeframe="1"):
    if (not isinstance(payload, dict) or payload.get("symbol") != requested_code
            or payload.get("timeframe") != expected_timeframe):
        raise IntradayProviderError("UPSTREAM_SYMBOL_MISMATCH", 30)
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) > 100_000:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    candles = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("date"), str):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        if any(row.get(key) is None for key in ("open", "high", "low", "close")):
            # Fugle historical index responses can include a date marker outside
            # market hours with volume 0 and no OHLC; it is not a price candle.
            if all(row.get(key) is None for key in ("open", "high", "low", "close")) and row.get("volume") in {0, Decimal(0), None}:
                continue
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        try:
            started_at = datetime.fromisoformat(row["date"])
        except ValueError:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
        if started_at.tzinfo is None or started_at.second or started_at.microsecond or started_at in seen:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        seen.add(started_at)
        opened, high, low, close = (_price(row.get(key)) for key in ("open", "high", "low", "close"))
        if low > min(opened, close) or high < max(opened, close) or low > high:
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        candles.append(IndexMinuteCandle(started_at, opened, high, low, close, _turnover(row.get("volume"))))
    return sorted(candles, key=lambda candle: candle.started_at)
