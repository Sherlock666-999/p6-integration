from market.services.composite_entry_model import combine_entry_signals, institutional_signal, news_signal


def context(direction="neutral", *, risk=None):
    return {"status": "ready", "direction": direction, "risk": risk, "reason": direction}


def test_high_volume_weak_market_caps_strong_individual_estimate_at_ordinary():
    result = combine_entry_signals(
        {"rating_code": 5, "continuation_risk": "一般"},
        context("negative", risk="high_volume_weakness"),
        context("neutral"), context("neutral"),
    )
    assert result["rating"] == "普通"
    assert "大盤放量走弱上限：普通" in result["risk_caps"]
    assert "跨因子多空相反上限：普通" in result["risk_caps"]
    assert any("大盤放量走弱啟用普通級上限" in reason for reason in result["reasons"])
    assert result["confidence"] == "待驗證"


def test_conflicting_factor_directions_are_explicit_and_conservative():
    result = combine_entry_signals(
        {"rating_code": 4, "continuation_risk": "一般"},
        context("negative"), context("positive"), context("neutral"),
    )
    assert result["rating"] == "普通"
    assert result["cross_factor_conflict"] is True
    assert any("跨因子多空方向相反" in reason for reason in result["reasons"])


def test_news_conflict_blocks_upgrade_without_forcing_ordinary_cap():
    result = combine_entry_signals(
        {"rating_code": 4, "continuation_risk": "一般"},
        context("positive"), context("positive"),
        {"status": "ready", "direction": "conflict", "news_conflict": True, "reason": "新聞多空並存"},
    )
    assert result["base_rating_code"] == 4
    assert result["rating_code"] == 4
    assert result["factor_adjustment"] == 0
    assert result["news_conflict"] is True
    assert result["cross_factor_conflict"] is False
    assert not result["risk_cap_applied"]
    assert any("新聞多空並存" in reason and "禁止向上調級" in reason for reason in result["reasons"])


def test_news_conflict_does_not_suppress_a_normal_bearish_downgrade():
    result = combine_entry_signals(
        {"rating_code": 2, "continuation_risk": "一般"},
        context("negative"), context("negative"),
        {"status": "ready", "direction": "conflict", "news_conflict": True, "reason": "新聞多空並存"},
    )
    assert result["base_rating_code"] == 2
    assert result["rating_code"] == 1
    assert result["factor_adjustment"] == -1
    assert result["news_conflict"] is True
    assert not result["cross_factor_conflict"]
    assert any("方向一致偏空" in reason and "下調一級" in reason for reason in result["reasons"])


def test_cross_factor_conflict_keeps_level_one_and_reports_unaffected_cap():
    result = combine_entry_signals(
        {"rating_code": 1, "continuation_risk": "一般"},
        context("positive"), context("negative"), context("neutral"),
    )
    assert result["base_rating_code"] == 1
    assert result["rating_code"] == 1
    assert result["risk_cap_effects"][-1] == {
        "name": "跨因子多空相反上限：普通", "cap_code": 3,
        "affected": False, "from_code": 1, "to_code": 1,
    }
    assert not result["risk_cap_applied"]
    assert any("已不高於上限" in reason for reason in result["reasons"])


def test_news_conflict_with_high_continuation_risk_still_caps_at_two():
    result = combine_entry_signals(
        {"rating_code": 5, "continuation_risk": "高"},
        context("positive"), context("positive"),
        {"status": "ready", "direction": "conflict", "news_conflict": True, "reason": "新聞多空並存"},
    )
    assert result["rating_code"] == 2
    assert result["risk_cap_applied"] is True
    assert any(item["name"] == "個股放量破低續跌上限：不推薦" and item["affected"]
               for item in result["risk_cap_effects"])


def test_missing_index_or_institutional_data_keeps_only_individual_estimate():
    result = combine_entry_signals(
        {"rating_code": 4, "continuation_risk": "一般"},
        {"status": "missing", "missing": ["IX0001 指數分鐘資料"]},
        {"status": "partial", "missing": ["今日正式法人資料待公布"]},
        context("neutral"),
    )
    assert result["status"] == "資料不足"
    assert result["rating"] is None
    assert "IX0001 指數分鐘資料" in result["missing"]
    assert "今日正式法人資料待公布" in result["missing"]


def test_continuation_risk_caps_composite_even_with_positive_other_factors():
    result = combine_entry_signals(
        {"rating_code": 5, "continuation_risk": "高"},
        context("positive"), context("positive"), context("positive"),
    )
    assert result["rating"] == "不推薦"
    assert "個股放量破低續跌上限：不推薦" in result["risk_caps"]


def test_news_does_not_use_unverified_capacity_or_global_background():
    result = news_signal("ready", {"results": [{
        "title": "南亞規劃玻纖布五廠年產能",
        "relation_status": "direct", "claim_status": "reported", "score": None,
        "include_in_overall": False,
        "evidence": {"level": "中", "supporting_sentence": "董事會通過擬投資建廠，產能仍屬規劃。"},
    }, {
        "title": "聯準會公布政策",
        "relation_status": "relevant", "claim_status": "confirmed", "score": -1,
        "include_in_overall": True,
        "evidence": {"level": "強", "supporting_sentence": "全球利率政策決定。"},
    }]})
    assert result["direction"] == "neutral"
    assert result["eligible_events"] == 0


def test_news_conflict_counts_one_verified_mixed_article_even_without_net_score():
    result = news_signal("ready", {"unique_event_count": 1, "results": [{
        "title": "營收成長但成本增加",
        "summary_zh": "公司說明營收成長，同期成本上升，獲利受到成本壓力影響。",
        "relation_status": "direct", "claim_status": "confirmed", "score": None,
        "sentiment": "多空並存", "include_in_overall": False,
        "evidence": {"level": "強", "supporting_sentence": "營收成長，同期成本上升。"},
    }]})
    assert result["direction"] == "conflict"
    assert result["evidence_state"] == "conflict"
    assert result["eligible_events"] == 1
    assert "多空並存" in result["reason"]


def test_unverified_mixed_headlines_do_not_create_news_conflict_or_fake_neutrality():
    result = news_signal("ready", {"unique_event_count": 1, "results": [{
        "title": "營收成長但成本增加傳聞",
        "summary_zh": "市場傳出公司營收成長但成本增加，尚未證實。",
        "relation_status": "direct", "claim_status": "rumour", "score": None,
        "sentiment": "多空並存", "include_in_overall": False,
        "evidence": {"level": "強", "supporting_sentence": "營收成長，但成本上升。"},
    }]})
    assert result["direction"] == "neutral"
    assert result["news_conflict"] is False
    assert result["evidence_state"] == "unconfirmed"


def test_no_news_is_separate_from_conflict():
    result = news_signal("ready", {"unique_event_count": 0, "results": []})
    assert result["direction"] == "neutral"
    assert result["news_conflict"] is False
    assert result["evidence_state"] == "no_news"


def test_institution_factor_uses_disjoint_five_day_net_not_a_total_again():
    result = institutional_signal({
        "status": "ready", "data_date": "2026-11-18", "days_available": 5,
        "foreign_net_shares": -100, "trust_net_shares": 20, "dealer_net_shares": -10,
        "five_day_net_volume_ratio": "-0.03",
    })
    assert result["direction"] == "negative"
    assert "外陸資（不含外資自營商）" in result["reason"]
    assert "自營商（自行＋避險）" in result["reason"]
