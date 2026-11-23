from datetime import datetime, timezone
from types import SimpleNamespace
import pytest

from market.providers.yahoo_stock_news import YahooFeedError, parse_feed
from market.services.yahoo_stock_news import _item_key, _publisher_from_summary, assess_yahoo_article
from market.services.stock_industries import INDUSTRIES


def _feed(items: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Yahoo股市</title>{items}</channel></rss>"""


def _item(title: str, description: str, *, url: str = "story-1", date: str = "Wed, 18 Nov 2026 07:10:28 GMT") -> str:
    return (
        "<item><title><![CDATA[" + title + "]]></title>"
        "<link>https://tw.stock.yahoo.com/news/" + url + ".html</link>"
        "<pubDate>" + date + "</pubDate>"
        "<description><![CDATA[" + description + "]]></description></item>"
    )


def test_parser_keeps_title_summary_and_yahoo_article_url():
    rows = parse_feed(_feed(_item("台積電營收年增20%", "台積電營收年增 20%，毛利增加。")), "2330")
    assert len(rows) == 1
    assert rows[0].title == "台積電營收年增20%"
    assert rows[0].summary == "台積電營收年增 20%，毛利增加。"
    assert rows[0].original_url == "https://tw.stock.yahoo.com/news/story-1.html"
    assert rows[0].published_at == datetime(2026, 11, 18, 7, 10, 28, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        ("[非凡新聞]記者報導公司營收年增。", "非凡新聞"),
        ("【財訊快報／記者】公司訂單增加。", "財訊快報"),
        ("MoneyDJ新聞 2026-11-18 新聞中心報導。", "MoneyDJ"),
        ("台積電營收年增20%，市場關注後續訂單。", "未標示"),
    ],
)
def test_supplier_media_is_retained_from_rss_summary(summary, expected):
    assert _publisher_from_summary(summary) == expected


def test_parser_rejects_bad_symbol_and_non_yahoo_article_links():
    with pytest.raises(YahooFeedError, match="INVALID_SYMBOL"):
        parse_feed(_feed(_item("title", "summary")), "2330&x=1")
    with pytest.raises(YahooFeedError, match="NO_VALID_ITEMS"):
        parse_feed(
            _feed(_item("台積電營收年增", "台積電營收年增", url="story-2").replace(
                "https://tw.stock.yahoo.com/news/story-2.html", "https://example.com/story"
            )),
            "2330",
        )


def test_parser_rejects_malformed_xml_and_unbounded_feed():
    with pytest.raises(YahooFeedError, match="INVALID_FEED"):
        parse_feed("<rss><item>", "2330")
    with pytest.raises(YahooFeedError, match="FEED_TOO_LARGE"):
        parse_feed("x" * 1_000_001, "2330")


def _profile_query(monkeypatch, competing_names=()):
    query = SimpleNamespace(
        exclude=lambda **_kwargs: SimpleNamespace(values_list=lambda *_args, **_kw: list(competing_names))
    )
    monkeypatch.setattr("market.services.yahoo_stock_news.CompanyProfile.objects.filter", lambda **_kwargs: query)


def test_direct_company_news_with_operational_evidence_is_included(monkeypatch):
    _profile_query(monkeypatch)
    instrument = SimpleNamespace(symbol="2330", name="台積電", exchange="TWSE")
    profile = SimpleNamespace(
        short_name="台積電", full_name="台灣積體電路製造股份有限公司",
        english_alias="TSMC", industry_code="24",
    )
    item = SimpleNamespace(title="台積電營收年增20%", summary="公司公告2026年10月營收年增20%，合併營收達3,100億元。")
    result = assess_yahoo_article(instrument, item, profile)
    assert result["relation_status"] == "direct"
    assert result["sentiment"] == "偏多"
    assert result["confidence"] == "中"
    assert result["include_in_overall"] is True
    assert "台積電" in result["reason"] and "營收年增" in result["reason"]
    assert "信心最高標為中" in result["reason"]
    assert result["evidence_terms"][0] == "營收年增"


def test_company_name_prefix_does_not_misclassify_eva_as_evergreen_marine(monkeypatch):
    _profile_query(monkeypatch, ("長榮航",))
    instrument = SimpleNamespace(symbol="2603", name="長榮", exchange="TWSE")
    profile = SimpleNamespace(short_name="長榮", full_name="長榮海運股份有限公司", english_alias="EMC", industry_code="15")
    item = SimpleNamespace(title="長榮航公布客運營收年增", summary="長榮航空客運收入增加。")
    result = assess_yahoo_article(instrument, item, profile)
    assert result is None

    _profile_query(monkeypatch, ("長榮",))
    airline = SimpleNamespace(symbol="2618", name="長榮航", exchange="TWSE")
    airline_profile = SimpleNamespace(
        short_name="長榮航", full_name="長榮航空股份有限公司", english_alias="EVA AIR", industry_code="15"
    )
    airline_item = SimpleNamespace(title="長榮航營收年增", summary="長榮航營收年增，客運需求增加。")
    airline_result = assess_yahoo_article(airline, airline_item, airline_profile)
    assert airline_result["relation_status"] == "direct"


def test_title_only_or_conflicting_evidence_stays_unconfirmed(monkeypatch):
    _profile_query(monkeypatch)
    instrument = SimpleNamespace(symbol="2330", name="台積電", exchange="TWSE")
    profile = SimpleNamespace(short_name="台積電", full_name="台灣積體電路製造股份有限公司", english_alias="TSMC", industry_code="24")
    title_only = assess_yahoo_article(
        instrument,
        SimpleNamespace(title="台積電獲利創高", summary="市場關注最新發展。"),
        profile,
    )
    assert title_only["sentiment"] == "待確認"
    assert title_only["confidence"] == "低"
    assert not title_only["include_in_overall"]
    assert "僅重述標題" in title_only["reason"]

    conflicting = assess_yahoo_article(
        instrument,
        SimpleNamespace(title="台積電營收成長但獲利下滑", summary="台積電營收成長，獲利下滑。"),
        profile,
    )
    assert conflicting["sentiment"] == "待確認"
    assert conflicting["score"] is None
    assert not conflicting["include_in_overall"]


def test_headline_framing_does_not_change_direction_or_confidence(monkeypatch):
    _profile_query(monkeypatch)
    instrument = SimpleNamespace(symbol="2330", name="台積電", exchange="TWSE")
    profile = SimpleNamespace(
        short_name="台積電", full_name="台灣積體電路製造股份有限公司", english_alias="TSMC", industry_code="24"
    )
    body = "公司公告2026年10月合併營收年增20%，營收達3,100億元，連續三個月增加。"
    titles = [
        "台積電10月營收成長20%",
        "台積電營收暴增20%創高！",
        "台積電營收成長20%？公司公布新數字",
    ]
    results = [
        assess_yahoo_article(instrument, SimpleNamespace(title=title, summary=body), profile)
        for title in titles
    ]
    assert len({(row["sentiment"], row["confidence"], row["score"], row["include_in_overall"]) for row in results}) == 1
    assert results[0]["sentiment"] == "偏多"
    assert results[0]["include_in_overall"] is True


def test_same_source_url_keeps_one_item_identity_after_retitle():
    first = SimpleNamespace(title="台積電營收成長", original_url="https://tw.stock.yahoo.com/news/story-1.html")
    sensational = SimpleNamespace(title="台積電營收暴增！", original_url=first.original_url)
    question = SimpleNamespace(title="台積電營收成長？", original_url=first.original_url)
    assert _item_key(first) == _item_key(sensational) == _item_key(question)


def test_signed_planned_rumour_and_denied_claims_are_separated(monkeypatch):
    _profile_query(monkeypatch)
    instrument = SimpleNamespace(symbol="2330", name="台積電", exchange="TWSE")
    profile = SimpleNamespace(
        short_name="台積電", full_name="台灣積體電路製造股份有限公司", english_alias="TSMC", industry_code="24"
    )
    title = "台積電供應合約進展"
    confirmed = assess_yahoo_article(
        instrument,
        SimpleNamespace(title=title, summary="公司公告已簽約，訂單年增25%，預計增加月產能。"), profile,
    )
    planned = assess_yahoo_article(
        instrument,
        SimpleNamespace(title=title, summary="公司表示預計2027年簽約，訂單預估年增25%，產能將分期擴充。"), profile,
    )
    rumour = assess_yahoo_article(
        instrument,
        SimpleNamespace(title=title, summary="市場傳出公司已簽約，訂單可能大增；公司尚未證實。"), profile,
    )
    denied = assess_yahoo_article(
        instrument,
        SimpleNamespace(title=title, summary="公司否認市場傳聞，並澄清目前未簽約、沒有新增訂單。"), profile,
    )
    assert confirmed["claim_status"] == "confirmed" and confirmed["include_in_overall"]
    assert planned["claim_status"] == "outlook" and planned["confidence"] == "低"
    assert "2027年" in planned["reason"]
    assert rumour["claim_status"] == "rumour" and not rumour["include_in_overall"]
    assert denied["claim_status"] == "denied" and denied["score"] is None
    assert not denied["include_in_overall"] and "已撤回" in denied["reason"]


def test_official_industry_codes_cover_major_listed_and_otc_groups():
    assert {"01", "02", "03", "04", "05", "06", "08", "09", "10", "11", "12", "14", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "35", "36", "37", "38"} <= set(INDUSTRIES)


def test_sector_news_is_indirect_and_low_confidence_when_company_exposure_is_unknown(monkeypatch):
    _profile_query(monkeypatch)
    instrument = SimpleNamespace(symbol="6669", name="緯穎", exchange="TWSE")
    profile = SimpleNamespace(short_name="緯穎", full_name="緯穎科技服務股份有限公司", english_alias="Wiwynn", industry_code="25")
    item = SimpleNamespace(title="AI伺服器需求下滑", summary="AI伺服器需求下滑，供應鏈庫存調整。")
    result = assess_yahoo_article(instrument, item, profile)
    assert result["category"] == "industry_news"
    assert result["relation_status"] == "industry"
    assert result["sentiment"] == "偏空"
    assert result["confidence"] == "低"
    assert result["include_in_overall"] is True
    assert "公司供應項目未知" in result["reason"]
