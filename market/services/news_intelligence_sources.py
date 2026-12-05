"""Reviewed source scopes for the independent news collector."""
from dataclasses import dataclass

from market.providers.global_news import FEED_BY_KEY, FeedSpec


@dataclass(frozen=True)
class Source:
    feed: FeedSpec
    kind: str
    display: str
    analysis: bool
    research: bool
    retention: str
    enabled: bool = True
    restriction: str = ""


POLICY_VERSION = "news-intelligence-rights-20261205-v1"
REVIEWED_DATE = "2026-12-05"
# Market and code are a pair. Add reviewed symbols here for monthly-revenue
# capture, rather than extending the shared classifier's vocabulary.
REVENUE_SYMBOLS = {"TWSE": frozenset({"2330"})}
COMPANY_ALIASES = {("TWSE","2330"): ("台積電", "臺積電", "TSMC", "Taiwan Semiconductor Manufacturing")}


def rss(key, kind, *, enabled=True, reason=""):
    original = FEED_BY_KEY[key]
    feed = FeedSpec(original.key, original.name, original.feed_url, original.landing_url,
                    original.terms_url, original.hosts, 1800)
    return Source(feed, kind, "title-link" if enabled else "existing-cache-only",
                  False, False, "title-link" if enabled else "none", enabled, reason)


def bulletin(market, suffix, dataset):
    key = f"{market.lower()}-announcements"
    label = "上市" if market == "TWSE" else "上櫃"
    return Source(FeedSpec(key, f"{label}公司每日重大訊息",
        f"https://mopsfin.twse.com.tw/opendata/t187ap04_{suffix}.csv",
        f"https://data.gov.tw/dataset/{dataset}", "https://data.gov.tw/license",
        ("mopsfin.twse.com.tw",), 86400), market, "title-link", True, True,
        "title-link-and-derived-evidence-hash")


SOURCES = (
    bulletin("TWSE", "L", 18415),
    bulletin("TPEX", "O", 18418),
    Source(FeedSpec("twse-monthly-revenue", "上市公司每月營業收入",
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "https://data.gov.tw/dataset/18420",
        "https://data.gov.tw/license", ("openapi.twse.com.tw",), 86400),
        "monthly_revenue", "derived-facts-link", True, True, "derived-facts-link"),
    rss("federal-reserve", "macro"),
    rss("ecb", "macro"),
    Source(FeedSpec("bls", "美國勞工統計局", "https://www.bls.gov/feed/bls_latest.rss",
        "https://www.bls.gov/feed/", "https://www.bls.gov/bls/linksite.htm",
        ("bls.gov",), 1800), "macro", "title-link", False, False, "title-link"),
    rss("boj", "macro", enabled=False, reason="尚未核對逐篇保存及再顯示範圍"),
    rss("nvidia", "supply_chain", enabled=False, reason="RSS 個人資訊用途未延伸為持續保存及研究權限"),
    Source(FeedSpec("yahoo-stock-rss", "Yahoo 奇摩股市", "https://tw.stock.yahoo.com/rss?s=2330",
        "https://tw.stock.yahoo.com/rss-help", "https://legal.yahoo.com/tw/zh-hant/yahoo/terms/otos/index.html",
        ("tw.stock.yahoo.com",)), "media", "existing-cache-only", False, False, "none",
        False, "原快取照原樣顯示；新增蒐集及分析範圍待核對"),
)
