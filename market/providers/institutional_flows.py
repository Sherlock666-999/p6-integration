"""Official TWSE and TPEx daily institutional net-share data adapters."""

from dataclasses import dataclass
from datetime import date
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class InstitutionalFlowError(Exception):
    def __init__(self, code, http_status=None):
        self.code = code
        self.http_status = http_status
        super().__init__(code)


@dataclass(frozen=True)
class InstitutionalFlowRow:
    exchange: str
    symbol: str
    trade_date: date
    foreign_net_shares: int
    trust_net_shares: int
    dealer_net_shares: int
    source: str
    source_url: str


class OfficialInstitutionalFlowProvider:
    twse_url = "https://www.twse.com.tw/rwd/zh/fund/T86"
    tpex_url = "https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php"
    timeout = 12
    max_body = 24_000_000

    def __init__(self, *, opener=None, timeout=None):
        self.opener = opener or urlopen
        if timeout is not None:
            self.timeout = timeout

    def fetch_twse(self, trade_date):
        date_value = trade_date.strftime("%Y%m%d")
        params = {"date": date_value, "selectType": "ALLBUT0999", "response": "json"}
        url = f"{self.twse_url}?{urlencode(params)}"
        payload = self._json(url, referer="https://www.twse.com.tw/zh/trading/foreign/t86.html")
        if not isinstance(payload, dict) or payload.get("stat", "").lower() != "ok":
            raise InstitutionalFlowError("NO_DATA_FOR_DATE")
        fields, rows = payload.get("fields"), payload.get("data")
        if not isinstance(fields, list) or not isinstance(rows, list):
            raise InstitutionalFlowError("UPSTREAM_FORMAT_ERROR")
        indexes = _twse_column_indexes(fields)
        actual_date = _parse_twse_date(payload.get("date")) or trade_date
        results = []
        for row in rows:
            if not isinstance(row, list) or len(row) < len(fields):
                continue
            symbol = str(row[0]).strip()
            if not re.fullmatch(r"[A-Za-z0-9]{1,12}", symbol):
                continue
            results.append(InstitutionalFlowRow(
                "TWSE", symbol, actual_date,
                _signed_int(row[indexes["foreign"]]),
                _signed_int(row[indexes["trust"]]),
                sum(_signed_int(row[index]) for index in indexes["dealer"]),
                "TWSET86", url,
            ))
        if not results:
            raise InstitutionalFlowError("UPSTREAM_EMPTY_DATA")
        return results, 200

    def fetch_tpex(self, trade_date):
        roc_date = f"{trade_date.year - 1911}/{trade_date.month:02d}/{trade_date.day:02d}"
        params = {"l": "zh-tw", "o": "json", "d": roc_date, "s": "0,asc"}
        url = f"{self.tpex_url}?{urlencode(params)}"
        payload = self._json(url, referer="https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge.php?l=zh-tw")
        return _parse_tpex_payload(payload, trade_date, url), 200

    def _json(self, url, *, referer):
        request = Request(url, headers={
            "Accept": "application/json,text/plain,*/*",
            "User-Agent": "Mozilla/5.0 (compatible; StockObservationRoom/1.0)",
            "Referer": referer,
        })
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 300:
                    raise InstitutionalFlowError("UPSTREAM_HTTP_ERROR", status)
                body = response.read(self.max_body + 1)
            if len(body) > self.max_body:
                raise InstitutionalFlowError("UPSTREAM_RESPONSE_TOO_LARGE", 200)
            return json.loads(body.decode("utf-8-sig"))
        except HTTPError as exc:
            raise InstitutionalFlowError("UPSTREAM_HTTP_ERROR", exc.code) from None
        except (TimeoutError, URLError, OSError):
            raise InstitutionalFlowError("UPSTREAM_TIMEOUT") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InstitutionalFlowError("UPSTREAM_FORMAT_ERROR") from None


def _clean_field(value):
    return re.sub(r"\s+", "", str(value or "").replace("<br>", "").replace("</br>", ""))


def _twse_column_indexes(fields):
    names = [_clean_field(field) for field in fields]
    foreign = next((i for i, name in enumerate(names)
                    if "外陸資買賣超股數" in name and "不含外資自營商" in name), None)
    trust = next((i for i, name in enumerate(names) if name.startswith("投信買賣超股數")), None)
    dealer = [i for i, name in enumerate(names)
              if "自營商買賣超股數" in name and "外資自營商" not in name
              and ("自行買賣" in name or "避險" in name)]
    if foreign is None or trust is None or not dealer:
        raise InstitutionalFlowError("UPSTREAM_FIELDS_CHANGED")
    return {"foreign": foreign, "trust": trust, "dealer": dealer}


def _signed_int(value):
    if value is None or str(value).strip() in {"", "--", "—"}:
        return 0
    text = str(value).strip().replace(",", "").replace("+", "")
    if not re.fullmatch(r"-?\d+", text):
        raise InstitutionalFlowError("UPSTREAM_FORMAT_ERROR")
    return int(text)


def _parse_twse_date(value):
    if not isinstance(value, str):
        return None
    text = value.strip().replace("/", "")
    if len(text) == 8 and text.isdigit():
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    if len(text) == 7 and text.isdigit():
        return date(int(text[:3]) + 1911, int(text[3:5]), int(text[5:7]))
    return None


def _parse_roc_date(value, fallback):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 7:
        return date(int(digits[:3]) + 1911, int(digits[3:5]), int(digits[5:7]))
    if len(digits) == 8 and digits.startswith("20"):
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8]))
    return fallback


def _parse_tpex_payload(payload, expected_date, url):
    if isinstance(payload, list):
        return _parse_tpex_openapi(payload, expected_date, url)
    if not isinstance(payload, dict) or str(payload.get("stat", "")).lower() != "ok":
        raise InstitutionalFlowError("NO_DATA_FOR_DATE")
    tables = payload.get("tables")
    if not isinstance(tables, list) or not tables or not isinstance(tables[0], dict):
        raise InstitutionalFlowError("UPSTREAM_FORMAT_ERROR")
    table = tables[0]
    actual_date = _parse_roc_date(table.get("date") or payload.get("date"), expected_date)
    if actual_date != expected_date:
        raise InstitutionalFlowError("UPSTREAM_DATE_MISMATCH")
    raw_rows = table.get("data")
    if not isinstance(raw_rows, list):
        raise InstitutionalFlowError("UPSTREAM_FORMAT_ERROR")
    result = []
    for raw in raw_rows:
        if isinstance(raw, list) and len(raw) >= 23:
            symbol = str(raw[0]).strip()
            foreign, trust, dealer = raw[4], raw[13], raw[22]
        elif isinstance(raw, str):
            match = re.match(r"^\s*([A-Za-z0-9]{1,12})\s+", raw)
            numbers = re.findall(r"(?<![\w])(?:-?\d[\d,]*|--)(?!\w)", raw[match.end():] if match else "")
            if not match or len(numbers) < 22:
                continue
            symbol = match.group(1)
            foreign, trust, dealer = numbers[2], numbers[11], numbers[20]
        else:
            continue
        # TPEx publishes foreign ex-dealer, foreign dealer, foreign total, trust,
        # dealer self/hedge and dealer total. Use disjoint categories only.
        if not re.fullmatch(r"[A-Za-z0-9]{1,12}", symbol):
            continue
        result.append(InstitutionalFlowRow(
            "TPEX", symbol, actual_date, _signed_int(foreign), _signed_int(trust),
            _signed_int(dealer), "TPEX3Insti", url,
        ))
    if not result:
        raise InstitutionalFlowError("UPSTREAM_EMPTY_DATA")
    return result


def _parse_tpex_openapi(rows, expected_date, url):
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        actual_date = _parse_roc_date(row.get("Date"), expected_date)
        if actual_date != expected_date:
            continue
        foreign = _first_matching(row, ("Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference",
                                        "Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Total Net"))
        trust = _first_matching(row, ("SecuritiesInvestmentTrustCompanies-Difference",))
        dealer = _first_matching(row, ("Dealers-Difference",))
        symbol = str(row.get("SecuritiesCompanyCode", "")).strip()
        if not symbol or foreign is None or trust is None or dealer is None:
            continue
        result.append(InstitutionalFlowRow("TPEX", symbol, actual_date,
                                           _signed_int(foreign), _signed_int(trust), _signed_int(dealer),
                                           "TPEXOpenAPI", url))
    if not result:
        raise InstitutionalFlowError("UPSTREAM_EMPTY_DATA")
    return result


def _first_matching(row, candidates):
    for key in candidates:
        if key in row:
            return row[key]
    return None
