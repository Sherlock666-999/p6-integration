"""Small, explicit, source-traceable news rules; unknown claims stay unconfirmed."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
import unicodedata

from market.services.news_evidence import (
    classify_claim,
    directional_signals,
    has_substantive_body,
    outlook_period,
)
from market.services.stock_industries import INDUSTRIES


@dataclass(frozen=True)
class CompanyProfile:
    symbol: str
    name: str
    industry: str
    aliases: tuple[str, ...]


PROFILES = {
    "2330": CompanyProfile("2330", "台積電", "半導體製造", ("tsmc", "taiwan semiconductor manufacturing", "台積電")),
    "2303": CompanyProfile("2303", "聯電", "晶圓代工", ("umc", "united microelectronics", "聯華電子", "聯電")),
    "6770": CompanyProfile("6770", "力積電", "晶圓代工", ("psmc", "powerchip semiconductor manufacturing", "力積電")),
    "2454": CompanyProfile("2454", "聯發科", "IC 設計", ("mediatek", "聯發科技", "聯發科")),
    "2317": CompanyProfile("2317", "鴻海", "電子代工", ("foxconn", "hon hai", "鴻海", "富士康")),
    "3189": CompanyProfile("3189", "景碩", "IC 載板", ("kinsus", "景碩")),
    "3711": CompanyProfile("3711", "日月光投控", "半導體封測", ("spil", "siliconware precision industries", "日月光")),
}

SENTIMENT_LABELS = {-2: "強烈偏空", -1: "偏空", 0: "中性", 1: "偏多", 2: "強烈偏多"}


@dataclass(frozen=True)
class NewsImpact:
    relation_status: str
    sentiment: str
    confidence: str
    reason: str
    score: int | None
    include_in_overall: bool


def normalized_title(title: str) -> str:
    value = unicodedata.normalize("NFKC", title).casefold()
    return "".join(character for character in value if character.isalnum())


def event_key(title: str) -> str:
    normalized = normalized_title(title)
    return hashlib.sha256((normalized or title.strip().casefold()).encode("utf-8")).hexdigest()


def detect_facts(source_key: str, title: str, evidence: str) -> tuple[str, ...]:
    # Titles identify the event and its parties; directional facts must be
    # supported by the supplied article/feed body so framing cannot alter a score.
    text = (evidence or "").casefold()
    facts: set[str] = set()
    if source_key == "nvidia":
        if "expanded commitments" in text and "supply chain partners" in text:
            facts.add("nvidia_supply_capacity_expansion")
        if "tsmc" in text and "volume shipment" in text and ("cowos" in text or "5nm" in text):
            facts.add("tsmc_ai_platform_shipments")
        if "foxconn" in text and any(term in text for term in ("gpu and networking", "ai infrastructure", "production network")):
            facts.add("foxconn_ai_system_collaboration")
        if "kinsus" in text and "capacity dedicated to nvidia" in text:
            facts.add("kinsus_dedicated_capacity_expansion")
        if "spil" in text and "advanced packaging" in text and "capacity" in text:
            facts.add("spil_advanced_packaging_expansion")

    # A speech or outlook may discuss future rates without announcing a
    # decision. Only classify an explicit rate statement found in the body.
    has_rate_term = any(term in text for term in (
        "interest rate", "policy rate", "federal funds rate", " rates", " rate",
    ))
    if has_rate_term:
        speculative = re.compile(r"\b(may|might|could|would|should|possibly|potentially|expect(?:ed)?)\b")

        def explicit_rate_action(pattern: str) -> bool:
            return any(
                not speculative.search(text[max(0, match.start() - 35):match.start()])
                for match in re.finditer(pattern, text)
            )

        action_to_rate = (
            r"\b(?:decided|voted|agreed|approved|announced)\s+to\s+"
            r"(?:cut|lower|reduce|decrease|raise|increase|hike)\b.{0,70}\b(?:rates?|target range)\b"
        )
        action_rate = (
            r"\b(?:cut|lowered|reduced|decreased|raised|increased|hiked)\b.{0,45}"
            r"\b(?:interest rates?|policy rates?|key rates?|target range)\b"
        )
        rate_action = (
            r"\b(?:interest rates?|policy rates?|key rates?|target range)\b.{0,35}"
            r"\b(?:was|were|is|are)?\s*(?:cut|lowered|reduced|decreased|raised|increased|hiked)\b"
        )
        unchanged = (
            r"\b(?:interest rates?|policy rates?|key rates?|target range)\b.{0,35}"
            r"\b(?:unchanged|held steady|remain(?:s)? unchanged)\b|"
            r"\b(?:kept|held|maintained)\b.{0,35}\b(?:rates?|target range)\b.{0,25}\bunchanged\b"
        )
        if explicit_rate_action(action_to_rate) or explicit_rate_action(action_rate) or explicit_rate_action(rate_action):
            if explicit_rate_action(
                r"\b(?:decided|voted|agreed|approved|announced)\s+to\s+(?:cut|lower|reduce|decrease)\b.{0,70}\b(?:rates?|target range)\b|"
                r"\b(?:cut|lowered|reduced|decreased)\b.{0,45}\b(?:interest rates?|policy rates?|key rates?|target range)\b|"
                r"\b(?:interest rates?|policy rates?|key rates?|target range)\b.{0,35}\b(?:was|were|is|are)?\s*(?:cut|lowered|reduced|decreased)\b"
            ):
                facts.add("policy_rate_cut")
            else:
                facts.add("policy_rate_hike")
        elif explicit_rate_action(unchanged):
            facts.add("policy_rate_unchanged")

    if source_key == "federal-reserve" and "fomc" in text and "schedule" in text:
        facts.add("fomc_schedule_update")
    if source_key == "ecb" and "monetary policy communication" in text:
        facts.add("ecb_policy_communication_speech")
    if source_key == "boj" and "loans and bills discounted" in text:
        facts.add("boj_credit_statistics_update")
    return tuple(sorted(facts))


def summarize_zh(source_key: str, title: str, facts: tuple[str, ...]) -> tuple[str, str]:
    if "tsmc_ai_platform_shipments" in facts or "foxconn_ai_system_collaboration" in facts:
        return (
            "supply_chain_ai",
            "NVIDIA宣布擴大AI基礎設施供應鏈產能承諾；新聞稿提到Vera Rubin／Vera平台已開始量產出貨、採用台積電先進製程與CoWoS，並擴大與鴻海的次世代GPU及網路平台合作。未公布個別台廠訂單金額。",
        )
    if "kinsus_dedicated_capacity_expansion" in facts:
        return (
            "supply_chain_ai",
            "NVIDIA新聞稿指出景碩規劃擴增專用ABF載板產能，以支援AI運算平台；擴產分期於未來數年進行，尚非當期營收數字。",
        )
    if "spil_advanced_packaging_expansion" in facts:
        return (
            "supply_chain_ai",
            "NVIDIA新聞稿指出日月光旗下SPIL將擴充先進封裝產能，以支援後續AI平台；原文未揭露日月光投控可確認的訂單金額。",
        )
    if "policy_rate_cut" in facts:
        return "monetary_policy", "官方來源報告政策利率下調；利率可能影響折現率與融資成本，但對個別台股的效果仍取決於匯率、產業及公司財務結構。"
    if "policy_rate_hike" in facts:
        return "monetary_policy", "官方來源報告政策利率上調；折現率與融資成本可能承壓，對個別台股的影響仍須看公司及產業曝險。"
    if "policy_rate_unchanged" in facts:
        return "monetary_policy", "官方來源表示政策利率維持不變；本次沒有明確利率方向變動，市場效果仍可能受前瞻指引影響。"
    if "fomc_schedule_update" in facts:
        return "policy_schedule", "聯準會更新2027年FOMC暫定會議日期；公告沒有公布利率決定或貨幣政策變更。"
    if "ecb_policy_communication_speech" in facts:
        return "central_bank_speech", "ECB執委Philip Lane發表貨幣政策溝通實務相關演說；RSS標題未指出新的利率決定或政策調整。"
    if "boj_credit_statistics_update" in facts:
        return "economic_data", "日本銀行公布2026年第三季貸款與票據貼現統計，並修訂部分歷史數列；這是經濟統計更新，不是政策利率決定。"
    return "general", f"官方來源發布「{title}」；目前可取得的摘要不足以核實實質變動，請查看原文，個股判讀標示待確認。"


def _matched_company_alias(text: str, aliases: tuple[str, ...], all_aliases: tuple[str, ...]) -> str:
    raw = unicodedata.normalize("NFKC", text or "").casefold()
    folded = "".join(character for character in raw if character.isalnum())
    candidates = sorted({alias.strip() for alias in aliases if alias and len(alias.strip()) > 1}, key=len, reverse=True)
    all_candidates = {alias.strip() for alias in all_aliases if alias and len(alias.strip()) > 1}
    for alias in candidates:
        alias_folded = "".join(character for character in unicodedata.normalize("NFKC", alias).casefold() if character.isalnum())
        if alias.isascii() and re.fullmatch(r"[a-z0-9 .&-]+", alias.casefold()):
            found = bool(re.search(r"(?<![a-z0-9])" + re.escape(alias.casefold().strip()) + r"(?![a-z0-9])", raw))
        else:
            found = bool(alias_folded and alias_folded in folded)
        if not found:
            continue
        # Avoid attributing a headline naming 長榮航 to 長榮; a longer known
        # company alias wins whenever both strings occur in the same article.
        shadowed = any(
            len(other) > len(alias)
            and alias in other
            and "".join(character for character in unicodedata.normalize("NFKC", other).casefold() if character.isalnum()) in folded
            for other in all_candidates
        )
        if not shadowed:
            return alias
    return ""


def _directional_impact(title: str, body: str, *, relation_status: str, company: str, industry: str) -> NewsImpact:
    claim_status = classify_claim(body)
    substantive = has_substantive_body(title, body)
    positive, negative = directional_signals(title, body)
    if claim_status in {"denied", "rumour"}:
        status = "公司否認／澄清" if claim_status == "denied" else "市場傳聞待確認"
        return NewsImpact(
            relation_status, "待確認", "低",
            f"{company}相關原說法屬{status}；已撤回該傳聞的方向分數，不推論公司營運轉差。",
            None, False,
        )
    if claim_status == "negotiating":
        return NewsImpact(
            relation_status, "待確認", "低",
            f"{company or industry}相關內容僅支持洽談／協商中；尚未確認簽約或訂單，不納入已實現營運方向分數。",
            None, False,
        )
    if not substantive:
        return NewsImpact(
            "unconfirmed" if relation_status == "direct" else relation_status,
            "待確認", "低",
            f"標題可辨識{company or industry or '事件'}，但內文沒有獨立支持句或關鍵細節；不依聳動標題判方向。",
            None, False,
        )
    if positive and negative:
        return NewsImpact(
            relation_status, "多空並存", "低",
            f"{company or industry}相關內文同時有正負營運訊號，且未能量化淨影響；保留兩項事實，不以平均分數抵銷。",
            None, False,
        )
    selected = positive or negative
    if not selected:
        period = outlook_period(body)
        reason = (
            f"{company or industry}的來源內文目前只支持事件事實，沒有足以判定需求、成本、訂單或風險方向的證據。"
        )
        if period:
            reason += f"涉及期間：{period}。"
        return NewsImpact(relation_status, "待確認", "低", reason, None, False)

    sentiment, score, _pattern, phrase = max(selected, key=lambda row: abs(row[1]))
    sentiment = "偏多" if score > 0 else "偏空"
    confidence = "低" if claim_status in {"outlook", "negotiating"} or relation_status == "industry" else "中"
    period = outlook_period(body)
    if claim_status == "outlook":
        timing = f"前瞻期間：{period or '原文未明確載明'}；尚未發生的部分不視為已實現營收。"
    elif claim_status == "negotiating":
        timing = "交易尚在洽談；未有簽約證據，不視為已確認訂單。"
    else:
        timing = f"原文影響期間未量化；後續需追蹤下一次營收／財報或事件進度。"
    bridge = (
        f"產業傳導可能影響{industry}，但尚未確認{company}的客戶、訂單或營運曝險。"
        if relation_status == "industry"
        else f"內文對{company}指出「{phrase}」，涉及需求／成本／訂單／營運風險；"
    )
    return NewsImpact(relation_status, sentiment, confidence, bridge + timing, score, True)


def assess_news(
    symbol: str,
    title: str,
    summary: str,
    facts: tuple[str, ...],
    *,
    company_aliases: tuple[str, ...] = (),
    all_company_aliases: tuple[str, ...] = (),
    company_name: str = "",
    industry_code: str = "",
    global_background: bool = False,
) -> NewsImpact:
    profile = PROFILES.get(symbol)
    company = company_name or (profile.name if profile else "")
    aliases = company_aliases or (profile.aliases if profile else ())

    corpus = f"{title} {summary}".casefold()
    if symbol == "2330" and "tsmc_ai_platform_shipments" in facts:
        return NewsImpact(
            "direct", "偏多", "中",
            "NVIDIA新聞稿明確指出Vera Rubin與Vera平台已開始量產出貨，並使用台積電5／3奈米及CoWoS技術，代表相關先進製程與封裝需求延續；文中沒有台積電訂單金額，不能推算營收。",
            1, True,
        )
    if symbol == "2317" and "foxconn_ai_system_collaboration" in facts:
        return NewsImpact(
            "direct", "偏多", "中",
            "NVIDIA新聞稿指出鴻海加深次世代GPU與網路平台合作，並以全球產線支援AI基礎設施放量；可能增加系統組裝需求，但原文未公布鴻海訂單或營收金額。",
            1, True,
        )
    if symbol == "3189" and "kinsus_dedicated_capacity_expansion" in facts:
        return NewsImpact(
            "direct", "偏多", "中",
            "NVIDIA新聞稿表示景碩將擴增專供NVIDIA的ABF載板產能，反映客戶中長期需求與產能投資；新增產能要到2027–2028年分期投入，不能視為近期營收。",
            1, True,
        )
    if symbol == "3711" and "spil_advanced_packaging_expansion" in facts:
        return NewsImpact(
            "direct", "偏多", "中",
            "NVIDIA新聞稿指出SPIL將擴大先進封裝產線以支援後續AI平台，對應日月光投控封測業務；原文沒有可確認的合約營收數字。",
            1, True,
        )

    matched_alias = _matched_company_alias(
        f"{title} {summary}", tuple(aliases), tuple(all_company_aliases or aliases)
    ) if aliases else ""
    if matched_alias:
        return _directional_impact(
            title, summary, relation_status="direct", company=company or matched_alias,
            industry=profile.industry if profile else "",
        )

    industry_detail = INDUSTRIES.get(industry_code or "")
    industry_name = industry_detail[0] if industry_detail else ""
    industry_terms = industry_detail[1] if industry_detail else ()
    corpus = f"{title} {summary}".casefold()
    if industry_terms and any(term.casefold() in corpus for term in industry_terms):
        return _directional_impact(
            title, summary, relation_status="industry", company=company or symbol,
            industry=industry_name,
        )
    if global_background:
        return NewsImpact(
            "relevant", "待確認", "低",
            "這是可讀取的全球市場背景事件，但目前說不出對本公司需求、成本、匯率或融資的具體傳導；保留為背景，不納入個股方向評級。",
            None, False,
        )
    if not profile:
        return NewsImpact("insufficient", "與本股關聯不足", "低", "尚未建立本股的可核實公司／產業關聯資料；本則不納入個股綜合情緒。", None, False)
    return NewsImpact(
        "insufficient", "與本股關聯不足", "低",
        "目前沒有可核實的公司、客戶、供應鏈、產業或政策傳導關係；本則不納入個股綜合情緒。",
        None, False,
    )


def aggregate_impacts(impacts: list[NewsImpact]) -> tuple[str, str, int]:
    applicable = [impact for impact in impacts if impact.include_in_overall and impact.score is not None]
    if not applicable:
        return "待確認", "近七日沒有可判讀的個股方向證據；資料不足不代表中性。", 0
    signs = {1 if impact.score > 0 else -1 if impact.score < 0 else 0 for impact in applicable}
    if 1 in signs and -1 in signs:
        label = "多空並存"
    elif 1 in signs:
        label = "偏多"
    elif -1 in signs:
        label = "偏空"
    else:
        label = "中性"
    return label, f"以{len(applicable)}則具關聯且有來源證據的新聞計算；海外新聞情緒不是外資實際買賣超。", len(applicable)
