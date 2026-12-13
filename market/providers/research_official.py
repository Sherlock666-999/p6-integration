"""Bounded, keyless official open-data feeds; no implicit forecast-to-action conversion."""

from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from market.providers.open_data import ProviderFailure, _retry_after_seconds
from market.services.research_total_return import TAIPEI


SOURCES = {
    "twse_total_return": {"url": "https://openapi.twse.com.tw/v1/indicesReport/MFI94U",
        "exchange": "TWSE", "kind": "benchmark_close", "dataset": "https://data.gov.tw/dataset/11871"},
    "twse_2330_monthly_revenue": {"url": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "exchange": "TWSE", "kind": "monthly_revenue_yoy", "dataset": "https://data.gov.tw/dataset/18420"},
    "twse_exright_forecast": {"url": "https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL",
        "exchange": "TWSE", "kind": "exright_forecast", "dataset": "https://data.gov.tw/dataset/89748"},
    "tpex_exright_forecast": {"url": "https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost",
        "exchange": "TPEX", "kind": "exright_forecast", "dataset": "https://data.gov.tw/dataset/11634"},
    "tpex_exright_reference": {"url": "https://www.tpex.org.tw/openapi/v1/tpex_exright_daily",
        "exchange": "TPEX", "kind": "exright_reference", "dataset": "https://data.gov.tw/dataset/11633"},
    "tpex_daily_quotes": {"url": "https://www.tpex.org.tw/web/stock/aftertrading/otc_quotes_no1430/stk_wn1430_result.php?l=zh-tw&o=data&se=EW",
        "exchange":"TPEX","kind":"daily_security_quotes","format":"csv","dataset":"https://data.gov.tw/dataset/11371"},
    "twse_daily_quotes": {"url":"https://www.twse.com.tw/exchangeReport/STOCK_DAY_ALL?response=open_data",
        "exchange":"TWSE","kind":"daily_security_quotes","format":"csv","dataset":"https://data.gov.tw/dataset/11549"},
}
PARSER_VERSION = "official-research-open-data-v1"
LICENSE_URL = "https://data.gov.tw/license"


def source_date(value):
    if not isinstance(value, str):
        raise ValueError("official date must be text")
    raw = value.strip()
    if re.fullmatch(r"\d{7,8}", raw):
        year, month, day = int(raw[:-4]), int(raw[-4:-2]), int(raw[-2:])
    else:
        match = re.fullmatch(r"(\d{3,4})[-/](\d{1,2})[-/](\d{1,2})", raw)
        if not match:
            raise ValueError("unknown official date format")
        year, month, day = map(int, match.groups())
    if year < 1911:
        year += 1911
    if not 1990 <= year <= 2100:
        raise ValueError("official date outside research bounds")
    return date(year, month, day)


def decimal_text(value, *, required=False, positive=False):
    if value is None or isinstance(value, str) and value.strip() in {"", "--", "-", "待公告實際收益分配金額"}:
        if required:
            raise ValueError("official numeric value missing")
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("official numeric values cannot pass through float")
    raw = str(value).strip().replace(",", "")
    if len(raw) > 40 or re.fullmatch(r"\d+(\.\d+)?", raw) is None:
        if required:
            raise ValueError("invalid official numeric text")
        return None
    try:
        number = Decimal(raw)
    except InvalidOperation as error:
        raise ValueError("invalid official decimal") from error
    if not number.is_finite() or number > Decimal("1000000000000") or positive and number <= 0:
        raise ValueError("official number exceeds bounds")
    return format(number, "f")


def raw_text(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)) or len(str(value)) > 512:
        raise ValueError("official retained field must be bounded scalar text")
    return str(value)


def parse_feed(source_key, rows, *, fetched_at):
    source = SOURCES[source_key]
    if fetched_at.utcoffset() is None:
        raise ValueError("official acquisition requires timezone")
    if not isinstance(rows, list) or len(rows) > 10000 or any(not isinstance(row, dict) for row in rows):
        raise ValueError("official feed requires bounded row objects")
    results = []
    identities = set()
    for row in rows:
        if source["kind"] == "benchmark_close":
            day = source_date(row["Date"])
            if datetime.combine(day, time(13, 30), TAIPEI) > fetched_at:
                raise ValueError("official closing index is not completed at acquisition")
            payload = {"event_key": day.isoformat(), "trade_date": day.isoformat(),
                "close": decimal_text(row["TAIEXTotalReturnIndex"], required=True, positive=True),
                "open": None, "return_basis": "total_return_index", "currency": "TWD",
                "reference_market": "TWSE", "missing_reason": "official_feed_has_closing_level_only"}
        elif source["kind"] == "monthly_revenue_yoy":
            if row["公司代號"] != "2330":
                continue
            from market.services.research_snapshot_import import _period_end
            period = _period_end(row["資料年月"], False)
            report_date = source_date(row["出表日期"])
            value = row["營業收入-去年同月增減(%)"]
            if (not isinstance(value, (str, int, Decimal)) or type(value) is bool
                    or re.fullmatch(r"-?\d+(\.\d+)?", str(value).strip()) is None
                    or len(str(value)) > 32 or not period < report_date <= fetched_at.astimezone(TAIPEI).date()):
                raise ValueError("Invalid company monthly revenue value or date")
            payload = dict(event_key="2330:"+period.isoformat(), period_end=period.isoformat(),
                           symbol="2330", month_yoy_pct=format(Decimal(str(value).strip()), "f"),
                           unit="percent", published_at=None)
        else:
            twse = source["exchange"] == "TWSE"
            forecast = source["kind"] == "exright_forecast"
            day = source_date(row["Date"] if twse or not forecast else row["ExRrightsExDividendDate"])
            symbol = row["Code"] if twse else row["SecuritiesCompanyCode"]
            if not isinstance(symbol, str) or re.fullmatch(r"[A-Z0-9]{4,12}", symbol) is None:
                raise ValueError("invalid official security code")
            cash_field = "CashDivdend" if not forecast else "CashDividend"
            payload = {"event_key": symbol+":"+day.isoformat(), "symbol": symbol,
                "effective_date": day.isoformat(), "notice_kind": source["kind"],
                "cash_per_share": decimal_text(row[cash_field]),
                "cash_raw": raw_text(row[cash_field]), "announced_at": None,
                "exright_type_raw": raw_text(row.get("Exdividend" if twse else "ExRrightsExDividend" if forecast else "ExRightsDiviend")),
                "stock_distribution_raw": raw_text(row.get("StockDividendRatio") if forecast else row.get("StockDivdendThousandShares")),
                "subscription_raw": raw_text(row.get("SubscriptionRatio" if twse else "SubscriptionRatioToNewSharesIssued") if forecast else row.get("CashCapitalIncreaseShares")),
                "share_factor": None, "usable_for_total_return": False,
                "status": "scheduled_notice_not_proof_of_execution" if forecast else "reference_quote_not_complete_action_ledger"}
        if payload["event_key"] in identities:
            raise ValueError("duplicate official event identity within feed")
        identities.add(payload["event_key"])
        payload.update(exchange=source["exchange"], source_key=source_key, source=source["url"],
                       parser_version=PARSER_VERSION, dataset=source["dataset"], license_url=LICENSE_URL)
        # Do not persist contact fields, issuer personnel, or other unneeded source columns.
        results.append(payload)
    if source["kind"] == "monthly_revenue_yoy" and len(results) != 1:
        raise ValueError("Expected one scoped 2330 monthly release")
    return results


class OfficialResearchProvider:
    """Exactly one request per invocation; scheduled retry and quotas live in the journal."""
    def __init__(self, *, opener=urlopen, timeout=12):
        self.opener, self.timeout = opener, timeout

    def fetch(self, source_key, *, clock):
        if source_key not in SOURCES:
            raise ValueError("source is not in the reviewed open-data allow-list")
        url = SOURCES[source_key]["url"]
        accept = "text/csv" if SOURCES[source_key].get("format") == "csv" else "application/json"
        try:
            with self.opener(Request(url, headers={"Accept": accept, "User-Agent": "TaiwanMarketObserver/1.0"}), timeout=self.timeout) as response:
                final_url=urlsplit(getattr(response, "geturl", lambda: url)())
                if final_url.scheme!='https' or final_url.hostname != urlsplit(url).hostname:
                    raise ProviderFailure("OFFICIAL_REDIRECT_ORIGIN_CHANGED")
                if not 200 <= response.status < 300:
                    raise ProviderFailure("UPSTREAM_HTTP_ERROR")
                body = response.read(2_000_001)
                disposition=getattr(response,'headers',{}).get('Content-Disposition','')
        except HTTPError as error:
            if error.code == 429:
                raise ProviderFailure("UPSTREAM_RATE_LIMITED", _retry_after_seconds(error.headers.get("Retry-After"))) from None
            raise ProviderFailure("UPSTREAM_AUTH_ERROR" if error.code in {401, 403} else "UPSTREAM_HTTP_ERROR") from None
        except (TimeoutError, URLError, OSError):
            raise ProviderFailure("UPSTREAM_CONNECTION_FAILED") from None
        if len(body) > 2_000_000:
            raise ProviderFailure("UPSTREAM_RESPONSE_TOO_LARGE")
        observed = clock()
        try:
            if SOURCES[source_key].get('format')=='csv':
                from market.providers.research_daily_quotes import parse_tpex_daily_csv,parse_twse_daily_csv
                parsed=(parse_twse_daily_csv(body,fetched_at=observed,content_disposition=disposition)
                    if source_key=='twse_daily_quotes' else parse_tpex_daily_csv(body,fetched_at=observed))
                return {"rows":parsed,"fetched_at":observed,"response_sha256":hashlib.sha256(body).hexdigest(),"http_status":200}
            rows = json.loads(body.decode("utf-8-sig"), parse_float=Decimal,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
            parsed = parse_feed(source_key, rows, fetched_at=observed)
        except (ValueError, TypeError, KeyError, UnicodeError):
            raise ProviderFailure("OFFICIAL_SOURCE_FORMAT_CHANGED") from None
        return {"rows": parsed, "fetched_at": observed,
                "response_sha256": hashlib.sha256(body).hexdigest(), "http_status": 200}
