from dataclasses import replace
from datetime import datetime, timezone

import pytest

from market.services.research_news_import import (
    CachedArticle, CompanyIdentity, cached_observation, canonical_resource, revision_against_prior,
    resource_identity,
)


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)
COMPANY = CompanyIdentity("TWSE", "2330", "台積電", ("台積電", "TSMC"), "24")
BODY = "台積電公司公告2026年第三季營收年增20%，依財報顯示本季客戶需求增加，先進製程出貨成長，相關數字由公司正式公告確認。"


def article(**changes):
    return replace(CachedArticle("federal-reserve", "article-1",
        "https://www.federalreserve.gov/newsevents/pressreleases/monetary-fixture.htm",
        "台積電公告三季數據", BODY, NOW), **changes)


def assess(item, company=COMPANY, aliases=COMPANY.aliases):
    return cached_observation(item, company, observed_at=NOW, analysis_version="fixture", all_company_aliases=aliases)


def test_permitted_body_scoring_is_headline_invariant_and_leaves_only_hashes():
    observations = [assess(article(title=title))[0] for title in ("台積電公告三季數據", "驚天大單！台積電起飛？", "台積電會衰退嗎？")]
    assert {row.baseline_score for row in observations} == {1}
    assert {row.evidence_level for row in observations} == {"strong"}
    assert len({row.revision for row in observations}) == 1
    assert BODY not in str(observations[0].metadata())
    denied = assess(article(body="台積電公司否認簽約傳聞，澄清市場流傳的訂單已簽約說法不實，尚無該項訂單或確定的營收金額。"))[0]
    assert denied.claim_status == "denied" and denied.baseline_score is None


def test_unverified_yahoo_policy_never_reads_or_rescores_body_or_cached_direction():
    observation, links, policy = assess(article(source_key="yahoo-stock-rss",
        original_url="https://tw.stock.yahoo.com/news/example-123.html", body=object()))
    assert observation.baseline_score is None
    assert observation.evidence_level == "insufficient"
    assert observation.relation == "insufficient"
    assert "metadata-only" in policy
    assert all(row.kind == "original_resource" for row in links)


def test_company_prefixes_do_not_attribute_airline_fact_to_shipping_company():
    sea = CompanyIdentity("TWSE", "2603", "長榮", ("長榮", "長榮海運"), "15")
    air = CompanyIdentity("TWSE", "2618", "長榮航", ("長榮航", "長榮航空"), "15")
    aliases = sea.aliases+air.aliases
    item = article(body="長榮航公司公告2026年第三季營收年增20%，航空旅客需求增加，依財報確認出貨及訂單相關數字，後續將持續更新。")
    assert assess(item, sea, aliases)[0].relation == "industry"
    assert assess(item, sea, aliases)[0].baseline_score is None
    assert assess(item, air, aliases)[0].relation == "direct"


def test_canonical_links_keep_article_ids_and_do_not_associate_shared_feeds():
    assert canonical_resource("https://example.org/news?id=1&utm_source=feed#section") == "https://example.org/news?id=1"
    assert canonical_resource("https://example.org/news?id=1") != canonical_resource("https://example.org/news?id=2")
    observation = assess(article())[0]
    assert resource_identity(observation, "https://example.org/feed.json", observed_at=NOW) is None
    for url in ("http://example.org/news", "https://user:pass@example.org/news", "https://example.org/news?token=secret"):
        with pytest.raises(ValueError):
            canonical_resource(url)


def test_revision_chain_handles_return_to_old_body_without_overwriting_old_versions():
    first = assess(article())[0]
    second = revision_against_prior(assess(article(body=BODY+"公司更正部分資料，營收成長數字仍待確認。"))[0], first.metadata())
    restored = revision_against_prior(first, second.metadata())
    assert len({first.revision, second.revision, restored.revision}) == 3
    assert revision_against_prior(first, restored.metadata()).revision == restored.revision
