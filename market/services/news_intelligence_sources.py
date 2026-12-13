"""Reviewed source scopes for the independent news collector."""
from dataclasses import dataclass

from market.providers.global_news import FEED_BY_KEY, FeedSpec
from market.services.bls_research_facts import SERIES
from market.services.fed_policy_facts import SOURCE_KEY as FOMC_KEY
from market.services.sec_edgar_facts import ISSUERS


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
    windows: tuple[str,...] = ()


POLICY_VERSION = "news-intelligence-rights-v4"
REVIEWED_DATE = "2026-12-06"
# Market and code are a pair. Add reviewed symbols here for monthly-revenue
# capture, rather than extending the shared classifier's vocabulary.
COMPANY_ALIASES = {
    ("TWSE", "2330"): ("台積電", "臺積電", "TSMC", "Taiwan Semiconductor Manufacturing"),
    ("TWSE", "2303"): ("聯電", "聯華電子", "UMC", "United Microelectronics"),
    ("TWSE", "6770"): ("力積電", "力晶積成電子製造", "PSMC", "Powerchip Semiconductor Manufacturing"),
    ("TWSE", "2454"): ("聯發科", "聯發科技", "MediaTek"),
    ("TWSE", "3711"): ("日月光投控", "日月光投資控股", "ASE Technology Holding"),
}
REVENUE_SYMBOLS = {"TWSE": frozenset(s for market, s in COMPANY_ALIASES if market == "TWSE")}


def rss(key, kind, *, enabled=True, reason="", interval=1800):
    original = FEED_BY_KEY[key]
    feed = FeedSpec(original.key, original.name, original.feed_url, original.landing_url,
                    original.terms_url, original.hosts, interval)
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
    Source(FeedSpec("mops-live-rss","公開資訊觀測站重大訊息 RSS",
        "https://mopsov.twse.com.tw/nas/rss/mopsrss201001.xml",
        "https://mopsov.twse.com.tw/","https://www.twse.com.tw/zh/terms/rss.html",
        ("mopsov.twse.com.tw",),300), "mops_reader","title-link",False,False,"reader-index",
        restriction="本機 RSS 閱讀用，保留標題與官方連結，排除於模型研究。每 5 分鐘檢查，發布端未承諾更新頻率。"),
    Source(FeedSpec("twse-monthly-revenue", "上市公司每月營業收入",
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "https://data.gov.tw/dataset/18420",
        "https://data.gov.tw/license", ("openapi.twse.com.tw",), 86400),
        "monthly_revenue", "derived-facts-link", True, True, "derived-facts-link"),
    rss("federal-reserve", "macro", interval=900),
    Source(FeedSpec(FOMC_KEY, "Federal Reserve · FOMC target range",
        "https://www.federalreserve.gov/feeds/press_monetary.xml",
        "https://www.federalreserve.gov/feeds/feeds.htm", "https://www.federalreserve.gov/disclaimer.htm",
        ("www.federalreserve.gov",), 900), "fed_fomc", "derived-facts-link", True, True, "derived-facts-link",
        restriction="聯準會官方貨幣政策聲明，僅保留公布利率、變動、來源與時點。",windows=("preopen","evening")),
    *(Source(FeedSpec(f"edgar-{ticker}", f"SEC EDGAR · {issuer.name}",
        f"https://data.sec.gov/submissions/CIK{issuer.cik}.json",
        "https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
        "https://www.sec.gov/about/webmaster-frequently-asked-questions",
        ("data.sec.gov",),300 if ticker=="tsm" else 600),"edgar_submissions","derived-facts-link",
        True,True,"derived-facts-link",
        restriction="需核准真實聯絡身分。僅保留 SEC 結構化申報事實，不留附件內容。",
        windows=("preopen","evening")) for ticker,issuer in ISSUERS.items()),
    rss("ecb", "macro"),
    Source(FeedSpec("bls", "美國勞工統計局", "https://www.bls.gov/feed/bls_latest.rss",
        "https://www.bls.gov/feed/", "https://www.bls.gov/bls/linksite.htm",
        ("bls.gov",), 900), "macro", "title-link", False, False, "title-link"),
    *(Source(FeedSpec(key,f"BLS · {title}",f"https://api.bls.gov/publicAPI/v1/timeseries/data/{series}",
        "https://www.bls.gov/audience/developers.htm","https://www.bls.gov/bls/linksite.htm",
        ("api.bls.gov",),86400),"bls_public_series","derived-facts-link",True,True,"derived-facts-link",
        restriction="美國 BLS 公開資料。盤前最多一次最新序列查詢，研究只使用確認後觀測值。",windows=("preopen",))
      for key,(series,_,title) in SERIES.items()),
    *(
        Source(FeedSpec(f"cna-{key}",f"中央通訊社 · {name}",
            f"https://feeds.feedburner.com/rsscna/{key}","https://www.cna.com.tw/about/rss.aspx",
            "https://www.cna.com.tw/about/rss.aspx",("cna.com.tw",),900),
            kind,"title-link",False,False,"reader-index",
            restriction="中央通訊社授權個人非商業 RSS 使用。僅本機標題、連結及署名；依 feed TTL 每 15 分鐘檢查。")
        for key,name,kind in (("finance","產經證券","company_news"),("technology","科技","supply_chain"))
    ),
    rss("boj", "macro", enabled=False, reason="尚未核對逐篇保存及再顯示範圍"),
    Source(FeedSpec("nvidia-reader","NVIDIA 新聞室",
        "https://nvidianews.nvidia.com/cats/press_release.xml","https://nvidianews.nvidia.com/rss",
        "https://www.nvidia.com/en-us/about-nvidia/rss/",("nvidianews.nvidia.com","investor.nvidia.com"),600),
        "supply_chain","title-link",False,False,"reader-index",
        restriction="NVIDIA 允許個人非商業 RSS 閱讀。本機僅保留標題、來源與連結，每 10 分鐘檢查；排除於模型研究。"),
    Source(FeedSpec("yahoo-stock-rss", "Yahoo 奇摩股市", "https://tw.stock.yahoo.com/rss?s=2330",
        "https://tw.stock.yahoo.com/rss-help", "https://legal.yahoo.com/tw/zh-hant/yahoo/terms/otos/index.html",
        ("tw.stock.yahoo.com",)), "media", "existing-cache-only", False, False, "none",
        False, "原快取照原樣顯示；新增蒐集及分析範圍待核對"),
)
