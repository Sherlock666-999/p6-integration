from types import SimpleNamespace

from market.services.news_analysis import NewsImpact, aggregate_impacts, assess_news
from market.services.news_evidence import (
    claim_status_label,
    classify_claim,
    capacity_project_details,
    capacity_project_signature,
    evidence_assessment,
    event_signature,
    group_story_copies,
    supporting_sentence,
)


def test_ten_headline_variants_of_one_story_remain_one_independent_event():
    body = (
        "台積電表示，2026年第三季先進製程需求持續增加，相關營運事實仍須依公司公告與財報核對。"
        "報導未公布個別客戶訂單金額，也沒有新增訂單的原始文件。"
    )
    headlines = [
        "台積電先進製程需求增加",
        "台積電先進製程需求暴增！",
        "台積電先進製程需求增加？",
        "台積電需求火熱、供應鏈受惠",
        "台積電訂單傳佳音？",
        "台積電產能需求有變化",
        "台積電需求大增，市場高度關注",
        "台積電第三季營運消息",
        "台積電接單再傳新進展",
        "台積電需求究竟如何？",
    ]
    copies = [SimpleNamespace(title=title, summary=body) for title in headlines]

    groups = group_story_copies(copies)
    assessments = {
        (
            evidence_assessment(
                title=row.title,
                body=row.summary,
                source_role="named_media",
                claim_status=classify_claim(row.summary),
                relation_status="direct",
            )["level"],
            assess_news("2330", row.title, row.summary, ()).sentiment,
        )
        for row in copies
    }

    assert len(groups) == 1
    assert len(next(iter(groups.values()))) == 10
    assert len(assessments) == 1
    assert len({event_signature(row.title, row.summary) for row in copies}) == 1


def test_headline_order_claim_cannot_override_body_that_says_negotiation_only():
    title = "台積電大單到手，訂單暴增"
    body = "台積電表示目前仍與客戶洽談中，尚未簽約；訂單尚未確認。"

    impact = assess_news("2330", title, body, ())

    assert classify_claim(body) == "negotiating"
    assert claim_status_label("negotiating") == "洽談中，尚未確認訂單／合約"
    assert impact.sentiment == "待確認"
    assert impact.score is None
    assert not impact.include_in_overall
    assert "尚未確認簽約或訂單" in impact.reason


def test_one_official_announcement_can_be_strong_fact_evidence():
    title = "董事會決議通過現金增資"
    body = "公司公告董事會於2026年11月19日決議通過現金增資案，發行新股共1,000萬股，預計於2027年第一季完成。"
    sentence = supporting_sentence(title, body)

    result = evidence_assessment(
        title=title,
        body=body,
        source_role="official",
        claim_status=classify_claim(body),
        relation_status="direct",
    )

    assert sentence and sentence in body
    assert result["level"] == "強"
    assert "一份內容明確的正式來源" in result["reason"]


def test_headline_only_is_insufficient_but_a_named_source_is_medium():
    title = "台積電營收創高"
    assert evidence_assessment(
        title=title,
        body=title,
        source_role="named_media",
        claim_status="reported",
        relation_status="direct",
    )["level"] == "不足"

    body = "台積電營運情形受到關注。公司本季營收受到客戶需求變化影響，仍需等待原始財報核實。"
    assert evidence_assessment(
        title=title,
        body=body,
        source_role="named_media",
        claim_status="reported",
        relation_status="direct",
    )["level"] == "中"


def test_industry_relation_is_weak_and_no_eligible_signal_is_not_neutral():
    item = evidence_assessment(
        title="AI伺服器需求變化",
        body="AI伺服器需求受到客戶資本支出影響，整體供應鏈出貨可能調整。",
        source_role="named_media",
        claim_status="reported",
        relation_status="industry",
    )
    label, _reason, count = aggregate_impacts([
        NewsImpact("direct", "待確認", "低", "原文不足", None, False),
    ])

    assert item["level"] == "弱"
    assert (label, count) == ("待確認", 0)


def test_two_real_south_asia_reports_are_one_board_approved_project_with_planned_capacity():
    first = SimpleNamespace(
        title="南亞受惠投信連14買站上300元 擬斥資115億元建廠支應玻纖布強勁需求",
        summary=(
            "南亞董事會決議斥資115.3億元在彰化縣彰濱廠區興建玻纖布五廠，年產1億米，"
            "主攻薄布與超薄布。此案因應高階玻纖布需求成長。"
        ),
    )
    second = SimpleNamespace(
        title="南亞投資115億元興建玻纖布5廠 擴大電子材料布局",
        summary=(
            "（中央社記者曾仁凱台北2026年11月12日電）南亞(1303)擴大電子材料布局，"
            "11日董事會通過擬投資新台幣115.3億元，在彰化縣彰濱廠區興建玻纖布5廠，"
            "規劃年產1億公尺，月產約800萬至900萬。"
        ),
    )

    first_key = capacity_project_signature("1303", first.title, first.summary)
    second_key = capacity_project_signature("1303", second.title, second.summary)
    groups = group_story_copies([first, second], company_key="1303")
    details = capacity_project_details(second.title, second.summary)
    evidence = evidence_assessment(
        title=second.title,
        body=second.summary,
        source_role="named_media",
        claim_status=classify_claim(second.summary),
        relation_status="direct",
    )

    assert first_key and first_key == second_key
    assert len(groups) == 1 and len(next(iter(groups.values()))) == 2
    assert evidence["level"] == "中"
    assert "董事會通過擬投資" in evidence["supporting_sentence"]
    assert "董事會已通過" in details["decision_status"]
    assert "仍屬規劃" in details["production_status"]
    assert details["planned_capacity"] == "1億公尺"
    assert "不能當成已實現訂單或收入" in details["long_term_impact"]
