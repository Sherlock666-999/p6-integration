import csv
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import format_datetime
from io import StringIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from market.providers.open_data import (
    OpenDataProvider,
    ProviderFailure,
    parse_company_master,
    parse_snapshot,
    _retry_after_seconds,
)

FIXTURES = Path(__file__).parent / "fixtures"
MARKET_CSV = (FIXTURES / "twse_daily_market.csv").read_bytes()
COMPANY_CSV = (FIXTURES / "twse_company_master.csv").read_bytes()
FETCHED_AT = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
DISPOSITION = 'attachment; filename="STOCK_DAY_ALL_20261008.csv"'


def make_market_csv(rows):
    from io import StringIO

    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=[
        "日期", "證券代號", "證券名稱", "成交股數", "成交金額", "開盤價", "最高價",
        "最低價", "收盤價", "漲跌價差", "成交筆數",
    ])
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def test_official_csv_date_decimal_grouping_leading_zero_and_common_stock_filter():
    snapshot = parse_snapshot(MARKET_CSV, DISPOSITION, COMPANY_CSV, fetched_at=FETCHED_AT)
    assert snapshot.trade_date.isoformat() == "2026-10-08"
    assert {company.symbol for company in snapshot.companies} == {"0123", "0124"}
    assert [bar.symbol for bar in snapshot.bars] == ["0123", "0124"]
    first = snapshot.bars[0]
    assert first.symbol == "0123"
    assert first.open.as_tuple().digits == (1, 2, 3, 4, 5, 0)
    assert str(first.open) == "1234.50"
    assert first.volume_shares == 1234
    assert snapshot.bars[1].close is None
    assert snapshot.bars[1].volume_shares is None
    assert snapshot.fetched_at == FETCHED_AT


@pytest.mark.parametrize(
    "market_csv, disposition, company_csv, expected_code",
    [
        (b"", DISPOSITION, COMPANY_CSV, "SOURCE_FORMAT_CHANGED"),
        (MARKET_CSV.replace("收盤價".encode(), "收盤".encode()), DISPOSITION, COMPANY_CSV, "SOURCE_FORMAT_CHANGED"),
        (MARKET_CSV, 'attachment; filename="STOCK_DAY_ALL_20261009.csv"', COMPANY_CSV, "SOURCE_DATE_MISMATCH"),
        (MARKET_CSV.replace(b"1151008", b"2026-10-08"), DISPOSITION, COMPANY_CSV, "SOURCE_DATE_INVALID"),
        (MARKET_CSV.replace(b"1,234.50", b"12,34.50"), DISPOSITION, COMPANY_CSV, "SOURCE_VALUE_INVALID"),
        (MARKET_CSV.replace(b"\"1,235.00\"", b"0.00"), DISPOSITION, COMPANY_CSV, "EMPTY_MARKET_DATA"),
    ],
)
def test_source_changes_fail_closed(market_csv, disposition, company_csv, expected_code):
    with pytest.raises(ProviderFailure) as raised:
        parse_snapshot(market_csv, disposition, company_csv, fetched_at=FETCHED_AT)
    assert raised.value.code == expected_code


def test_company_master_excludes_tdr_and_preserves_codes():
    companies = parse_company_master(COMPANY_CSV)
    assert [(company.symbol, company.name) for company in companies] == [
        ("0123", "測試普通股"), ("0124", "停牌測試股")
    ]


@pytest.mark.parametrize("row_shape", ["short", "extra"])
def test_market_csv_rejects_incomplete_or_overlong_rows(row_shape):
    rows = list(csv.reader(StringIO(MARKET_CSV.decode("utf-8"))))
    if row_shape == "short":
        rows[2] = rows[2][:3]
    else:
        rows[2].append("unexpected")
    stream = StringIO()
    csv.writer(stream).writerows(rows)
    with pytest.raises(ProviderFailure) as raised:
        parse_snapshot(stream.getvalue().encode("utf-8"), DISPOSITION, COMPANY_CSV, fetched_at=FETCHED_AT)
    assert raised.value.code == "SOURCE_FORMAT_CHANGED"


@pytest.mark.parametrize("company_row", [b"0123", "0123,測試普通股,多餘欄位".encode("utf-8")])
def test_company_master_rejects_incomplete_or_overlong_rows(company_row):
    csv_body = "公司代號,公司簡稱\n".encode("utf-8") + company_row + b"\n"
    with pytest.raises(ProviderFailure) as raised:
        parse_company_master(csv_body)
    assert raised.value.code == "SOURCE_FORMAT_CHANGED"


def test_market_csv_allows_present_empty_cells_as_null_values():
    rows = list(csv.reader(StringIO(MARKET_CSV.decode("utf-8"))))
    rows[2][3:] = [""] * (len(rows[2]) - 3)
    stream = StringIO()
    csv.writer(stream).writerows(rows)
    snapshot = parse_snapshot(stream.getvalue().encode("utf-8"), DISPOSITION, COMPANY_CSV, fetched_at=FETCHED_AT)
    blank_bar = next(bar for bar in snapshot.bars if bar.symbol == "0124")
    assert blank_bar.open is blank_bar.high is blank_bar.low is blank_bar.close is None
    assert blank_bar.volume_shares is None


class FakeResponse:
    status = 200
    headers = {"Content-Disposition": DISPOSITION}

    def __init__(self, body=b"ok"):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.body


def test_provider_retries_timeout_a_limited_number_of_times():
    calls = []
    delays = []

    def opener(_request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise TimeoutError("timeout")
        return FakeResponse()

    provider = OpenDataProvider(opener=opener, sleeper=delays.append, jitter=lambda: 0)
    body, _headers = provider._request(provider.market_url)
    assert body == b"ok"
    assert len(calls) == 2
    assert delays == [1]


def test_provider_stops_after_three_failed_timeout_attempts():
    calls = []
    delays = []

    def opener(_request, timeout):
        calls.append(timeout)
        raise TimeoutError("timeout")

    provider = OpenDataProvider(opener=opener, sleeper=delays.append, jitter=lambda: 0)
    with pytest.raises(ProviderFailure) as raised:
        provider._request(provider.market_url)
    assert raised.value.code == "UPSTREAM_TIMEOUT"
    assert len(calls) == 3
    assert delays == [1, 2]


@pytest.mark.parametrize("status, expected_code, expected_calls", [
    (401, "UPSTREAM_AUTH_ERROR", 1),
    (403, "UPSTREAM_AUTH_ERROR", 1),
    (500, "UPSTREAM_HTTP_ERROR", 3),
])
def test_provider_bounds_authorization_and_server_error_retries(status, expected_code, expected_calls):
    calls = []
    headers = Message()

    def opener(request, timeout):
        calls.append(timeout)
        raise HTTPError(request.full_url, status, "fixture", headers, None)

    provider = OpenDataProvider(opener=opener, sleeper=lambda _delay: None, jitter=lambda: 0)
    with pytest.raises(ProviderFailure) as raised:
        provider._request(provider.market_url)
    assert raised.value.code == expected_code
    assert len(calls) == expected_calls


def test_provider_429_stops_immediate_retries_and_parses_retry_after():
    calls = []
    headers = Message()
    headers["Retry-After"] = "120"

    def opener(_request, timeout):
        calls.append(timeout)
        raise HTTPError(provider.market_url, 429, "rate limited", headers, None)

    provider = OpenDataProvider(opener=opener, sleeper=lambda _delay: None)
    with pytest.raises(ProviderFailure) as raised:
        provider._request(provider.market_url)
    assert raised.value.code == "UPSTREAM_RATE_LIMITED"
    assert raised.value.retry_after_seconds == 120
    assert len(calls) == 1


def test_retry_after_respects_long_seconds_and_http_dates():
    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    long_seconds = 90 * 24 * 60 * 60
    assert _retry_after_seconds(str(long_seconds), now=now) == long_seconds
    http_date = format_datetime(now + timedelta(seconds=long_seconds), usegmt=True)
    assert _retry_after_seconds(http_date, now=now) == long_seconds


@pytest.mark.parametrize("header", [
    "1000000000000000000000", "NaN", "Infinity", "inf", "not-a-date", "0" * 65,
])
def test_retry_after_rejects_non_finite_or_unrepresentable_values(header):
    now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
    assert _retry_after_seconds(header, now=now) is None
