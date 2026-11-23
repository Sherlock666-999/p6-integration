"""Read Yahoo Taiwan's published per-symbol RSS feed for a private RSS reader."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import re
import xml.etree.ElementTree as ET


FEED_URL = "https://tw.stock.yahoo.com/rss?s={symbol}"
FEED_HELP_URL = "https://tw.stock.yahoo.com/rss-help"
TERMS_URL = "https://legal.yahoo.com/tw/zh-hant/yahoo/terms/otos/index.html"
FEED_TIMEOUT_SECONDS = 10
MAX_FEED_BYTES = 1_000_000
MAX_ITEMS = 40
MAX_ARTICLE_TITLE = 1000
MAX_ARTICLE_SUMMARY = 20_000


@dataclass(frozen=True)
class YahooItem:
    title: str
    summary: str
    original_url: str
    published_at: datetime


class YahooFeedError(Exception):
    def __init__(self, code: str, http_status: int | None = None):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text(value: str | None) -> str:
    if not value:
        return ""
    parser = _Text()
    parser.feed(value)
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _tag_text(parent: ET.Element, tag_name: str) -> str:
    for child in parent:
        if child.tag.rsplit("}", 1)[-1].lower() == tag_name:
            return "".join(child.itertext()).strip()
    return ""


def _parse_date(value: str) -> datetime | None:
    try:
        result = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError, OverflowError):
        return None
    if result is None:
        return None
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)


def parse_feed(document: bytes | str, symbol: str) -> list[YahooItem]:
    if not re.fullmatch(r"\d{4,6}", symbol):
        raise YahooFeedError("INVALID_SYMBOL")
    raw = document.encode("utf-8") if isinstance(document, str) else document
    if len(raw) > MAX_FEED_BYTES:
        raise YahooFeedError("FEED_TOO_LARGE")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, UnicodeError, ValueError):
        raise YahooFeedError("INVALID_FEED") from None

    items = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1].lower() == "item"]
    if not items:
        raise YahooFeedError("EMPTY_FEED")

    parsed: list[YahooItem] = []
    seen_urls: set[str] = set()
    for node in items[:MAX_ITEMS]:
        title = _plain_text(_tag_text(node, "title"))
        summary = _plain_text(_tag_text(node, "description"))
        link = _tag_text(node, "link")
        published_at = _parse_date(_tag_text(node, "pubdate"))
        parts = urlsplit(link)
        if (
            not title
            or len(title) > MAX_ARTICLE_TITLE
            or len(summary) > MAX_ARTICLE_SUMMARY
            or not published_at
            or parts.scheme != "https"
            or parts.hostname != "tw.stock.yahoo.com"
            or not parts.path.startswith("/news/")
            or parts.query
            or parts.fragment
            or link in seen_urls
        ):
            continue
        seen_urls.add(link)
        parsed.append(YahooItem(title, summary, link, published_at))
    if not parsed:
        raise YahooFeedError("NO_VALID_ITEMS")
    return parsed


def fetch_feed(
    symbol: str, *, etag: str = "", last_modified: str = ""
) -> tuple[list[YahooItem], int, str, str]:
    if not re.fullmatch(r"\d{4,6}", symbol):
        raise YahooFeedError("INVALID_SYMBOL")
    headers = {
        "User-Agent": "TaiwanStockObserver/1.1 (private non-commercial RSS reader)",
        "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    request = Request(FEED_URL.format(symbol=symbol), headers=headers)
    try:
        with urlopen(request, timeout=FEED_TIMEOUT_SECONDS) as response:
            status = response.status
            payload = response.read(MAX_FEED_BYTES + 1)
            response_etag = response.headers.get("ETag", "")
            response_modified = response.headers.get("Last-Modified", "")
    except HTTPError as exc:
        if exc.code == 304:
            return [], 304, etag, last_modified
        raise YahooFeedError(f"HTTP_{exc.code}", exc.code) from None
    except (TimeoutError, URLError, OSError):
        raise YahooFeedError("SOURCE_UNAVAILABLE") from None
    if status != 200:
        raise YahooFeedError(f"HTTP_{status}", status)
    return parse_feed(payload, symbol), status, response_etag, response_modified
