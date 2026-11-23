"""On-demand, cached Yahoo RSS reading and conservative source-traceable scoring."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import re
from types import SimpleNamespace

from django.db import IntegrityError, transaction
from django.utils import timezone

from market.models import (
    CompanyProfile,
    GlobalNewsSyncLog,
    GlobalNewsSyncState,
    Instrument,
    YahooStockNewsArticle,
    YahooStockNewsSyncState,
)
from market.providers.yahoo_stock_news import (
    FEED_HELP_URL,
    FEED_URL,
    TERMS_URL,
    YahooFeedError,
    YahooItem,
    fetch_feed,
)
from market.services.news_analysis import PROFILES
from market.services.news_evidence import (
    claim_label,
    classify_claim,
    directional_signals,
    has_substantive_body,
    outlook_period,
)
from market.services.stock_industries import INDUSTRIES


REFRESH_SECONDS = 900
GLOBAL_MIN_INTERVAL_SECONDS = 5
MAX_RETRY_SECONDS = 900
ARTICLE_RETENTION_DAYS = 7
MAX_ARTICLES_PER_INSTRUMENT = 20

EXTRA_ALIASES = {
    "1216": ("統一企業", "Uni-President"),
    "2330": ("台灣積體電路", "台積電", "TSMC"),
    "2603": ("長榮海運", "Evergreen Marine"),
    "2618": ("長榮航空", "長榮航", "EVA Air", "EVA Airways"),
    "2881": ("富邦金控", "富邦金", "Fubon Financial"),
}


def _retry_delay(failures: int) -> int:
    return min(MAX_RETRY_SECONDS, 60 * (2 ** min(max(failures - 1, 0), 4)))


def _global_throttle_state() -> GlobalNewsSyncState:
    state, _ = GlobalNewsSyncState.objects.get_or_create(
        source_key="yahoo-stock-rss",
        defaults={"source_name": "Yahoo 股市個股 RSS", "feed_url": FEED_URL},
    )
    if state.feed_url != FEED_URL:
        state.feed_url = FEED_URL
        state.save(update_fields=["feed_url", "updated_at"])
    return state


def queue_stock_news(instrument: Instrument, *, now=None) -> YahooStockNewsSyncState:
    current = now or timezone.now()
    state, _ = YahooStockNewsSyncState.objects.get_or_create(instrument=instrument)
    if state.status in {YahooStockNewsSyncState.Status.QUEUED, YahooStockNewsSyncState.Status.RUNNING}:
        return state
    if state.next_attempt_at and state.next_attempt_at > current:
        return state
    if state.last_success_at and state.last_success_at + timedelta(seconds=REFRESH_SECONDS) > current:
        return state
    state.status = YahooStockNewsSyncState.Status.QUEUED
    state.requested_at = current
    state.next_attempt_at = current
    state.last_error_code = ""
    state.save(update_fields=["status", "requested_at", "next_attempt_at", "last_error_code", "updated_at"])
    return state


def _alias_matches(alias: str, text: str) -> bool:
    if alias.isascii() and re.fullmatch(r"[a-z0-9 .&-]+", alias, re.I):
        return re.search(r"(?<![a-z0-9])" + re.escape(alias.strip()) + r"(?![a-z0-9])", text, re.I) is not None
    return alias.casefold() in text.casefold()


def _company_aliases(instrument: Instrument, profile: CompanyProfile | None) -> tuple[str, ...]:
    values = [instrument.name]
    if profile:
        values.extend((profile.short_name, profile.full_name, profile.english_alias))
    manual = PROFILES.get(instrument.symbol)
    if manual:
        values.extend(manual.aliases)
    values.extend(EXTRA_ALIASES.get(instrument.symbol, ()))
    return tuple(sorted({value.strip() for value in values if len(value.strip()) >= 2}, key=len, reverse=True))


def _direct_company_match(instrument: Instrument, aliases: tuple[str, ...], title: str) -> str | None:
    profile_aliases = list(
        CompanyProfile.objects.filter(exchange=instrument.exchange)
        .exclude(symbol=instrument.symbol)
        .values_list("short_name", flat=True)
    )
    # 長榮 is a prefix of 長榮航; the longer other company name wins.
    for alias in aliases:
        if alias.isascii() and re.fullmatch(r"\d{4,6}", alias):
            if re.search(r"(?<!\d)" + re.escape(alias) + r"(?!\d)", title):
                return alias
            continue
        if not _alias_matches(alias, title):
            continue
        if not alias.isascii():
            if any(other == alias for other in profile_aliases):
                continue
            if any(other and other.startswith(alias) and other in title for other in profile_aliases):
                continue
        return alias
    return None


def _industry_match(code: str, title: str) -> tuple[str, tuple[str, ...], str] | None:
    spec = INDUSTRIES.get(code)
    if not spec:
        return None
    label, terms, reason = spec
    hits = tuple(term for term in terms if term.casefold() in title.casefold())
    return (label, hits, reason) if hits else None


def assess_yahoo_article(
    instrument: Instrument, item: YahooItem, profile: CompanyProfile | None = None
) -> dict | None:
    """Only classify items with explicit company/sector text; never infer from price movement."""
    aliases = _company_aliases(instrument, profile)
    direct_alias = _direct_company_match(instrument, aliases, item.title)
    body_alias = _direct_company_match(instrument, aliases, item.summary)
    claim_status = classify_claim(item.summary)
    positive, negative = directional_signals(item.title, item.summary)
    substantive = has_substantive_body(item.title, item.summary)

    if direct_alias:
        relation_status = "direct"
        category = "yahoo_stock_news"
        relation_reason = f"標題直接提及公司識別名稱「{direct_alias}」"
    elif body_alias:
        relation_status = "unconfirmed"
        category = "yahoo_stock_news"
        if claim_status in {"denied", "rumour", "negotiating"}:
            disposition = (
                "已撤回該傳聞方向分數" if claim_status == "denied"
                else "尚未簽約或確認訂單，不計入已實現方向分數" if claim_status == "negotiating"
                else "尚未正式證實，不計入方向分數"
            )
            return {
                "category": category,
                "claim_status": claim_status,
                "relation_status": relation_status,
                "sentiment": "待確認",
                "confidence": "低",
                "score": None,
                "reason": f"僅 RSS 摘要提及「{body_alias}」；{claim_label(claim_status)}，{disposition}。",
                "evidence_terms": [body_alias, claim_label(claim_status)],
                "include_in_overall": False,
            }
        return {
            "category": category,
            "claim_status": claim_status,
            "relation_status": relation_status,
            "sentiment": "待確認",
            "confidence": "低",
            "score": None,
            "reason": f"僅 RSS 摘要提及「{body_alias}」，標題未明確指向本公司；摘要不足以確認事件關係與影響方向，不納入綜合情緒。",
            "evidence_terms": [body_alias],
            "include_in_overall": False,
        }
    else:
        industry = _industry_match(profile.industry_code, item.title) if profile else None
        if not industry:
            return None
        industry_name, industry_hits, transmission = industry
        relation_status = "industry"
        category = "industry_news"
        relation_reason = f"標題涉及{industry_name}關鍵字「{industry_hits[0]}」；{transmission}"

    if claim_status in {"denied", "rumour", "negotiating"}:
        disposition = (
            "已撤回該傳聞的方向分數" if claim_status == "denied"
            else "尚未簽約或確認訂單，不計入已實現方向分數" if claim_status == "negotiating"
            else "尚未由正式來源證實，不計入方向分數"
        )
        return {
            "category": category,
            "claim_status": claim_status,
            "relation_status": relation_status,
            "sentiment": "待確認",
            "confidence": "低",
            "score": None,
            "reason": f"{relation_reason}；{claim_label(claim_status)}，{disposition}。請以公司公告核實。",
            "evidence_terms": [claim_label(claim_status)],
            "include_in_overall": False,
        }

    positive_signals, negative_signals = positive, negative
    if positive_signals and negative_signals:
        return {
            "category": category,
            "claim_status": claim_status,
            "relation_status": relation_status,
            "sentiment": "待確認",
            "confidence": "低",
            "score": None,
            "reason": f"{relation_reason}；RSS 摘要同時出現偏多與偏空營運訊號，方向互相衝突，待核對原文後再判斷。",
            "evidence_terms": ["多空訊號並存"],
            "include_in_overall": False,
        }
    selected = positive_signals or negative_signals
    if not selected or not substantive:
        detail = "RSS 摘要僅重述標題或缺少可核對內文" if not substantive else "RSS 內文未含可追溯的營運方向訊號"
        return {
            "category": category,
            "claim_status": claim_status,
            "relation_status": relation_status,
            "sentiment": "待確認",
            "confidence": "低",
            "score": None,
            "reason": f"{relation_reason}；{detail}，不納入綜合情緒。",
            "evidence_terms": [],
            "include_in_overall": False,
        }

    label, score, _pattern, _phrase = max(selected, key=lambda row: abs(row[1]))
    signal_terms = list(dict.fromkeys(
        phrase for candidate, _score, _rule, phrase in selected if candidate == label
    ))
    # Yahoo provides only an RSS summary. Keep confidence capped at medium, and require
    # the directional operating evidence to occur in the supplied summary before aggregation.
    selected_patterns = [rule for candidate, _score, rule, _phrase in selected if candidate == label]
    evidence_in_summary = bool(selected_patterns) and any(
        re.search(pattern, item.summary, re.I) for pattern in selected_patterns
    )
    confidence = "中" if evidence_in_summary and claim_status != "outlook" else "低"
    include = evidence_in_summary
    sentiment = label
    if relation_status == "industry":
        confidence = "低"
        include = evidence_in_summary
    evidence = "、".join(signal_terms[:2]) or label
    caveat = "信心最高標為中；依 Yahoo RSS 內文摘要判讀，請開啟原文核實。"
    if claim_status == "outlook":
        period = outlook_period(item.summary)
        caveat = f"屬公司前瞻展望{f'（期間：{period}）' if period else ''}，不是已實現營收；信心標為低。"
    if relation_status == "industry":
        caveat = "產業傳導屬間接且公司曝險未知；信心標為低，請開啟原文核實。"
    reason = f"{relation_reason}；RSS 摘要可追溯到營運訊號「{evidence}」，本機依訊號方向判為{sentiment}。{caveat}"
    return {
        "category": category,
        "claim_status": claim_status,
        "relation_status": relation_status,
        "sentiment": sentiment,
        "confidence": confidence,
        "score": score,
        "reason": reason,
        "evidence_terms": signal_terms[:4],
        "include_in_overall": include,
    }


def _publisher_from_summary(summary: str) -> str:
    for name in (
        "中央社", "非凡新聞", "財訊快報", "經濟日報", "工商時報", "自由時報",
        "聯合報", "聯合新聞網", "MoneyDJ", "鉅亨網", "ETtoday", "中時新聞網", "Yahoo股市",
    ):
        if name.casefold() in summary[:120].casefold():
            return name
    return "未標示"


def _item_key(item: YahooItem) -> str:
    return hashlib.sha256(item.original_url.encode("utf-8")).hexdigest()


def reassess_saved_articles(instrument: Instrument) -> int:
    """Apply the current evidence rules to cached RSS bodies without network access."""
    profile = CompanyProfile.objects.filter(exchange=instrument.exchange, symbol=instrument.symbol).first()
    changed = 0
    rows = YahooStockNewsArticle.objects.filter(instrument=instrument)
    for row in rows.iterator():
        assessment = assess_yahoo_article(
            instrument, SimpleNamespace(title=row.title, summary=row.summary), profile
        )
        if assessment is None:
            row.delete()
            changed += 1
            continue
        updates = []
        for field, value in assessment.items():
            if getattr(row, field) != value:
                setattr(row, field, value)
                updates.append(field)
        if updates:
            row.save(update_fields=updates)
            changed += 1
    return changed


def _sync_one(state: YahooStockNewsSyncState, *, now=None) -> GlobalNewsSyncLog:
    current = now or timezone.now()
    instrument = state.instrument
    source_key = f"yahoo-stock:{instrument.exchange.lower()}:{instrument.symbol}"
    log = GlobalNewsSyncLog.objects.create(
        source_key=source_key,
        source_name=f"Yahoo 股市 RSS｜{instrument.symbol} {instrument.name}",
        started_at=current,
        status="running",
    )
    state.status = YahooStockNewsSyncState.Status.RUNNING
    state.last_attempt_at = current
    state.save(update_fields=["status", "last_attempt_at", "updated_at"])
    throttle = _global_throttle_state()
    throttle.last_attempt_at = current
    throttle.next_attempt_at = current + timedelta(seconds=GLOBAL_MIN_INTERVAL_SECONDS)
    throttle.save(update_fields=["last_attempt_at", "next_attempt_at", "updated_at"])
    try:
        items, http_status, etag, last_modified = fetch_feed(
            instrument.symbol, etag=state.etag, last_modified=state.last_modified
        )
    except YahooFeedError as exc:
        finished = timezone.now()
        state.failure_count += 1
        state.status = YahooStockNewsSyncState.Status.FAILED
        state.last_http_status = exc.http_status
        state.last_error_code = exc.code
        state.next_attempt_at = finished + timedelta(seconds=_retry_delay(state.failure_count))
        state.save(update_fields=[
            "status", "failure_count", "last_http_status", "last_error_code", "next_attempt_at", "updated_at",
        ])
        log.status = "failed"
        log.http_status = exc.http_status
        log.error_code = exc.code
        log.finished_at = finished
        log.save(update_fields=["status", "http_status", "error_code", "finished_at"])
        throttle.last_http_status = exc.http_status
        throttle.last_error_code = exc.code
        throttle.failure_count += 1
        throttle.save(update_fields=["last_http_status", "last_error_code", "failure_count", "updated_at"])
        return log

    fetched = len(items)
    inserted = 0
    duplicates = 0
    profile = CompanyProfile.objects.filter(exchange=instrument.exchange, symbol=instrument.symbol).first()
    if http_status != 304:
        cutoff = timezone.now() - timedelta(days=ARTICLE_RETENTION_DAYS)
        for item in items:
            if item.published_at < cutoff:
                continue
            assessment = assess_yahoo_article(instrument, item, profile)
            if assessment is None:
                YahooStockNewsArticle.objects.filter(
                    instrument=instrument, item_key=_item_key(item)
                ).delete()
                continue
            defaults = {
                "title": item.title,
                "summary": item.summary,
                "publisher": _publisher_from_summary(item.summary),
                "original_url": item.original_url,
                "published_at": item.published_at,
                "fetched_at": timezone.now(),
                **assessment,
            }
            try:
                with transaction.atomic():
                    _article, created = YahooStockNewsArticle.objects.update_or_create(
                        instrument=instrument,
                        item_key=_item_key(item),
                        defaults=defaults,
                    )
                    if created:
                        inserted += 1
                    else:
                        duplicates += 1
            except IntegrityError:
                duplicates += 1

        YahooStockNewsArticle.objects.filter(
            instrument=instrument, published_at__lt=cutoff
        ).delete()
        old_ids = list(
            YahooStockNewsArticle.objects.filter(instrument=instrument)
            .order_by("-published_at", "-id")
            .values_list("id", flat=True)[MAX_ARTICLES_PER_INSTRUMENT:]
        )
        if old_ids:
            YahooStockNewsArticle.objects.filter(id__in=old_ids).delete()

    finished = timezone.now()
    state.status = YahooStockNewsSyncState.Status.SUCCESS
    state.last_success_at = finished
    state.next_attempt_at = finished + timedelta(seconds=REFRESH_SECONDS)
    state.etag = etag
    state.last_modified = last_modified
    state.last_http_status = http_status
    state.last_error_code = ""
    state.failure_count = 0
    state.last_fetched_count = fetched
    state.last_inserted_count = inserted
    state.save(update_fields=[
        "status", "last_success_at", "next_attempt_at", "etag", "last_modified", "last_http_status",
        "last_error_code", "failure_count", "last_fetched_count", "last_inserted_count", "updated_at",
    ])
    throttle.last_success_at = finished
    throttle.last_http_status = http_status
    throttle.last_error_code = ""
    throttle.failure_count = 0
    throttle.last_fetched_count = fetched
    throttle.last_inserted_count = inserted
    throttle.save(update_fields=[
        "last_success_at", "last_http_status", "last_error_code", "failure_count",
        "last_fetched_count", "last_inserted_count", "updated_at",
    ])
    log.status = "not_modified" if http_status == 304 else "success"
    log.http_status = http_status
    log.fetched_count = fetched
    log.inserted_count = inserted
    log.duplicate_count = duplicates
    log.finished_at = finished
    log.save(update_fields=[
        "status", "http_status", "fetched_count", "inserted_count", "duplicate_count", "finished_at",
    ])
    from market.services.stock_evaluations import queue_news_evaluation
    queue_news_evaluation(instrument)
    return log


def sync_due_stock_news(*, now=None, limit: int = 1) -> list[GlobalNewsSyncLog]:
    current = now or timezone.now()
    throttle = _global_throttle_state()
    if throttle.next_attempt_at and throttle.next_attempt_at > current:
        return []
    rows = YahooStockNewsSyncState.objects.filter(
        status=YahooStockNewsSyncState.Status.QUEUED,
        next_attempt_at__lte=current,
        instrument__active=True,
        instrument__asset_type=Instrument.AssetType.ORDINARY_STOCK,
    ).select_related("instrument").order_by("requested_at", "id")[:max(1, min(limit, 3))]
    results = []
    for state in rows:
        results.append(_sync_one(state, now=current))
    return results


def yahoo_articles_for(instrument: Instrument, limit: int) -> tuple[list[YahooStockNewsArticle], YahooStockNewsSyncState | None]:
    current = timezone.now()
    state = YahooStockNewsSyncState.objects.filter(instrument=instrument).first()
    if state is None or (
        state.status not in {YahooStockNewsSyncState.Status.QUEUED, YahooStockNewsSyncState.Status.RUNNING}
        and (state.next_attempt_at is None or state.next_attempt_at <= current)
    ):
        state = queue_stock_news(instrument, now=current)
    cutoff = current - timedelta(days=ARTICLE_RETENTION_DAYS)
    rows = list(
        YahooStockNewsArticle.objects.filter(instrument=instrument, published_at__gte=cutoff)
        .order_by("-published_at", "-id")[:limit]
    )
    return rows, state


def source_urls() -> dict[str, str]:
    return {"feed_help_url": FEED_HELP_URL, "terms_url": TERMS_URL}
