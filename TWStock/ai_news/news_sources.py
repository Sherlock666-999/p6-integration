"""Only approved official metadata may leave the local system."""

from datetime import datetime, timedelta
from hashlib import sha256
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import unicodedata

from .config import STOCKS, TW

DOMAINS = ("federalreserve.gov", "bls.gov", "bea.gov", "commerce.gov", "bis.gov",
           "sec.gov", "openapi.twse.com.tw", "mops.twse.com.tw", "tpex.org.tw", "moea.gov.tw")
LOCAL = {"Federal Reserve": "federalreserve.gov", "MOPS": "mops.twse.com.tw"}


class PublicationMeta(HTMLParser):
    """Use only explicitly labelled, timezone-aware publication metadata."""

    def __init__(self):
        super().__init__()
        self.dates = set()

    def handle_starttag(self, tag, attributes):
        if tag != "meta":
            return
        fields = dict(attributes)
        name = fields.get("property") or fields.get("name")
        if name not in ("article:published_time", "datePublished"):
            return
        try:
            stamp = datetime.fromisoformat((fields.get("content") or "").replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                self.dates.add(stamp.astimezone(TW))
        except ValueError:
            pass


def verify_search_dates(rows, cutoff):
    import httpx

    # Only official domains already screened by canonical(). No redirects or article storage.
    checked = {}
    with httpx.Client(timeout=3, follow_redirects=False, trust_env=False,
                      headers={"User-Agent": "TWStock-News-AI/1.0", "Accept": "text/html"}) as client:
        for row in rows:
            url = row["url"]
            host = urlsplit(url).hostname
            if host == "sec.gov" or host.endswith(".sec.gov"):
                continue
            if url not in checked:
                if len(checked) >= 6:
                    continue
                checked[url] = None
                try:
                    with client.stream("GET", url) as response:
                        if response.status_code != 200 or "text/html" not in response.headers.get("content-type", ""):
                            continue
                        parser = PublicationMeta()
                        for chunk in response.iter_bytes(chunk_size=8192):
                            parser.feed(chunk.decode("utf-8", errors="replace"))
                            if parser.dates or parser.getpos()[0] > 400:
                                break
                            if response.num_bytes_downloaded >= 65536:
                                break
                        if len(parser.dates) == 1:
                            checked[url] = next(iter(parser.dates))
                except httpx.HTTPError:
                    continue
            published = checked[url]
            if published and published <= cutoff:
                row.update(published_at=published.isoformat(), time_evidence="official_html_meta")
    return rows


def canonical(url, domains=DOMAINS):
    try:
        p = urlsplit(url or "")
        host = p.hostname
        if (p.scheme != "https" or not host or p.username or p.password or
            p.port not in (None, 443) or not any(host == d or host.endswith("." + d) for d in domains)):
            return None
        if any(c.isspace() or c == "\\" for c in url):
            return None
        query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not k.startswith("utm_")))
        return urlunsplit(("https", host, p.path or "/", query, ""))
    except ValueError:
        return None


def title_key(title):
    return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", title).casefold())


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def local_sources(cutoff):
    from application import create_app
    from application.db import query

    with create_app().app_context():
        rows = query("""SELECT id,stock_id,title,link,source,published_at FROM news
                        WHERE source IN ('MOPS','Federal Reserve')
                          AND published_at BETWEEN %s AND %s
                        ORDER BY published_at DESC,id DESC LIMIT 100""",
                     ((cutoff - timedelta(hours=72)).replace(tzinfo=None), cutoff.replace(tzinfo=None)))
    out = []
    for row in rows:
        url = canonical(row["link"], (LOCAL[row["source"]],))
        if not url or not row["title"].strip():
            continue
        out.append(dict(title=row["title"][:180], url=url, provider=row["source"],
                        published_at=row["published_at"].replace(tzinfo=TW).isoformat(),
                        time_evidence="official_feed", fetched_at=cutoff.isoformat(),
                        fetched_at_kind="local_cache_read", stock=row["stock_id"] if row["stock_id"] in STOCKS else None,
                        fact=row["title"][:180], identity=str(row["id"])))
    return out


def search_sources(response, cutoff):
    """Bind each evidence line to its API returned citation, never to model-written URLs."""
    out = []
    for item in response.output:
        for part in getattr(item, "content", []):
            body = getattr(part, "text", "")
            for citation in getattr(part, "annotations", []):
                if citation.type != "url_citation":
                    continue
                url = canonical(citation.url)
                if not url:
                    continue
                start = body.rfind("\n", 0, citation.start_index) + 1
                fact = body[start:citation.start_index].strip(" -|")
                if not fact:
                    continue
                out.append(dict(title=(citation.title or urlsplit(url).hostname)[:180], url=url,
                                provider=urlsplit(url).hostname, published_at=None,
                                time_evidence="unverified", fetched_at=cutoff.isoformat(),
                                fetched_at_kind="web_search_response", stock=None,
                                fact=fact[:420], identity=url))
    return out


def select_sources(rows, cutoff):
    picked, excluded, names, urls = [], [], set(), set()
    for row in rows:
        published = datetime.fromisoformat(row["published_at"]) if row["published_at"] else None
        if published and not timedelta(0) <= cutoff - published <= timedelta(hours=72):
            excluded.append(dict(url=row["url"], reason="outside_publication_window"))
            continue
        link = (row["url"], row["identity"]) if row["provider"] == "MOPS" else row["url"]
        name = title_key(row["title"])
        if not name or name in names or link in urls:
            excluded.append(dict(url=row["url"], reason="duplicate"))
            continue
        if len(picked) >= 32:
            excluded.append(dict(url=row["url"], reason="context_limit"))
            continue
        picked.append(dict(row, id=f"S{len(picked) + 1}", content_hash=digest(row["fact"]),
                           freshness=("unknown" if not row["published_at"] else
                                      "24h" if cutoff - datetime.fromisoformat(row["published_at"]) <= timedelta(hours=24)
                                      else "72h")))
        names.add(name)
        urls.add(link)
    return picked, excluded
