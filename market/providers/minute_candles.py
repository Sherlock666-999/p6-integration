"""Fugle 1-minute candle adapters; only complete, timestamped bars are persisted."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

from market.providers.fugle_http import fugle_urlopen
from market.providers.intraday import IntradayProviderError, _reject_json_constant, _retry_after_seconds, _retry_after_datetime
from market.providers.historical import _volume


_SYMBOL = re.compile(r"^[A-Za-z0-9._-]{1,12}$")
_MAX_BODY = 5_000_000


@dataclass(frozen=True)
class MinuteCandle:
    started_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_lots: int


@dataclass(frozen=True)
class MinuteSourceResponse:
    body: bytes
    source_url: str
    received_at: datetime
    http_status: int


class FugleMinuteCandleProvider:
    name = "FugleMinuteCandleProvider"
    account_scope = "FugleRestProvider"
    intraday_url = "https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/"
    historical_url = "https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/"

    def __init__(self, api_key, *, timeout=8, opener=None):
        self.api_key = api_key.strip() if isinstance(api_key, str) else ""
        self.timeout = timeout
        self.opener = opener or fugle_urlopen

    def fetch_intraday(self, symbol):
        if not self.api_key:
            raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 3600)
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            raise IntradayProviderError("INVALID_SYMBOL", 0)
        query = urlencode({"timeframe": "1", "sort": "asc"})
        payload = self._get(f"{self.intraday_url}{quote(symbol, safe='')}?{query}")
        return parse_minute_payload(payload, symbol, expected_timeframe="1")

    def fetch_intraday_receipt(self, symbol='2330',*,probe_only=False):
        """One request, original bytes and true arrival; no retry or persistence."""
        if symbol!='2330':raise IntradayProviderError('INVALID_SYMBOL',0)
        if not self.api_key:raise IntradayProviderError('API_KEY_NOT_CONFIGURED',3600)
        return self._read_receipt(self.intraday_url+'2330?timeframe=1&sort=asc',probe_only=probe_only,m1_receipt=True)

    def fetch_historical_receipt(self, from_date, to_date):
        """Fixed 2330 completed historical range; separate reviewed grant."""
        if not self.api_key:
            raise IntradayProviderError('API_KEY_NOT_CONFIGURED',3600)
        if (type(from_date) is not date or type(to_date) is not date
                or not 0<=(to_date-from_date).days<=19 or from_date<date(2023,5,23)):
            raise IntradayProviderError('INVALID_HISTORY_RANGE',0)
        query=urlencode({'from':from_date.isoformat(),'to':to_date.isoformat(),
            'timeframe':'1','fields':'open,high,low,close,volume'})
        return self._read_receipt(self.historical_url+'2330?'+query,historical_minute=True)

    def fetch_historical(self, symbol, from_date, to_date):
        if not self.api_key:
            raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 3600)
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            raise IntradayProviderError("INVALID_SYMBOL", 0)
        if type(from_date) is not date or type(to_date) is not date or from_date > to_date:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        if (to_date - from_date).days >= 365:
            raise IntradayProviderError("INVALID_HISTORY_RANGE", 0)
        query = urlencode({
            "from": from_date.isoformat(), "to": to_date.isoformat(),
            "timeframe": "1", "fields": "open,high,low,close,volume", "sort": "asc",
        })
        payload = self._get(f"{self.historical_url}{quote(symbol, safe='')}?{query}")
        candles = parse_minute_payload(payload, symbol, expected_timeframe="1")
        if any(candle.started_at.date() < from_date or candle.started_at.date() > to_date for candle in candles):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
        return candles

    def _get(self, url):
        receipt=self._read_receipt(url)
        try:
            return json.loads(receipt.body.decode('utf-8'),parse_float=Decimal,parse_constant=_reject_json_constant)
        except (UnicodeDecodeError,json.JSONDecodeError,ValueError):
            raise IntradayProviderError('UPSTREAM_FORMAT_ERROR',30) from None

    def _read_receipt(self, url,*,probe_only=False,m1_receipt=False,historical_minute=False):
        request = Request(url, headers={
            "Accept": "application/json", "X-API-KEY": self.api_key,
            "User-Agent": "StockCostCalculator/1.0",
        })
        if m1_receipt is True:request.fugle_m1_receipt=True
        if historical_minute is True:request.fugle_historical_minute=True
        if probe_only is True:request.fugle_minute_probe=True
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 300:
                    error=IntradayProviderError("UPSTREAM_HTTP_ERROR",30)
                    error.http_status=status
                    raise error
                body = response.read(_MAX_BODY + 1)
                received_at=datetime.now(timezone.utc)
            if len(body) > _MAX_BODY:
                raise IntradayProviderError("UPSTREAM_RESPONSE_TOO_LARGE", 30)
            return MinuteSourceResponse(body,url,received_at,status)
        except HTTPError as exc:
            if exc.code==429:
                header=exc.headers.get('Retry-After')
                error=IntradayProviderError('UPSTREAM_RATE_LIMITED',_retry_after_seconds(header),
                    retry_after_at=_retry_after_datetime(header))
            else:
                codes = {401: ("UPSTREAM_AUTHENTICATION_FAILED", 3600), 403: ("UPSTREAM_PERMISSION_DENIED", 3600),
                         404: ("UPSTREAM_NO_HISTORICAL_DATA", 900)}
                code,retry=codes.get(exc.code,("UPSTREAM_HTTP_ERROR",30))
                error=IntradayProviderError(code,retry)
            error.http_status=exc.code;error.fugle_request_attempted=True
            raise error from None
        except (TimeoutError, URLError, OSError) as exc:
            timed_out = isinstance(exc, TimeoutError) or (isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError))
            error=IntradayProviderError("UPSTREAM_TIMEOUT" if timed_out else "UPSTREAM_CONNECTION_FAILED",30)
            error.fugle_request_attempted=bool(getattr(exc,'fugle_request_attempted',False))
            raise error from None
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None


def _price(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30) from None
    if not result.is_finite() or result <= 0 or result > Decimal("1000000") or result.as_tuple().exponent < -4:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    return result


def parse_minute_payload(payload, requested_symbol, *, expected_timeframe="1"):
    if (not isinstance(payload, dict) or payload.get("symbol") != requested_symbol
            or payload.get("timeframe") != expected_timeframe):
        raise IntradayProviderError("UPSTREAM_SYMBOL_MISMATCH", 30)
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) > 100_000:
        raise IntradayProviderError("UPSTREAM_FORMAT_ERROR", 30)
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("date"), str):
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
        result.append(MinuteCandle(started_at, opened, high, low, close, _volume(row.get("volume"))))
    return sorted(result, key=lambda candle: candle.started_at)
