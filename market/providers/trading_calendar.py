"""Official annual TWSE/TPEx cash-equity holiday schedules, no API key required."""

from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from django.core.cache import cache


_TAIPEI = ZoneInfo("Asia/Taipei")
_TWSE_URL = "https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule"
_TPEX_URL = "https://www.tpex.org.tw/storage/zh-tw/web/bulletin/trading_date/trading_date_{roc_year}.htm"
PARSER_VERSION = "official-calendar-v4-scoped-settlement-sentence"


class TradingCalendarError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _tpex_date(year, month, day):
    try:
        return date(year, int(month), int(day))
    except (ValueError, OverflowError) as exc:
        raise TradingCalendarError("TPEX_CALENDAR_FORMAT_ERROR") from exc


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self._row = None
        self._cell = None
        self._spans = {}

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
            attributes = dict(attrs)
            self._colspan = int(attributes.get("colspan", "1"))
            self._rowspan = int(attributes.get("rowspan", "1"))
            if not 1 <= self._colspan <= 16 or not 1 <= self._rowspan <= 366:
                raise ValueError("Calendar table span exceeds bounds")
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append((" ".join("".join(self._cell).split()), self._colspan, self._rowspan))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            grid = {column: value for column, (_, value) in self._spans.items()}
            following = {column: (remaining - 1, value) for column, (remaining, value) in self._spans.items()
                         if remaining > 1}
            column = 0
            for value, width, height in self._row:
                while column in grid:
                    column += 1
                if column + width > 16 or any(index in grid for index in range(column, column + width)):
                    raise ValueError("Calendar table columns overlap")
                for index in range(column, column + width):
                    grid[index] = value
                    if height > 1:
                        following[index] = (height - 1, value)
                column += width
            if grid:
                self.rows.append([grid.get(index, "") for index in range(max(grid) + 1)])
            if len(self.rows) > 2000:
                raise ValueError("Calendar table row budget exceeded")
            self._spans = following
            self._row = None
        elif tag == "table":
            self._spans = {}

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _twse_schedule(year, opener=None, now=None):
    opener = opener or urlopen
    url = f"{_TWSE_URL}?{urlencode({'response': 'json', 'date': f'{year}0101'})}"
    try:
        response = opener(Request(url, headers={"User-Agent": "TaiwanMarketObserver/1.0"}), timeout=10)
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise TradingCalendarError("CALENDAR_TOO_LARGE")
        payload = json.loads(body.decode("utf-8"))
    except TradingCalendarError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, UnicodeError) as exc:
        raise TradingCalendarError("TWSE_CALENDAR_UNAVAILABLE") from exc
    if (not isinstance(payload, dict) or payload.get("stat", "").lower() != "ok"
            or payload.get("queryYear") != year or not isinstance(payload.get("data"), list)):
        raise TradingCalendarError("TWSE_CALENDAR_FORMAT_ERROR")
    closures = set()
    for row in payload["data"]:
        if not isinstance(row, list) or len(row) < 2 or not isinstance(row[0], str):
            raise TradingCalendarError("TWSE_CALENDAR_FORMAT_ERROR")
        try:
            event_date = date.fromisoformat(row[0])
        except ValueError as exc:
            raise TradingCalendarError("TWSE_CALENDAR_FORMAT_ERROR") from exc
        if event_date.year != year:
            continue
        name = str(row[1])
        if "開始交易" not in name and "最後交易" not in name:
            closures.add(event_date)
        # Older annual JSON repeats the 'last trading day' label on settlement
        # days. The explicit no-trading description takes precedence over it.
        note = ' '.join(str(value) for value in row[2:])
        if '市場無交易' in note:
            clauses=[part.strip() for part in re.split(r'[。.!！？\r\n]+',note) if '市場無交易' in part]
            if len(clauses)!=1:
                raise TradingCalendarError('TWSE_CALENDAR_AMBIGUOUS_SETTLEMENT_NOTE')
            note=clauses[0]
            dates = re.findall(r'(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*日', note)
            if (not dates or '結算' not in note
                    or any(word in note for word in ('開始交易','最後交易','恢復交易','至','到'))
                    or len(re.findall(r'\d+\s*日',note)) != len(dates)):
                raise TradingCalendarError('TWSE_CALENDAR_AMBIGUOUS_SETTLEMENT_NOTE')
            try:
                closures.update(date(year,int(month),int(day)) for month,day in dates)
            except ValueError as exc:
                raise TradingCalendarError('TWSE_CALENDAR_FORMAT_ERROR') from exc
    if len(payload["data"]) < 10:
        raise TradingCalendarError("TWSE_CALENDAR_FORMAT_ERROR")
    return _calendar_payload("TWSE", year, url, closures, now)


def _tpex_schedule(year, opener=None, now=None):
    opener = opener or urlopen
    roc_year = year - 1911
    url = _TPEX_URL.format(roc_year=roc_year)
    try:
        response = opener(Request(url, headers={"User-Agent": "TaiwanMarketObserver/1.0"}), timeout=10)
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise TradingCalendarError("CALENDAR_TOO_LARGE")
        html = body.decode("utf-8")
    except TradingCalendarError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError) as exc:
        raise TradingCalendarError("TPEX_CALENDAR_UNAVAILABLE") from exc
    if f"{roc_year}年" not in html or "開（休）市日期表" not in html:
        raise TradingCalendarError("TPEX_CALENDAR_FORMAT_ERROR")
    parser = _TableParser()
    try:
        parser.feed(html)
    except (ValueError, TypeError) as exc:
        raise TradingCalendarError("TPEX_CALENDAR_FORMAT_ERROR") from exc
    closures = set()
    rows_seen = 0
    for row in parser.rows:
        if len(row) < 2:
            continue
        name, date_cell = row[0], row[1]
        # The same page also lists the international-bond system; its last
        # trading day and settlement-only dates are not cash-stock closures.
        if "國際債券" in name:
            continue
        if "日期" in name and "名稱" in name:
            continue
        dates = re.findall(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*日", date_cell)
        for month_text, day_text in dates:
            rows_seen += 1
            event_date = _tpex_date(year, month_text, day_text)
            if "開始交易" not in name and "最後交易" not in name:
                closures.add(event_date)
        if "股票交易系統最後交易日" in name:
            note = " ".join(row[2:])
            if "市場無交易" in note:
                note_dates = re.findall(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*日", note)
                if (not note_dates or "結算" not in note
                        or any(word in note for word in ("開始交易", "最後交易", "恢復交易", "至", "到"))
                        or len(re.findall(r"\d+\s*日", note)) != len(note_dates)):
                    raise TradingCalendarError("TPEX_CALENDAR_AMBIGUOUS_SETTLEMENT_NOTE")
                closures.update(_tpex_date(year, month, day) for month, day in note_dates)
    if rows_seen < 10:
        raise TradingCalendarError("TPEX_CALENDAR_FORMAT_ERROR")
    return _calendar_payload("TPEX", year, url, closures, now)


def _calendar_payload(exchange, year, url, closures, now=None):
    fetched = (now or datetime.now(_TAIPEI)).astimezone(_TAIPEI)
    return {
        "exchange": exchange,
        "year": year,
        "source": "TWSE OpenAPI annual schedule" if exchange == "TWSE" else "TPEx annual schedule",
        "source_url": url,
        "fetched_at": fetched.isoformat(),
        "closed_dates": sorted(value.isoformat() for value in closures),
        "parser_version": PARSER_VERSION,
    }


def official_calendar(exchange, year, *, opener=None, now=None, force=False):
    if exchange not in {"TWSE", "TPEX"} or type(year) is not int or not 2000 <= year <= 2100:
        raise TradingCalendarError("INVALID_CALENDAR_REQUEST")
    cache_key = f"official-equity-calendar:{PARSER_VERSION}:{exchange}:{year}"
    failure_key = cache_key + ":failed"
    opener = opener or urlopen
    cached = cache.get(cache_key)
    if cached and not force:
        fetched = datetime.fromisoformat(cached["fetched_at"])
        current = (now or datetime.now(_TAIPEI)).astimezone(_TAIPEI)
        if current - fetched < timedelta(days=1):
            return cached
    if cache.get(failure_key) and not force:
        raise TradingCalendarError("CALENDAR_RECENTLY_FAILED")
    try:
        result = _twse_schedule(year, opener, now) if exchange == "TWSE" else _tpex_schedule(year, opener, now)
    except TradingCalendarError:
        cache.set(failure_key, True, timeout=60)
        raise
    cache.set(cache_key, result, timeout=7 * 24 * 60 * 60)
    cache.delete(failure_key)
    return result


def session_dates(calendar):
    year = calendar["year"]
    closed = {date.fromisoformat(value) for value in calendar["closed_dates"]}
    day = date(year, 1, 1)
    result = []
    while day.year == year:
        if day.weekday() < 5 and day not in closed:
            result.append(day)
        day += timedelta(days=1)
    return result
