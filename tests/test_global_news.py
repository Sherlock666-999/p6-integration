from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import Client

import market.services.global_news as global_news_service
from market.providers.global_news import FEEDS, FeedError, _ArticleText, parse_feed
from market.services.global_news import _retry_delay, _source_event_key, taipei_iso
from market.services.news_analysis import (
    aggregate_impacts,
    assess_news,
    detect_facts,
    summarize_zh,
)


def test_official_sources_are_anonymous_https_feeds_with_15_minute_cadence():
    assert {source.key for source in FEEDS} == {"federal-reserve", "ecb", "boj", "nvidia"}
    assert all(source.feed_url.startswith("https://") for source in FEEDS)
    assert all(source.terms_url.startswith("https://") for source in FEEDS)
    assert all(source.interval_seconds == 900 for source in FEEDS)


def test_rss_parser_preserves_original_article_and_taipei_convertible_publish_time():
    source = FEEDS[0]
    payload = b'''<?xml version="1.0"?><rss><channel><item>
      <title>Federal Reserve announces policy rate decision</title>
      <link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm</link>
      <pubDate>Wed, 18 Nov 2026 14:00:00 GMT</pubDate>
      <description>Policy rate remains unchanged.</description>
    </item></channel></rss>'''

    items = parse_feed(payload, source)

    assert len(items) == 1
    assert items[0].original_url.endswith("monetary20261118a.htm")
    assert items[0].published_at == datetime(2026, 11, 18, 14, tzinfo=timezone.utc)
    assert "Policy rate remains unchanged" in items[0].source_text


def test_rss_parser_discards_untrusted_hosts_and_rejects_invalid_xml():
    source = FEEDS[0]
    payload = b'''<rss><channel><item><title>Bad</title><link>https://example.com/story</link></item>
      <item><title>Good</title><link>https://www.federalreserve.gov/story</link></item></channel></rss>'''
    assert [item.title for item in parse_feed(payload, source)] == ["Good"]
    try:
        parse_feed(b"not xml", source)
    except Exception as exc:
        assert getattr(exc, "code", None) == "INVALID_XML"
    else:
        raise AssertionError("malformed XML must be rejected")


def test_article_parser_uses_full_visible_body_when_feed_meta_is_only_a_teaser():
    parser = _ArticleText()
    parser.feed('''<html><head><meta name="description" content="Short teaser"></head>
      <body><header>Site navigation</header><article><p>NVIDIA Vera Rubin and Vera CPUs began volume shipments.
      TSMC uses 5nm, 3nm and CoWoS technologies. Foxconn supports next-generation GPU and networking platforms.</p>
      </article><footer>Footer</footer></body></html>''')
    result = parser.result()
    assert "Vera CPUs began volume shipments" in result
    assert "TSMC uses 5nm" in result
    assert "Site navigation" not in result
    assert "Footer" not in result


def test_news_facts_and_reasons_are_traceable_for_tsmc_and_hon_hai():
    title = "NVIDIA Expands Commitments With Supply Chain Partners to Support AI Infrastructure Buildout"
    evidence = (
        "NVIDIA Vera Rubin NVL72 and Vera CPUs began volume shipments in the third quarter, "
        "leveraging TSMC's 5nm, 3nm and CoWoS advanced packaging technologies. "
        "Foxconn is deepening its collaboration with NVIDIA, drawing on its global production network "
        "to support next-generation GPU and networking platforms."
    )
    facts = detect_facts("nvidia", title, evidence)
    category, summary = summarize_zh("nvidia", title, facts)
    tsmc = assess_news("2330", title, summary, facts)
    hon_hai = assess_news("2317", title, summary, facts)

    assert category == "supply_chain_ai"
    assert "台積電先進製程與CoWoS" in summary
    assert tsmc.sentiment == "偏多" and tsmc.confidence == "中"
    assert "5／3奈米及CoWoS" in tsmc.reason and "沒有台積電訂單金額" in tsmc.reason
    assert hon_hai.sentiment == "偏多" and hon_hai.confidence == "中"
    assert "鴻海加深" in hon_hai.reason and "未公布鴻海訂單或營收金額" in hon_hai.reason
    assert aggregate_impacts([tsmc])[0] == "偏多"


def test_irrelevant_or_title_only_news_is_excluded_from_stock_aggregate():
    title = "NVIDIA update mentions TSMC"
    impact = assess_news("2330", title, "", ())
    irrelevant = assess_news("2317", "Federal Reserve revises meeting schedule", "", ("fomc_schedule_update",))
    label, _reason, count = aggregate_impacts([impact, irrelevant])
    assert impact.sentiment == "待確認" and not impact.include_in_overall
    assert irrelevant.sentiment == "與本股關聯不足" and not irrelevant.include_in_overall
    assert (label, count) == ("待確認", 0)


def test_central_bank_schedule_is_not_mislabeled_as_a_rate_decision():
    title = "Federal Reserve announces revised tentative schedule of Federal Open Market Committee meetings"
    facts = detect_facts(
        "federal-reserve", title,
        "Updated schedule for the FOMC meetings. Historical text discusses interest rate cuts.",
    )
    assert facts == ("fomc_schedule_update",)
    assert summarize_zh("federal-reserve", title, facts)[0] == "policy_schedule"
    assert "沒有公布利率決定" in summarize_zh("federal-reserve", title, facts)[1]


def test_policy_rate_action_requires_body_evidence_and_is_headline_invariant():
    speech = "ECB official discusses resilience and monetary policy communication"
    assert "policy_rate_hike" not in detect_facts("ecb", speech, "Interest rates may need to increase later.")
    decision = "ECB increases key interest rates by 25 basis points"
    assert "policy_rate_hike" not in detect_facts("ecb", decision, "")
    evidence = (
        "The ECB Governing Council decided to increase its key interest rates by 25 basis points. "
        "The decision takes effect on 1 December 2026. The published statement identifies the decision maker, "
        "the change and its effective date in the official policy release."
    )
    headlines = (
        "ECB increases key interest rates by 25 basis points",
        "ECB hikes rates sharply: major change ahead",
        "Did the ECB raise interest rates? Official decision published",
    )
    assert {detect_facts("ecb", title, evidence) for title in headlines} == {("policy_rate_hike",)}
    assert len({_source_event_key(title, evidence) for title in headlines}) == 1


def test_title_only_policy_claim_is_not_scored_as_a_fact():
    title = "ECB cuts key interest rates by 25 basis points"
    assert detect_facts("ecb", title, "") == ()


def test_retry_delay_caps_at_15_minutes_and_timestamps_are_taipei_local():
    assert [_retry_delay(count) for count in range(1, 7)] == [60, 120, 240, 480, 900, 900]
    assert taipei_iso(datetime(2026, 11, 18, 6, 18, tzinfo=timezone.utc)) == "2026-11-18T14:18:00+08:00"
    assert taipei_iso(None) is None


def test_source_timeout_keeps_last_success_data_and_records_retry():
    old_success = datetime(2026, 11, 18, 5, tzinfo=timezone.utc)
    state = SimpleNamespace(
        source_name=FEEDS[0].name, last_attempt_at=None, last_success_at=old_success,
        failure_count=0, last_http_status=None, last_error_code="", next_attempt_at=None,
        etag="", last_modified="",
        save=Mock(),
    )
    log = SimpleNamespace(
        source_name=FEEDS[0].name, started_at=None, status="running", http_status=None,
        error_code="", finished_at=None, fetched_count=0, inserted_count=0, duplicate_count=0,
        save=Mock(),
    )
    with patch.object(global_news_service, "_state_for", return_value=state), patch.object(
        global_news_service.GlobalNewsSyncLog.objects, "create", return_value=log
    ), patch.object(global_news_service, "fetch_feed", side_effect=FeedError("SOURCE_TIMEOUT")), patch.object(
        global_news_service.timezone, "now", return_value=datetime(2026, 11, 18, 6, tzinfo=timezone.utc)
    ):
        result = global_news_service.sync_source(FEEDS[0], now=datetime(2026, 11, 18, 6, tzinfo=timezone.utc))
    assert result.status == "failed"
    assert result.error_code == "SOURCE_TIMEOUT"
    assert state.last_success_at == old_success
    assert state.failure_count == 1
    assert state.next_attempt_at == datetime(2026, 11, 18, 6, 1, tzinfo=timezone.utc)


def test_news_api_validates_parameters_and_returns_selected_symbol_payload():
    client = Client()
    assert client.get("/api/v1/news/?symbol=bad!").json()["error"]["code"] == "INVALID_SYMBOL"
    assert client.get("/api/v1/news/?symbol=2330&limit=0").json()["error"]["code"] == "INVALID_LIMIT"
    assert client.get("/api/v1/news/?symbol=2330&market=bad").json()["error"]["code"] == "INVALID_MARKET"
    instrument = SimpleNamespace(symbol="2330", name="台積電")
    result = {"symbol": "2330", "overall_sentiment": "偏多", "results": []}
    with patch("market.views.Instrument.objects.filter") as query, patch(
        "market.views.cached_evaluation_payload", return_value=result
    ) as payload_builder:
        query.return_value.order_by.return_value.first.return_value = instrument
        response = client.get("/api/v1/news/?symbol=2330&limit=30")
    assert response.status_code == 200
    assert response.json()["symbol"] == "2330"
    assert response.json()["instrument_name"] == "台積電"
    payload_builder.assert_called_once_with(instrument, 30)
