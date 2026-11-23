"""Deterministic, explainable composite entry rating; confidence remains separate."""

from decimal import Decimal

from market.services.intraday_entry_model import RATINGS


RULES_VERSION = "entry-composite-v3"


def combine_entry_signals(technical, market, institutions, news):
    """Combine four independent directions with conservative risk caps.

    A full composite grade requires a current individual technical signal, a
    fresh exchange index baseline, official investor flow and a completed news
    assessment. Missing inputs keep the individual estimate visible but prevent
    it being presented as the composite result.
    """
    code = technical.get("rating_code") or technical.get("last_session_rating_code")
    missing = []
    if code not in RATINGS:
        missing.append("個股量價評估或歷史同時段量能不足")
    if market.get("status") != "ready":
        missing.extend(market.get("missing") or ["上市加權指數／上櫃櫃買指數分鐘資料"])
    if institutions.get("status") != "ready":
        missing.extend(institutions.get("missing") or ["最近公布的正式法人明細及成交量分母"])
    if news.get("status") != "ready":
        missing.extend(news.get("missing") or ["個股新聞評估尚未完成"])

    factors = [
        {"key": "stock_technical", "label": "個股量價", "direction": _technical_direction(code),
         "detail": _rating_for(code) or "資料不足"},
        {"key": "market_index", "label": "大盤", "direction": market.get("direction", "neutral"),
         "detail": market.get("reason", "尚無指數依據")},
        {"key": "institutional_flow", "label": "法人", "direction": institutions.get("direction", "neutral"),
         "detail": institutions.get("reason", "尚無正式法人依據")},
        {"key": "short_term_news", "label": "新聞", "direction": news.get("direction", "neutral"),
         "detail": news.get("reason", "尚無可採用的短期新聞依據")},
    ]
    if missing:
        return {
            "rules_version": RULES_VERSION, "status": "資料不足", "rating": None, "rating_code": None,
            "confidence": "待驗證",
            "confidence_reason": "綜合規則尚無足量時間向前樣本外驗證；不提供上漲機率。",
            "reasons": ["已保留個股量價暫估；缺少的來源不以其他數據代替。"],
            "missing": list(dict.fromkeys(missing)), "factors": factors,
            "conflict": False, "risk_caps": [],
        }

    directions = [factor["direction"] for factor in factors]
    positive = directions.count("positive")
    negative = directions.count("negative")
    score = int(code)
    base_score = score
    news_conflict = news.get("direction") == "conflict"
    cross_factor_conflict = positive > 0 and negative > 0
    reasons = [f"起評 {base_score} 級（{RATINGS[base_score]}），依個股量價開始。"]

    if cross_factor_conflict:
        reasons.append("跨因子多空方向相反；不按同向因子加減級，啟用普通級上限。")
    elif negative >= 3:
        score = max(1, score - 1)
        reasons.append("至少三組方向一致偏空，綜合級別下調一級。")
    elif positive >= 3 and not news_conflict:
        score = min(5, score + 1)
        reasons.append("至少三組方向一致偏多，綜合級別上調一級。")
    elif news_conflict:
        reasons.append("新聞多空並存；不把新聞分歧當成正向共識，本次禁止向上調級；新聞分歧本身不單獨降級。")
    else:
        reasons.append("沒有達到方向一致的升降級條件，維持起評級別。")

    factor_adjustment = score - base_score
    pre_cap_score = score

    risk_caps = []
    risk_cap_effects = []
    if market.get("risk") == "high_volume_weakness":
        before = score
        score = min(score, 3)
        risk_caps.append("大盤放量走弱上限：普通")
        affected = score < before
        risk_cap_effects.append({"name": "大盤放量走弱上限：普通", "cap_code": 3,
                                 "affected": affected, "from_code": before, "to_code": score})
        reasons.append("大盤放量走弱啟用普通級上限" + (f"，級別由 {before} 降至 {score}。" if affected else "；起評／異動級別已不高於上限，未再改級。"))
    if technical.get("continuation_risk") == "高":
        before = score
        score = min(score, 2)
        risk_caps.append("個股放量破低續跌上限：不推薦")
        affected = score < before
        risk_cap_effects.append({"name": "個股放量破低續跌上限：不推薦", "cap_code": 2,
                                 "affected": affected, "from_code": before, "to_code": score})
        reasons.append("個股放量破低續跌啟用不推薦級上限" + (f"，級別由 {before} 降至 {score}。" if affected else "；起評／異動級別已不高於上限，未再改級。"))
    if cross_factor_conflict:
        before = score
        score = min(score, 3)
        risk_caps.append("跨因子多空相反上限：普通")
        affected = score < before
        risk_cap_effects.append({"name": "跨因子多空相反上限：普通", "cap_code": 3,
                                 "affected": affected, "from_code": before, "to_code": score})
        reasons.append("跨因子多空相反啟用普通級上限" + (f"，級別由 {before} 降至 {score}。" if affected else "；起評／異動級別已不高於上限，未再改級。"))
    reasons.extend(factor["detail"] for factor in factors if factor["detail"])
    return {
        "rules_version": RULES_VERSION, "status": "綜合級別未經樣本外驗證",
        "rating": RATINGS[score], "rating_code": score,
        "base_rating": RATINGS[base_score], "base_rating_code": base_score,
        "pre_cap_rating": RATINGS[pre_cap_score], "pre_cap_rating_code": pre_cap_score,
        "factor_adjustment": factor_adjustment,
        "adjustment_reason": reasons[1] if len(reasons) > 1 else "維持起評級別。",
        "confidence": "待驗證",
        "confidence_reason": "綜合量價、大盤、法人與新聞組合尚無可用的時間向前樣本外比較；級別是可解釋規則暫估，不是上漲機率。",
        "reasons": reasons, "missing": [], "factors": factors,
        "conflict": cross_factor_conflict or news_conflict,
        "cross_factor_conflict": cross_factor_conflict,
        "news_conflict": news_conflict,
        "risk_caps": risk_caps,
        "risk_cap_effects": risk_cap_effects,
        "risk_cap_applied": any(item["affected"] for item in risk_cap_effects),
        "score_adjustment": score - int(code),
    }


def _technical_direction(code):
    if code is None:
        return "neutral"
    if code >= 4:
        return "positive"
    if code <= 2:
        return "negative"
    return "neutral"


def _rating_for(code):
    return RATINGS.get(code)


def market_signal(market_context, stock_return):
    """Add a broad-market risk and relative-strength explanation."""
    if market_context.get("status") != "ready":
        return {"status": market_context.get("status", "missing"), "direction": "neutral",
                "missing": market_context.get("missing", ["市場指數分鐘資料"])}
    market_return = Decimal(str(market_context["change_pct"])) / Decimal(100)
    turnover_ratio = Decimal(str(market_context["turnover_ratio"]))
    relative = Decimal(str(stock_return)) - market_return
    risk = "high_volume_weakness" if market_return <= Decimal("-0.005") and turnover_ratio >= Decimal("1.5") else None
    if risk:
        direction = "negative"
        reason = f"大盤 {market_context['index_code']} 截至 {market_context['data_as_of']} 下跌 {market_return * 100:.2f}%，同時段成交金額為歷史中位數 {turnover_ratio:.2f} 倍；個股相對大盤 {relative * 100:+.2f} 個百分點。"
    elif market_return >= Decimal("0.005") and turnover_ratio >= Decimal("1.3"):
        direction = "positive"
        reason = f"大盤上漲 {market_return * 100:.2f}%，同時段成交金額 {turnover_ratio:.2f} 倍；個股相對大盤 {relative * 100:+.2f} 個百分點。"
    else:
        direction = "positive" if relative >= Decimal("0.005") else "negative" if relative <= Decimal("-0.005") else "neutral"
        reason = f"大盤漲跌 {market_return * 100:.2f}%，同時段成交金額 {turnover_ratio:.2f} 倍；個股相對大盤 {relative * 100:+.2f} 個百分點。"
    return {"status": "ready", "direction": direction, "risk": risk, "reason": reason,
            "relative_strength_pct": relative * 100, **market_context}


def institutional_signal(context):
    if context.get("status") != "ready":
        return {**context, "direction": "neutral", "reason": "法人資料或股數成交量分母不足；不把待公布數據當成今日外資實績。"}
    ratio_value = context.get("five_day_net_volume_ratio")
    if ratio_value is None:
        return {**context, "status": "partial", "direction": "neutral",
                "reason": "近5日缺少足量股票成交量資料；法人方向不加分。"}
    ratio = Decimal(str(ratio_value))
    direction = "positive" if ratio >= Decimal("0.02") else "negative" if ratio <= Decimal("-0.02") else "neutral"
    foreign = int(context.get("foreign_net_shares") or 0)
    trust = int(context.get("trust_net_shares") or 0)
    dealer = int(context.get("dealer_net_shares") or 0)
    volume_basis = context.get("volume_basis_source") or "同源全日成交股數"
    reason = (
        f"最新已公布 {context['data_date']}：外陸資（不含外資自營商）{foreign:+,} 股、投信 {trust:+,} 股、"
        f"自營商（自行＋避險）{dealer:+,} 股；近{context['days_available']}日分母採{volume_basis}（股），"
        f"互斥類別合計占全日成交股數 {ratio * 100:+.2f}%。"
    )
    return {**context, "status": "ready", "direction": direction, "reason": reason}


def news_signal(saved_news_status, saved_news_result):
    if saved_news_status != "ready":
        return {"status": "pending", "direction": "neutral", "evidence_state": "pending",
                "news_conflict": False, "eligible_events": 0,
                "missing": ["個股新聞評估尚未完成"]}
    results = saved_news_result.get("results", []) if isinstance(saved_news_result, dict) else []
    eligible = []
    mixed = []
    excluded_project = 0
    for item in results:
        evidence = item.get("evidence") or {}
        status = item.get("claim_status") or evidence.get("claim_status")
        score = item.get("score")
        if status in {"rumour", "denied", "negotiating", "outlook"}:
            excluded_project += 1
            continue
        support = " ".join(str(value or "") for value in (
            evidence.get("supporting_sentence"), item.get("summary_zh"), item.get("title"),
        ))
        if not _has_short_term_impact(support):
            continue
        if (item.get("sentiment") == "多空並存" and item.get("relation_status") == "direct"
                and evidence.get("level") in {"強", "中"}):
            # Per-article assessments deliberately have no net score when both
            # signs are present. Keep that verified conflict as a veto signal.
            mixed.append(item)
            continue
        if (item.get("relation_status") != "direct" or not item.get("include_in_overall")
                or score not in {-2, -1, 1, 2} or evidence.get("level") not in {"強", "中"}):
            continue
        eligible.append(item)
    positive = any(item["score"] > 0 for item in eligible)
    negative = any(item["score"] < 0 for item in eligible)
    news_conflict = bool(mixed or (positive and negative))
    direction = "conflict" if news_conflict else "positive" if positive else "negative" if negative else "neutral"
    event_count = saved_news_result.get("unique_event_count", saved_news_result.get("relevant_count", len(results))) if isinstance(saved_news_result, dict) else len(results)
    if news_conflict:
        evidence_state = "conflict"
    elif positive or negative:
        evidence_state = "directional"
    elif not event_count:
        evidence_state = "no_news"
    else:
        evidence_state = "unconfirmed"
    if direction == "conflict":
        conflict_count = len(mixed) + int(positive and negative)
        reason = f"近7日有 {len(eligible) + len(mixed)} 件可採用的直接短線事件，{conflict_count} 件呈現可信正負訊號；新聞多空並存，不支持同向升級。規劃產能、傳聞及純全球背景不計入。"
    elif eligible:
        reason = f"近7日採用 {len(eligible)} 件具原文支持、直接指向本股的短期營運／風險事件；同稿轉載只計一次。"
    elif evidence_state == "no_news":
        reason = "近7日沒有可採用的直接短線事件；沒有新聞不代表中性，也不構成升降級依據。"
    else:
        reason = "近7日有收錄事件，但沒有足夠的直接短線方向證據；不將待確認內容視為中性新聞或多空分歧。"
    reported = [*eligible, *mixed]
    return {"status": "ready", "direction": direction, "evidence_state": evidence_state,
            "news_conflict": news_conflict, "eligible_events": len(reported),
            "excluded_unverified_or_long_term": excluded_project, "reason": reason,
            "event_titles": [item.get("title", "") for item in reported[:3]],
            "event_evidence": [{
                "title": item.get("title", ""),
                "score": item.get("score"),
                "sentiment": item.get("sentiment", ""),
                "published_at": item.get("published_at"),
                "first_seen_at": item.get("first_seen_at"),
                "evidence_level": (item.get("evidence") or {}).get("level"),
                "supporting_sentence": (item.get("evidence") or {}).get("supporting_sentence"),
                "original_url": (item.get("evidence") or {}).get("original_url"),
            } for item in reported[:3]]}


def _has_short_term_impact(text):
    if any(term in text for term in ("規劃", "擬投資", "預計興建", "產能規劃", "預估", "展望", "洽談中", "傳聞")):
        return False
    return any(term in text for term in (
        "營收", "獲利", "已簽約", "已簽訂", "已出貨", "已量產", "接單", "訂單", "成本上升",
        "成本下降", "停工", "中斷", "違約", "遭罰", "下修", "減產", "裁員", "客戶取消",
    ))
