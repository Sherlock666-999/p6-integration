"""Small conservative evidence rules shared by persisted news assessments."""

from __future__ import annotations

import re
import unicodedata
import hashlib
import json
from functools import lru_cache
from pathlib import Path


POSITIVE_RULES = (
    ("轉虧為盈", "強烈偏多", 2),
    ("獲利創高", "強烈偏多", 2),
    ("營收創高", "強烈偏多", 2),
    ("(?:營收|獲利|訂單|出貨|需求|毛利|淨利).{0,8}(?:大增|創新高|創高|上修|優於預期)", "強烈偏多", 2),
    ("(?:營收|獲利|訂單|出貨|需求|毛利|淨利).{0,8}(?:年增|月增|成長|增加|回升|增溫|滿載)", "偏多", 1),
    ("(?:年增|月增|成長|增加|回升|增溫|滿載|上修|優於預期).{0,8}(?:營收|獲利|訂單|出貨|需求|毛利|淨利)", "偏多", 1),
)
NEGATIVE_RULES = (
    ("轉盈為虧", "強烈偏空", -2),
    ("虧損擴大", "強烈偏空", -2),
    ("(?:營收|獲利|訂單|出貨|需求|毛利|淨利).{0,8}(?:大減|大幅下滑|大幅衰退|下修|轉虧|低於預期)", "強烈偏空", -2),
    ("(?:營收|獲利|訂單|出貨|需求|毛利|淨利).{0,8}(?:年減|月減|下滑|衰退|減少|取消|停工)", "偏空", -1),
    ("(?:年減|月減|下滑|衰退|減少|取消|停工|遭罰|違約).{0,8}(?:營收|獲利|訂單|出貨|需求|毛利|淨利)", "偏空", -1),
)

_DENIAL = re.compile(r"(?:否認|澄清.{0,12}(?:不實|錯誤|並非|沒有))", re.I)
_RUMOUR = re.compile(r"(?:傳聞|傳出|據傳|市場消息|市場傳出|外傳|網傳|未證實|尚未證實)", re.I)
_PLANNED_CONTRACT = re.compile(r"(?:預計|計畫|規劃|擬|有望|評估).{0,16}(?:簽約|簽署|簽訂|合約|訂單)", re.I)
_SIGNED_CONTRACT = re.compile(r"(?:已簽約|完成簽約|正式簽約|簽署合約|簽訂合約|已簽訂)", re.I)
_OUTLOOK = re.compile(r"(?:預計|預估|展望|目標|預期|規劃|將於|將在|有望)", re.I)
_COMPANY_ATTRIBUTION = re.compile(r"(?:本公司|公司表示|公司公告|公司證實|公司指出|公司說明|官方公告|公司預計|公司預估|業者表示|董事長表示|發言人表示|聲明指出)", re.I)
_OPERATION_DETAIL = re.compile(r"(?:營收|獲利|訂單|出貨|需求|毛利|淨利|庫存|產能|成本|客戶|合約|交期|違約|停工|投資|資本支出)", re.I)
_PERIOD = re.compile(r"(?:20\d{2}年(?:第?[一二三四1-4]季)?|20\d{2}[Qq][1-4]|(?:今年|明年)(?:上半年|下半年|第?[一二三四1-4]季)?)")
_CORRECTION = re.compile(r"(?:更正|修正|撤回|改為|更正為|更正後|訂正)", re.I)
_NEGOTIATION = re.compile(r"(?:洽談中|仍在洽談|正在洽談|協商中|尚在協商|尚未簽約|尚未簽訂)", re.I)
_PUBLISHER_PREFIX = re.compile(
    r"^(?:中央社|非凡新聞|財訊快報|經濟日報|工商時報|自由時報|聯合報|聯合新聞網|MoneyDJ|鉅亨網|ETtoday|中時新聞網|Yahoo股市)[：:／/\s-]*",
    re.I,
)
_SUPPORT_CATEGORY_IDS = frozenset({
    "board", "investment", "stage", "orders", "financial", "operating",
    "comparison", "corporate", "adverse", "outlook", "uncertain", "revision",
})


@lru_cache(maxsize=1)
def _lexicon_document() -> dict:
    path = Path(__file__).resolve().parents[1] / "data" / "news_lexicon_v1.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@lru_cache(maxsize=1)
def _lexicon_terms() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Load evidence-search phrases; terms locate excerpts and never add score."""
    data = _lexicon_document()
    chinese = []
    english = []
    for group in data.get("詞組分類", ()):
        if group.get("id") not in _SUPPORT_CATEGORY_IDS:
            continue
        chinese.extend(term for term in group.get("中文詞組", ()) if len(term) >= 2)
        english.extend(term for term in group.get("英文詞組", ()) if len(term) >= 3)
    return tuple(dict.fromkeys(chinese)), tuple(dict.fromkeys(english))


def evidence_topics(title: str, body: str) -> list[str]:
    """Describe source-supported topics without treating terms as sentiment."""
    text = body_without_headline(title, body)
    if len(normalized_text(text)) < 8:
        return []
    found = []
    for group in _lexicon_document().get("詞組分類", ()):
        if group.get("用途") not in {"事件辨識", "營運指標", "產業詞", "背景資訊"}:
            continue
        phrases = tuple(group.get("中文詞組", ())) + tuple(group.get("英文詞組", ()))
        if any(_phrase_present(text, phrase) for phrase in phrases):
            found.append(group.get("類別", "事件"))
    return list(dict.fromkeys(found))[:4]


def _phrase_present(text: str, phrase: str) -> bool:
    if phrase.isascii():
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(phrase.casefold()) + r"(?![a-z0-9])", text.casefold()))
    return phrase.casefold() in text.casefold()


def normalized_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(character for character in value if character.isalnum())


def classify_claim(body: str) -> str:
    """Classify the supplied body, never a headline's framing."""
    text = unicodedata.normalize("NFKC", body or "")
    if _DENIAL.search(text) and re.search(r"(?:簽約|簽署|簽訂|合約|訂單|傳聞|市場消息)", text):
        return "denied"
    if _RUMOUR.search(text):
        return "rumour"
    if _CORRECTION.search(text) and _OPERATION_DETAIL.search(text):
        return "correction"
    if _NEGOTIATION.search(text):
        return "negotiating"
    attributed = bool(_COMPANY_ATTRIBUTION.search(text))
    if attributed and (_PLANNED_CONTRACT.search(text) or _NEGOTIATION.search(text)):
        return "outlook"
    if attributed and _SIGNED_CONTRACT.search(text):
        return "confirmed"
    if attributed and _OUTLOOK.search(text):
        return "outlook"
    return "reported"


def body_without_headline(title: str, body: str) -> str:
    """Remove a copied headline before searching for directional evidence."""
    body_norm = normalized_text(body)
    title_norm = normalized_text(title)
    if not body_norm or not title_norm:
        return body_norm
    at = body_norm.find(title_norm)
    if at < 0:
        return body_norm
    return body_norm[:at] + body_norm[at + len(title_norm):]


def has_substantive_body(title: str, body: str) -> bool:
    body_norm = normalized_text(body)
    title_norm = normalized_text(title)
    if not body_norm or body_norm == title_norm:
        return False
    remainder = body_without_headline(title, body)
    if len(remainder) < 12 and not _OPERATION_DETAIL.search(remainder):
        return False
    # A copied headline plus generic padding is still headline-only evidence.
    return bool(
        re.search(r"\d", remainder)
        or re.search(r"(?:公司表示|公司公告|公司說明|公司指出|依財報|根據財報|官方公告|正式公告|actual|reported|according)", body, re.I)
        or _OPERATION_DETAIL.search(remainder)
        or len(remainder) >= 36
    )


def directional_signals(title: str, body: str):
    # Direction is determined from the body alone so headline rewrites cannot
    # change a score. Exact headline-only summaries are rejected separately.
    evidence = unicodedata.normalize("NFKC", body or "")
    positive = [
        (label, score, pattern, match.group(0))
        for pattern, label, score in POSITIVE_RULES
        if (match := re.search(pattern, evidence, re.I))
    ]
    negative = [
        (label, score, pattern, match.group(0))
        for pattern, label, score in NEGATIVE_RULES
        if (match := re.search(pattern, evidence, re.I))
    ]
    return positive, negative


def outlook_period(body: str) -> str | None:
    match = _PERIOD.search(body or "")
    return match.group(0) if match else None


def claim_label(status: str) -> str:
    return {
        "reported": "報導內容待核實",
        "confirmed": "內文稱已簽約",
        "outlook": "公司前瞻展望",
        "negotiating": "洽談中，尚未確認訂單／合約",
        "rumour": "市場傳聞待確認",
        "denied": "公司否認／澄清",
        "correction": "來源更正",
    }.get(status, "待確認")


def event_signature(title: str, body: str) -> str:
    """Stable same-story key for syndicated items with rewritten headlines."""
    evidence = unicodedata.normalize("NFKC", body or "")
    remainder = body_without_headline(title, evidence)
    # RSS providers often prepend a publisher name before an otherwise identical
    # copied article summary. Remove only that source label, never claim language.
    remainder = _PUBLISHER_PREFIX.sub("", remainder).strip()
    normalized = normalized_text(remainder)
    if len(normalized) >= 40:
        return hashlib.sha256(("body:" + normalized).encode("utf-8")).hexdigest()
    return hashlib.sha256(("headline:" + normalized_text(title)).encode("utf-8")).hexdigest()


_PROJECT_SITE = re.compile(r"(?:在|於|位於)([\u4e00-\u9fff0-9]{2,12}?(?:廠區|園區|工業區|工業園區|科學園區))")
_PROJECT_FACTORY = re.compile(r"(玻纖布|玻璃纖維布)(?:第)?([0-9０-９一二三四五六七八九十]+)廠")
_CHINESE_DIGITS = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}


def capacity_project_signature(company_key: str, title: str, body: str) -> str:
    """Identify the same specific board-approved capacity project across rewrites.

    Amounts and headline wording are deliberately excluded: location + named
    product/factory + company + decision stage form the identity. This avoids
    both counting syndicated copies twice and merging unrelated investments
    just because their budgets are similar.
    """
    text = unicodedata.normalize("NFKC", f"{title or ''} {body or ''}")
    if not company_key or not re.search(r"董事會.{0,50}(?:通過|決議|核准).{0,80}(?:投資|興建|擴建|建廠|擴產)", text):
        return ""
    site = _PROJECT_SITE.search(text)
    factory = _PROJECT_FACTORY.search(text)
    if not site or not factory:
        return ""

    phase = "board-plan"
    if re.search(r"(?:已|正式)?(?:開始)?(?:投產|量產|商轉|商業運轉)", text):
        phase = "operating"
    elif re.search(r"(?:已|正式)?(?:開工|動工|施工|設備進駐|試產)", text):
        phase = "construction"
    anchors = (
        normalized_text(company_key),
        normalized_text(site.group(1)),
        normalized_text(factory.group(1)),
        _CHINESE_DIGITS.get(factory.group(2), factory.group(2)),
        phase,
    )
    return "project:" + ":".join(anchors)


def capacity_project_details(title: str, body: str) -> dict[str, str]:
    """Describe the decision and planned production stage without implying output."""
    text = unicodedata.normalize("NFKC", f"{title or ''} {body or ''}")
    signature = capacity_project_signature("project", title, body)
    if not signature:
        return {}

    if re.search(r"董事會.{0,50}(?:通過|決議|核准)", text):
        decision = "報導稱董事會已通過／決議該投資計畫（此判斷仍屬媒體報導，非原始公告核實）。"
    else:
        decision = "報導描述投資計畫，尚未在可取得內容中核實董事會決議。"

    operating = bool(re.search(r"(?:已|正式)?(?:投產|量產|商轉|商業運轉)", text))
    production = "原文稱已投產或商轉，仍需核對正式營運資料。" if operating else "新廠與所列產能仍屬規劃；現有報導未證明已開工或投產。"
    capacity_match = re.search(r"(?:規劃|預計|目標)?\s*年產(?:能)?\s*([0-9.,]+\s*(?:億|萬)?\s*(?:公尺|米|噸|片|片/月|片/年|萬片))", text)
    capacity = capacity_match.group(1).replace(" ", "") if capacity_match else ""
    capacity_text = f"，報導所列規劃為年產{capacity}" if capacity else ""
    long_term = (
        f"若計畫落地{capacity_text}，可能擴大公司相關產品的供給能力；是否轉為營收與獲利，仍取決於完工、投產、客戶驗證、稼動率與資金成本，不能當成已實現訂單或收入。"
    )
    return {
        "decision_status": decision,
        "production_status": production,
        "planned_capacity": capacity,
        "long_term_impact": long_term,
    }


def story_signature(title: str, body: str, *, company_key: str = "") -> str:
    return capacity_project_signature(company_key, title, body) or event_signature(title, body)


def group_story_copies(
    rows, *, title_attr: str = "title", body_attr: str = "summary", company_key: str = ""
) -> dict[str, list]:
    """Group exact-content syndicated copies without using headline tone as weight."""
    groups: dict[str, list] = {}
    for row in rows:
        signature = story_signature(
            getattr(row, title_attr, ""), getattr(row, body_attr, ""), company_key=company_key
        )
        groups.setdefault(signature, []).append(row)
    return groups


def supporting_sentence(title: str, body: str, *, max_length: int = 320) -> str:
    """Return one exact, concise sentence that best supports an event claim."""
    if not has_substantive_body(title, body):
        return ""
    sentences = [
        part.strip()
        for part in re.split(r"(?<=[。！？!?；;])\s*|[\r\n]+", body or "")
        if part.strip()
    ]
    title_normalized = normalized_text(title)
    chinese_terms, english_terms = _lexicon_terms()

    def score(sentence: str) -> tuple[int, int]:
        normalized = normalized_text(sentence)
        if not normalized or normalized == title_normalized:
            return (-1, len(sentence))
        hits = sum(term in sentence for term in chinese_terms)
        lowered = sentence.casefold()
        hits += sum(
            bool(re.search(r"(?<![a-z0-9])" + re.escape(term.casefold()) + r"(?![a-z0-9])", lowered))
            for term in english_terms
        )
        if re.search(r"\d", sentence):
            hits += 1
        return hits, min(len(sentence), max_length)

    if not sentences:
        return ""
    candidate = max(sentences, key=score)
    if score(candidate)[0] <= 0:
        return ""
    return candidate if len(candidate) <= max_length else candidate[:max_length].rstrip() + "…"


def evidence_assessment(
    *,
    title: str,
    body: str,
    source_role: str,
    claim_status: str,
    relation_status: str,
) -> dict[str, str]:
    """Grade support for the concrete fact, not the number of reposts."""
    excerpt = supporting_sentence(title, body)
    if not excerpt or claim_status == "rumour" or relation_status == "unconfirmed":
        return {
            "level": "不足",
            "reason": "沒有可核對的內文支持句，或說法仍是傳聞／公司配對待確認。",
            "supporting_sentence": excerpt,
        }
    if relation_status == "industry":
        return {
            "level": "弱",
            "reason": "事件本身可追溯，但目前只有產業傳導，尚未證實所選公司取得訂單或承受該項變化。",
            "supporting_sentence": excerpt,
        }
    if source_role == "official":
        return {
            "level": "強",
            "reason": "原始發布者的公告／原始發言直接支持這項可核對事實；一份內容明確的正式來源即可列強，強度不因轉載數增加。",
            "supporting_sentence": excerpt,
        }
    if source_role in {"named_media", "rss_summary"}:
        return {
            "level": "中",
            "reason": "可追溯來源摘要或具名報導提供具體內容；原始公告或關鍵細節尚待核對。",
            "supporting_sentence": excerpt,
        }
    return {
        "level": "不足",
        "reason": "來源角色或原文支持不足，暫不作方向判斷。",
        "supporting_sentence": excerpt,
    }


def claim_status_label(status: str) -> str:
    return {
        "reported": "媒體報導，待核對原始文件",
        "confirmed": "已發生／已確認",
        "outlook": "公司展望或尚待完成",
        "negotiating": "洽談中，尚未確認訂單／合約",
        "rumour": "媒體推測／市場傳聞",
        "denied": "公司否認／澄清",
        "correction": "來源更正，需依更正後內容判讀",
    }.get(status, "待確認")


def event_date_hint(body: str) -> str:
    text = unicodedata.normalize("NFKC", body or "")
    patterns = (
        r"20\d{2}[-/.年]\s*\d{1,2}(?:[-/.月]\s*\d{1,2}日?)?",
        r"20\d{2}\s*[Qq][1-4]",
        r"20\d{2}年(?:第?[一二三四1-4]季)?",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return ""
