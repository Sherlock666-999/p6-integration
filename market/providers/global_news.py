"""Anonymous official RSS/Atom readers for the personal news panel."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import re
import xml.etree.ElementTree as ET


USER_AGENT = "TaiwanStockObserver/1.1 (+personal non-commercial RSS reader)"
FEED_TIMEOUT_SECONDS = 12
DETAIL_TIMEOUT_SECONDS = 8
MAX_FEED_BYTES = 1_500_000
MAX_ITEM_COUNT = 60


@dataclass(frozen=True)
class FeedSpec:
    key: str
    name: str
    feed_url: str
    landing_url: str
    terms_url: str
    hosts: tuple[str, ...]
    interval_seconds: int = 900


@dataclass(frozen=True)
class FeedItem:
    source_key: str
    source_name: str
    title: str
    original_url: str
    external_id: str
    published_at: datetime | None
    source_text: str


FEEDS = (
    FeedSpec(
        "federal-reserve",
        "美國聯準會",
        "https://www.federalreserve.gov/feeds/press_monetary.xml",
        "https://www.federalreserve.gov/feeds/feeds.htm",
        "https://www.federalreserve.gov/disclaimer.htm",
        ("federalreserve.gov",),
    ),
    FeedSpec(
        "ecb",
        "歐洲中央銀行",
        "https://www.ecb.europa.eu/rss/press.html",
        "https://www.ecb.europa.eu/home/html/rss.en.html",
        "https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html",
        ("ecb.europa.eu",),
    ),
    FeedSpec(
        "boj",
        "日本銀行",
        "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "https://www.boj.or.jp/en/tips.htm",
        "https://www.boj.or.jp/en/copyright.htm",
        ("boj.or.jp",),
    ),
    FeedSpec(
        "nvidia",
        "NVIDIA 投資人關係新聞室",
        "https://nvidianews.nvidia.com/cats/press_release.xml",
        "https://investor.nvidia.com/investor-resources/rss/default.aspx",
        "https://www.nvidia.com/en-us/about-nvidia/rss/",
        ("nvidianews.nvidia.com", "investor.nvidia.com"),
    ),
)

FEED_BY_KEY = {feed.key: feed for feed in FEEDS}


class FeedError(Exception):
    def __init__(self, code: str, http_status: int | None = None):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _text(value: str | None) -> str:
    if not value:
        return ""
    parser = _PlainText()
    parser.feed(value)
    return re.sub(r"\s+", " ", parser.result()).strip()


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())

    def result(self) -> str:
        return " ".join(self.parts)


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element.iter() if _local_name(child.tag) == name]


def _child_text(element: ET.Element, names: set[str]) -> str:
    for child in element.iter():
        if _local_name(child.tag) in names:
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return ""


def _trusted_https_url(value: str, spec: FeedSpec) -> bool:
    parts = urlsplit(value)
    host = (parts.hostname or "").lower().rstrip(".")
    return parts.scheme.lower() == "https" and any(
        host == allowed or host.endswith("." + allowed) for allowed in spec.hosts
    )


def _safe_url(raw_url: str, feed_url: str, spec: FeedSpec) -> str:
    url = urljoin(feed_url, raw_url.strip())
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme.lower() == "http" and host.endswith("boj.or.jp"):
        parts = parts._replace(scheme="https")
        url = urlunsplit(parts)
        parts = urlsplit(url)
    if not _trusted_https_url(url, spec):
        raise FeedError("UNTRUSTED_ARTICLE_LINK")
    return urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))


def parse_feed(payload: bytes, spec: FeedSpec, *, include_source_text: bool = True) -> list[FeedItem]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise FeedError("INVALID_XML") from exc

    nodes = [element for element in root.iter() if _local_name(element.tag) in {"item", "entry"}]
    items: list[FeedItem] = []
    seen: set[str] = set()
    for node in nodes[:MAX_ITEM_COUNT]:
        title = _text(_child_text(node, {"title"}))[:500]
        if not title:
            continue
        raw_link = ""
        for element in node.iter():
            if _local_name(element.tag) != "link":
                continue
            rel = element.attrib.get("rel", "alternate").lower()
            candidate = element.attrib.get("href") or "".join(element.itertext())
            if candidate.strip() and rel in {"alternate", ""}:
                raw_link = candidate.strip()
                break
        raw_link = raw_link or _child_text(node, {"guid", "id"})
        if not raw_link:
            continue
        try:
            article_url = _safe_url(raw_link, spec.feed_url, spec)
        except FeedError:
            continue
        url_hash = article_url.lower()
        if url_hash in seen:
            continue
        seen.add(url_hash)
        published_at = _date(_child_text(node, {"pubdate", "published", "updated", "date", "issued"}))
        source_parts = [
            _text("".join(element.itertext()))
            for element in node.iter()
            if _local_name(element.tag) in {"description", "summary", "encoded", "content"}
        ] if include_source_text else []
        source_text = " ".join(part for part in source_parts if part)[:8000]
        items.append(FeedItem(spec.key, spec.name, title, article_url, raw_link.strip(), published_at, source_text))
    items.sort(key=lambda item: item.published_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items


def fetch_feed(
    spec: FeedSpec,
    *,
    etag: str = "",
    last_modified: str = "",
) -> tuple[list[FeedItem], int, str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    request = Request(spec.feed_url, headers=headers)
    try:
        with urlopen(request, timeout=FEED_TIMEOUT_SECONDS) as response:
            if not _trusted_https_url(response.geturl(), spec):
                raise FeedError("UNTRUSTED_FEED_REDIRECT", response.status)
            body = response.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                raise FeedError("FEED_TOO_LARGE", response.status)
            return (
                parse_feed(body, spec),
                response.status,
                response.headers.get("ETag", "")[:500],
                response.headers.get("Last-Modified", "")[:200],
            )
    except HTTPError as exc:
        if exc.code == 304:
            return [], 304, etag, last_modified
        raise FeedError(f"HTTP_{exc.code}", exc.code) from exc
    except (TimeoutError, URLError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        code = "SOURCE_TIMEOUT" if isinstance(reason or exc, TimeoutError) else "SOURCE_UNAVAILABLE"
        raise FeedError(code) from exc


class _ArticleText(HTMLParser):
    _ignored = {"script", "style", "nav", "footer", "header", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.body_depth = 0
        self.parts: list[str] = []
        self.description = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag in self._ignored:
            self.skip += 1
        if tag == "body":
            self.body_depth += 1
        if tag == "meta" and values.get("name", "").lower() in {"description", "og:description"}:
            self.description = values.get("content", "")[:2000]

    def handle_endtag(self, tag: str) -> None:
        if tag in self._ignored and self.skip:
            self.skip -= 1
        if tag == "body" and self.body_depth:
            self.body_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip and self.body_depth and data.strip() and len(" ".join(self.parts)) < 4000:
            self.parts.append(data.strip())

    def result(self) -> str:
        body = re.sub(r"\s+", " ", " ".join(self.parts)).strip()
        description = _text(self.description)
        return body[:4000] if body and len(body) > len(description) + 40 else description or body[:4000]


def fetch_article_summary(item: FeedItem, spec: FeedSpec) -> str:
    if not _trusted_https_url(item.original_url, spec):
        return ""
    parts = urlsplit(item.original_url)
    if parts.path.lower().endswith(".pdf"):
        return ""
    request = Request(item.original_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    try:
        with urlopen(request, timeout=DETAIL_TIMEOUT_SECONDS) as response:
            if not _trusted_https_url(response.geturl(), spec):
                return ""
            if "html" not in response.headers.get("Content-Type", "").lower():
                return ""
            body = response.read(350_000)
        parser = _ArticleText()
        parser.feed(body.decode("utf-8", errors="replace"))
        return parser.result()
    except (HTTPError, TimeoutError, URLError, OSError, ValueError):
        return ""
