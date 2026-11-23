import csv
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from io import StringIO
from random import random
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ProviderFailure(Exception):
    def __init__(self, code, retry_after_seconds=None):
        super().__init__(code)
        self.code = code
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class Company:
    symbol: str
    name: str


@dataclass(frozen=True)
class DailyBar:
    symbol: str
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None
    volume_shares: int | None


@dataclass(frozen=True)
class MarketSnapshot:
    trade_date: date
    companies: tuple[Company, ...]
    bars: tuple[DailyBar, ...]
    fetched_at: datetime


class OpenDataProvider:
    """Latest TWSE after-hours CSV plus the official listed-company allow-list."""

    name = "OpenDataProvider"
    data_mode = "after_hours"
    scope = "latest"
    market_url = "https://www.twse.com.tw/exchangeReport/STOCK_DAY_ALL?response=open_data"
    company_url = "https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv"

    def __init__(self, *, timeout=10, opener=urlopen, sleeper=time.sleep, jitter=random):
        self.timeout = timeout
        self.opener = opener
        self.sleeper = sleeper
        self.jitter = jitter

    def _request(self, url):
        request = Request(url, headers={"Accept": "text/csv", "User-Agent": "StockCostCalculator/1.0"})
        last_error = None
        for attempt in range(3):
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    status = getattr(response, "status", 200)
                    headers = response.headers
                    body = response.read()
                if status < 200 or status >= 300:
                    raise ProviderFailure("UPSTREAM_HTTP_ERROR")
                return body, headers
            except HTTPError as exc:
                if exc.code == 429:
                    retry_after = _retry_after_seconds(exc.headers.get("Retry-After"))
                    raise ProviderFailure("UPSTREAM_RATE_LIMITED", retry_after) from None
                if exc.code in {408, 500, 502, 503, 504} and attempt < 2:
                    last_error = ProviderFailure("UPSTREAM_HTTP_ERROR")
                else:
                    code = "UPSTREAM_AUTH_ERROR" if exc.code in {401, 403} else "UPSTREAM_HTTP_ERROR"
                    raise ProviderFailure(code) from None
            except (TimeoutError, URLError, OSError) as exc:
                timeout = isinstance(exc, TimeoutError) or (
                    isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError)
                )
                last_error = ProviderFailure("UPSTREAM_TIMEOUT" if timeout else "UPSTREAM_CONNECTION_FAILED")
                if attempt == 2:
                    raise last_error from None
            if attempt < 2:
                self.sleeper((attempt + 1) + self.jitter())
        raise last_error or ProviderFailure("UPSTREAM_CONNECTION_FAILED")

    def fetch_snapshot(self, *, fetched_at=None):
        company_csv, _ = self._request(self.company_url)
        market_csv, headers = self._request(self.market_url)
        return parse_snapshot(
            market_csv,
            headers.get("Content-Disposition", ""),
            company_csv,
            fetched_at=fetched_at or datetime.now(timezone.utc),
        )


def _decode_csv(content):
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ProviderFailure("SOURCE_ENCODING_CHANGED") from None


def _required_reader(content, required_fields):
    reader = csv.DictReader(StringIO(_decode_csv(content)))
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not set(required_fields).issubset(fields):
        raise ProviderFailure("SOURCE_FORMAT_CHANGED")
    return reader


def _validate_csv_row(row):
    # DictReader stores short-row gaps as None values and extra cells under a None key.
    if None in row or any(value is None for value in row.values()):
        raise ProviderFailure("SOURCE_FORMAT_CHANGED")
    return row


def parse_company_master(content):
    code_field = "公司代號"
    name_field = "公司簡稱"
    reader = _required_reader(content, {code_field, name_field})
    companies = {}
    for row in reader:
        _validate_csv_row(row)
        symbol = (row.get(code_field) or "").strip().upper()
        name = (row.get(name_field) or "").strip()
        if not symbol or not name or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,11}", symbol):
            raise ProviderFailure("SOURCE_FORMAT_CHANGED")
        if name.upper().endswith("-DR"):
            continue
        if symbol in companies:
            raise ProviderFailure("SOURCE_FORMAT_CHANGED")
        companies[symbol] = Company(symbol=symbol, name=name)
    if not companies:
        raise ProviderFailure("EMPTY_COMPANY_MASTER")
    return tuple(companies[key] for key in sorted(companies))


def _parse_roc_date(value):
    value = value.strip()
    if not re.fullmatch(r"\d{7}", value):
        raise ProviderFailure("SOURCE_DATE_INVALID")
    try:
        return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:7]))
    except ValueError:
        raise ProviderFailure("SOURCE_DATE_INVALID") from None


def _parse_filename_date(content_disposition):
    match = re.search(r'filename="?STOCK_DAY_ALL_(\d{8})\.csv"?', content_disposition, re.I)
    if not match:
        raise ProviderFailure("SOURCE_DATE_INVALID")
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        raise ProviderFailure("SOURCE_DATE_INVALID") from None


def _decimal_value(value):
    text = (value or "").strip()
    if not text or text == "--":
        return None
    number_pattern = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)"
    grouped_pattern = r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?"
    if not re.fullmatch(rf"(?:{number_pattern}|{grouped_pattern})", text):
        raise ProviderFailure("SOURCE_VALUE_INVALID")
    try:
        value = Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise ProviderFailure("SOURCE_VALUE_INVALID") from None
    if not value.is_finite() or value < 0 or value.as_tuple().exponent < -4:
        raise ProviderFailure("SOURCE_VALUE_INVALID")
    if value == 0:
        return None
    return value


def _integer_value(value):
    text = (value or "").strip()
    if not text or text == "--":
        return None
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)", text):
        raise ProviderFailure("SOURCE_VALUE_INVALID")
    try:
        result = int(text.replace(",", ""))
    except ValueError:
        raise ProviderFailure("SOURCE_VALUE_INVALID") from None
    if result > 9_223_372_036_854_775_807:
        raise ProviderFailure("SOURCE_VALUE_INVALID")
    return result


def parse_snapshot(market_csv, content_disposition, company_csv, *, fetched_at):
    companies = parse_company_master(company_csv)
    company_codes = {company.symbol for company in companies}
    fields = {
        "日期", "證券代號", "證券名稱", "成交股數", "成交金額", "開盤價", "最高價",
        "最低價", "收盤價", "漲跌價差", "成交筆數",
    }
    reader = _required_reader(market_csv, fields)
    filename_date = _parse_filename_date(content_disposition)
    rows = []
    seen_symbols = set()
    trade_date = None
    for row in reader:
        _validate_csv_row(row)
        row_date = _parse_roc_date(row.get("日期") or "")
        if row_date != filename_date or (trade_date is not None and row_date != trade_date):
            raise ProviderFailure("SOURCE_DATE_MISMATCH")
        trade_date = row_date
        symbol = (row.get("證券代號") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,11}", symbol):
            raise ProviderFailure("SOURCE_FORMAT_CHANGED")
        if symbol in seen_symbols:
            raise ProviderFailure("SOURCE_FORMAT_CHANGED")
        seen_symbols.add(symbol)
        if symbol not in company_codes:
            continue
        values = {
            field: _decimal_value(row.get(field))
            for field in ("開盤價", "最高價", "最低價", "收盤價")
        }
        rows.append(DailyBar(
            symbol=symbol,
            open=values["開盤價"],
            high=values["最高價"],
            low=values["最低價"],
            close=values["收盤價"],
            volume_shares=_integer_value(row.get("成交股數")),
        ))
    if not rows or not any(bar.close is not None for bar in rows):
        raise ProviderFailure("EMPTY_MARKET_DATA")
    return MarketSnapshot(
        trade_date=trade_date,
        companies=companies,
        bars=tuple(rows),
        fetched_at=fetched_at,
    )


def _retry_after_seconds(value, *, now=None):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 64:
        return None
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_utc = now.astimezone(timezone.utc)
    max_delta = datetime.max.replace(tzinfo=timezone.utc) - now_utc
    max_seconds = max_delta.days * 86_400 + max_delta.seconds
    if re.fullmatch(r"[0-9]+", value):
        normalized = value.lstrip("0") or "0"
        maximum = str(max_seconds)
        if len(normalized) > len(maximum) or (len(normalized) == len(maximum) and normalized > maximum):
            return None
        return int(normalized)
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        delta = parsed.astimezone(timezone.utc) - now_utc
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    if delta.days < 0:
        return 0
    seconds = delta.days * 86_400 + delta.seconds + bool(delta.microseconds)
    return seconds if seconds <= max_seconds else None
