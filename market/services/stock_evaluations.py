"""Coalesced MySQL-backed per-stock news and entry evaluation cache."""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import hashlib
import json
import re
from types import SimpleNamespace

from django.db import IntegrityError, transaction
from django.conf import settings
from django.utils import timezone

from market.models import (
    CompanyAnnouncement,
    CompanyProfile,
    GlobalNewsEvent,
    Instrument,
    IntradayQuoteCache,
    StockEvaluation,
    StockEvaluationRevision,
    YahooStockNewsArticle,
)
from market.services.news_analysis import PROFILES, assess_news, event_key
from market.services.news_evidence import group_story_copies, normalized_text
from market.services.stock_industries import INDUSTRIES
from market.services.yahoo_stock_news import EXTRA_ALIASES, MAX_ARTICLES_PER_INSTRUMENT, yahoo_articles_for


NEWS_RULES_VERSION = "news-evidence-v6"
NEWS_SNAPSHOT_VERSION = "news-source-identity-v2"
ENTRY_RULES_VERSION = "minute-entry-v1"
NEWS_PERIOD_DAYS = 7
NEWS_EVENT_LIMIT = 60
NEWS_RESULT_LIMIT = 30
LEASE_SECONDS = 300
REVISION_RETENTION = 50


def _digest(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _aliases(instrument, profile):
    values = {instrument.name}
    if profile:
        values.update((profile.short_name, profile.full_name, profile.english_alias))
    if instrument.symbol in EXTRA_ALIASES:
        values.update(EXTRA_ALIASES[instrument.symbol])
    legacy = PROFILES.get(instrument.symbol)
    if legacy:
        values.update(legacy.aliases)
    return [value.casefold().strip() for value in values if value and len(value.strip()) > 1]


def _matches_company(text: str, aliases: list[str]) -> bool:
    raw = (text or "").casefold()
    folded = normalized_text(raw)
    for alias in aliases:
        if alias.isascii() and re.fullmatch(r"[a-z0-9 .&-]+", alias):
            if re.search(r"(?<![a-z0-9])" + re.escape(alias.strip()) + r"(?![a-z0-9])", raw):
                return True
        elif normalized_text(alias) and normalized_text(alias) in folded:
            return True
    return False


def _global_event_applies(instrument, profile, event, aliases) -> bool:
    impact = assess_news(instrument.symbol, event.title, event.summary_zh, tuple(event.fact_codes or ()))
    if impact.relation_status != "insufficient":
        return True
    if _matches_company(f"{event.title} {event.summary_zh}", aliases):
        return True
    industry = INDUSTRIES.get(profile.industry_code if profile else "")
    if industry:
        return any(term.casefold() in event.title.casefold() for term in industry[1])
    return False


def _snapshot(instrument):
    """Return relevant source fingerprints, a stable snapshot hash and newest source time."""
    cutoff = timezone.now() - timedelta(days=NEWS_PERIOD_DAYS)
    profile = CompanyProfile.objects.filter(exchange=instrument.exchange, symbol=instrument.symbol).first()
    aliases = _aliases(instrument, profile)
    entries = {"__snapshot_schema__": _digest(NEWS_SNAPSHOT_VERSION)}
    source_times = []
    expiry_times = []

    events = list(
        GlobalNewsEvent.objects.filter(published_at__gte=cutoff)
        .prefetch_related("articles")
        .order_by("-published_at", "-id")[:NEWS_EVENT_LIMIT]
    )
    for event in events:
        if not _global_event_applies(instrument, profile, event, aliases):
            continue
        identity = "global:" + (event.event_key or event_key(event.title))
        articles = sorted(event.articles.all(), key=lambda article: (article.source_key, article.url_sha256))
        entries[identity] = _digest({
            "title": event.title,
            "category": event.category,
            "summary": event.summary_zh,
            "facts": event.fact_codes,
            "published": event.published_at,
            "articles": [{
                "source": article.source_key,
                "url": article.url_sha256,
                "title": article.title,
                "body": _digest(article.source_text or ""),
                "published": article.published_at,
                "fetched": article.fetched_at,
            } for article in articles],
        })
        source_times.extend(article.fetched_at for article in event.articles.all() if article.fetched_at)
        source_times.extend((event.updated_at, event.published_at))
        if event.published_at:
            expiry_times.append(event.published_at + timedelta(days=NEWS_PERIOD_DAYS))

    yahoo_rows = list(YahooStockNewsArticle.objects.filter(
        instrument=instrument, published_at__gte=cutoff
    ).order_by("-published_at", "-id")[:MAX_ARTICLES_PER_INSTRUMENT])
    # Story signatures intentionally change when facts change. Keep a separate
    # source identity so a correction at the same URL can be traced across that
    # change, without treating the URL as an extra scored event.
    for row in yahoo_rows:
        if not row.original_url:
            continue
        entries["yahoo-source:" + _digest(row.original_url)] = _digest({
            "body": row.summary or "", "claim_status": row.claim_status,
            "sentiment": row.sentiment, "score": row.score, "reason": row.reason,
            "published": row.published_at,
        })
    yahoo_groups = group_story_copies(yahoo_rows, company_key=instrument.symbol)
    for signature, copies in yahoo_groups.items():
        # Copies of a board-approved capacity project share one story identity;
        # preserve their citations in one fingerprint and expire from the first
        # publication rather than letting a repost extend the seven-day window.
        row = max(copies, key=lambda item: (
            item.publisher != "未標示", len(item.summary or ""), item.published_at, -item.id
        ))
        identity = "yahoo:" + signature
        entries[identity] = _digest({
            "evidence_signature": signature,
            "claim_status": row.claim_status,
            "sentiment": row.sentiment,
            "score": row.score,
            "reason": row.reason,
            "copies": [{
                "source": copy.publisher,
                "title": copy.title,
                "body": _digest(copy.summary or ""),
                "url": copy.original_url,
                "published": copy.published_at,
            } for copy in copies],
        })
        source_times.extend(
            timestamp
            for copy in copies
            for timestamp in (copy.fetched_at, copy.published_at)
            if timestamp
        )
        earliest_published = min((copy.published_at for copy in copies if copy.published_at), default=None)
        if earliest_published:
            expiry_times.append(earliest_published + timedelta(days=NEWS_PERIOD_DAYS))

    announcements = CompanyAnnouncement.objects.filter(
        exchange=instrument.exchange, symbol=instrument.symbol, published_at__gte=cutoff
    ).order_by("-published_at", "-id")[:NEWS_RESULT_LIMIT]
    for row in announcements:
        identity = "announcement:" + row.event_key
        entries[identity] = _digest({
            "title": row.title,
            "description": row.description,
            "source_url": row.source_url,
            "published": row.published_at,
        })
        source_times.extend((row.first_seen_at, row.published_at))
        expiry_times.append(row.published_at + timedelta(days=NEWS_PERIOD_DAYS))

    snapshot = dict(sorted(entries.items()))
    fingerprint = _digest({
        "rules": NEWS_RULES_VERSION,
        "snapshot_version": NEWS_SNAPSHOT_VERSION,
        "exchange": instrument.exchange,
        "symbol": instrument.symbol,
        "name": instrument.name,
        "profile": {
            "short_name": profile.short_name,
            "full_name": profile.full_name,
            "english_alias": profile.english_alias,
            "industry": profile.industry_code,
        } if profile else {},
        "snapshot": snapshot,
    })
    return fingerprint, snapshot, max(source_times, default=None), min(expiry_times, default=None)


def _change_reason(old_snapshot: dict, new_snapshot: dict, old_version: int) -> str:
    if old_version == 0:
        return "first_evaluation"
    old = old_snapshot or {}
    if old.get("__snapshot_schema__") != new_snapshot.get("__snapshot_schema__"):
        return "source_identity_updated"
    common = old.keys() & new_snapshot.keys()
    if any(old[key] != new_snapshot[key] for key in common):
        return "evidence_correction"
    if new_snapshot.keys() - old.keys():
        return "new_evidence"
    if old.keys() - new_snapshot.keys():
        return "statistics_window_expired"
    return "source_data_changed"


def _state(instrument):
    try:
        row, _created = StockEvaluation.objects.get_or_create(instrument=instrument)
    except IntegrityError:
        row = StockEvaluation.objects.get(instrument=instrument)
    return row


def _queue_state(instrument):
    fingerprint, snapshot, _as_of, expires_at = _snapshot(instrument)
    current = timezone.now()
    with transaction.atomic():
        row = _state(instrument)
        row = StockEvaluation.objects.select_for_update().get(pk=row.pk)
        changed = False
        if row.news_version == 0 or fingerprint != row.news_input_hash:
            requested_changed = fingerprint != row.news_requested_hash
            lease_expired = row.news_status == "running" and row.news_lease_until and row.news_lease_until <= current
            if row.news_status not in {"queued", "running"} or requested_changed or lease_expired:
                row.news_status = "queued"
                row.news_requested_hash = fingerprint
                row.news_requested_snapshot = snapshot
                row.news_requested_at = current
                row.news_expires_at = expires_at
                row.news_change_reason = _change_reason(row.news_input_snapshot, snapshot, row.news_version)
                row.news_error_code = ""
                changed = True
            elif row.news_status == "running" and requested_changed:
                row.news_status = "queued"
                row.news_requested_hash = fingerprint
                row.news_requested_snapshot = snapshot
                row.news_requested_at = current
                row.news_expires_at = expires_at
                row.news_change_reason = _change_reason(row.news_input_snapshot, snapshot, row.news_version)
                changed = True
        if row.entry_version == 0 and row.entry_status not in {"queued", "running"}:
            row.entry_status = "queued"
            row.entry_change_reason = "first_evaluation"
            changed = True
        if changed:
            row.save()
        return StockEvaluation.objects.get(pk=row.pk)


def queue_news_evaluation(instrument):
    """Recheck one known stock after its own source has been synchronized."""
    return _queue_state(instrument)


def queue_saved_evaluations_for_global_events(event_ids):
    """Queue only previously evaluated stocks related to changed global events."""
    ids = {int(value) for value in event_ids if value}
    if not ids:
        return []
    cutoff = timezone.now() - timedelta(days=NEWS_PERIOD_DAYS)
    events = list(GlobalNewsEvent.objects.filter(pk__in=ids, published_at__gte=cutoff))
    if not events:
        return []
    states = list(
        StockEvaluation.objects.select_related("instrument")
        .filter(
            instrument__active=True,
            instrument__asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        .order_by("id")
    )
    profiles = {
        (profile.exchange, profile.symbol): profile
        for profile in CompanyProfile.objects.filter(
            exchange__in={state.instrument.exchange for state in states},
            symbol__in={state.instrument.symbol for state in states},
        )
    } if states else {}
    queued = []
    for state in states:
        instrument = state.instrument
        profile = profiles.get((instrument.exchange, instrument.symbol))
        aliases = _aliases(instrument, profile)
        if not any(_global_event_applies(instrument, profile, event, aliases) for event in events):
            continue
        result = _queue_state(instrument)
        if result.news_status == "queued":
            queued.append({"exchange": instrument.exchange, "symbol": instrument.symbol})
    return queued


def queue_expired_evaluations(*, now=None):
    """Schedule only saved stock summaries whose seven-day window has elapsed."""
    current = now or timezone.now()
    ids = list(
        StockEvaluation.objects.filter(news_status="ready", news_expires_at__lte=current)
        .order_by("news_expires_at", "id").values_list("id", flat=True)[:500]
    )
    queued = 0
    for state in StockEvaluation.objects.filter(pk__in=ids).select_related("instrument"):
        if _queue_state(state.instrument).news_status == "queued":
            queued += 1
    return queued


def queue_entry_if_input_changed(instrument, *, reason="completed_minute_candle", precomputed=None):
    """Coalesce entry recomputations by the full saved minute-bar input fingerprint."""
    from market.services.minute_candles import build_entry_evaluation

    _result, _as_of, fingerprint = precomputed or build_entry_evaluation(instrument)
    with transaction.atomic():
        state = _state(instrument)
        state = StockEvaluation.objects.select_for_update().get(pk=state.pk)
        if fingerprint == state.entry_input_hash and state.entry_version:
            desired_status = "ready" if (
                _result.get("rating") or _result.get("last_session_rating")
                or _result.get("preliminary_rating") or _result.get("preliminary_last_session_rating")
            ) else "unavailable"
            if state.entry_status != desired_status and state.entry_status not in {"queued", "running"}:
                state.entry_status = desired_status
                state.save(update_fields=["entry_status", "updated_at"])
            return state
        if state.entry_status == "queued":
            return state
        state.entry_status = "queued"
        state.entry_change_reason = reason[:40]
        state.save(update_fields=["entry_status", "entry_change_reason", "updated_at"])
        return state


def _entry_result(instrument):
    from market.services.minute_candles import build_entry_evaluation
    result, data_as_of, input_hash = build_entry_evaluation(instrument)
    result.setdefault("composite_rules_version", result.get("rules_version"))
    result["individual_rules_version"] = ENTRY_RULES_VERSION
    return result, data_as_of, input_hash


def _record_revision(state, kind, version, input_hash, data_as_of, evaluated_at, reason, result):
    StockEvaluationRevision.objects.create(
        evaluation=state,
        kind=kind,
        version=version,
        input_hash=input_hash,
        data_as_of=data_as_of,
        evaluated_at=evaluated_at,
        change_reason=reason,
        result=result,
    )
    excess = list(
        StockEvaluationRevision.objects.filter(evaluation=state, kind=kind)
        .order_by("-version").values_list("pk", flat=True)[REVISION_RETENTION:]
    )
    if excess:
        StockEvaluationRevision.objects.filter(pk__in=excess).delete()


def _process_entry(state_id):
    now = timezone.now()
    with transaction.atomic():
        state = StockEvaluation.objects.select_for_update().select_related("instrument").get(pk=state_id)
        if state.entry_status != "queued":
            return False
        state.entry_status = "running"
        state.save(update_fields=["entry_status", "updated_at"])
        instrument = state.instrument

    result, data_as_of, input_hash = _entry_result(instrument)
    evaluated_at = timezone.now()
    _latest_result, _latest_as_of, latest_hash = _entry_result(instrument)
    with transaction.atomic():
        state = StockEvaluation.objects.select_for_update().get(pk=state_id)
        if state.entry_status != "running":
            return False
        if latest_hash != input_hash:
            state.entry_status = "queued"
            state.entry_change_reason = "new_candle_during_calculation"
            state.save(update_fields=["entry_status", "entry_change_reason", "updated_at"])
            return False
        version = state.entry_version + 1
        state.entry_result = result
        state.entry_input_hash = input_hash
        state.entry_data_as_of = data_as_of
        state.entry_evaluated_at = evaluated_at
        state.entry_version = version
        state.entry_calculation_count += 1
        state.entry_change_reason = state.entry_change_reason or "completed_minute_candle"
        state.entry_status = "ready" if (
            result.get("rating") or result.get("last_session_rating")
            or result.get("preliminary_rating") or result.get("preliminary_last_session_rating")
        ) else "unavailable"
        state.save()
        _record_revision(state, "entry", version, input_hash, data_as_of, evaluated_at,
                         state.entry_change_reason, result)
    return True


def _process_news(state_id, limit=NEWS_RESULT_LIMIT):
    with transaction.atomic():
        state = StockEvaluation.objects.select_for_update().select_related("instrument").get(pk=state_id)
        if state.news_status != "queued":
            return False
        instrument = state.instrument
        target_hash = state.news_requested_hash
        target_snapshot = state.news_requested_snapshot
        change_reason = state.news_change_reason or "new_evidence"
        state.news_status = "running"
        state.news_lease_until = timezone.now() + timedelta(seconds=LEASE_SECONDS)
        state.save(update_fields=["news_status", "news_lease_until", "updated_at"])

    from market.services.yahoo_stock_news import reassess_saved_articles
    reassess_saved_articles(instrument)
    before_hash, before_snapshot, _, before_expiry = _snapshot(instrument)
    if before_hash != target_hash:
        with transaction.atomic():
            state = StockEvaluation.objects.select_for_update().get(pk=state_id)
            if state.news_requested_hash != target_hash:
                state.news_status = "queued"
                state.news_lease_until = None
                state.save(update_fields=["news_status", "news_lease_until", "updated_at"])
                return False
            state.news_requested_hash = before_hash
            state.news_requested_snapshot = before_snapshot
            state.news_expires_at = before_expiry
            state.news_change_reason = _change_reason(state.news_input_snapshot, before_snapshot, state.news_version)
            state.save()
        target_hash = before_hash
        target_snapshot = before_snapshot
        change_reason = _change_reason(state.news_input_snapshot, before_snapshot, state.news_version)

    # Existing builder performs no network I/O; Yahoo refresh is only queued and read from MySQL.
    from market.services.global_news import build_news_payload

    result = build_news_payload(instrument.symbol, limit=limit, exchange=instrument.exchange)
    after_hash, after_snapshot, data_as_of, expires_at = _snapshot(instrument)
    computed_at = timezone.now()
    with transaction.atomic():
        state = StockEvaluation.objects.select_for_update().get(pk=state_id)
        state.news_calculation_count += 1
        if state.news_requested_hash != target_hash or after_hash != target_hash:
            state.news_status = "queued"
            state.news_requested_hash = after_hash
            state.news_requested_snapshot = after_snapshot
            state.news_expires_at = expires_at
            state.news_requested_at = computed_at
            state.news_change_reason = _change_reason(state.news_input_snapshot, after_snapshot, state.news_version)
            state.news_lease_until = None
            state.save()
            return False
        version = state.news_version + 1
        state.news_result = result
        state.news_input_hash = target_hash
        state.news_input_snapshot = target_snapshot
        state.news_data_as_of = data_as_of
        state.news_expires_at = expires_at
        state.news_evaluated_at = computed_at
        state.news_version = version
        state.news_status = "ready"
        state.news_lease_until = None
        state.news_error_code = ""
        state.news_change_reason = change_reason
        state.save()
        _record_revision(state, "news", version, target_hash, data_as_of, computed_at,
                         change_reason, result)
    return True


def process_stock_evaluations(*, limit=20):
    """Process only coalesced work rows; duplicate requests share one version."""
    queue_expired_evaluations()
    current = timezone.now()
    ids = list(
        StockEvaluation.objects.filter(news_status="queued")
        .order_by("news_requested_at", "id").values_list("id", flat=True)[:max(1, min(limit, 100))]
    )
    remaining = max(0, limit - len(ids))
    if remaining:
        ids.extend(
            StockEvaluation.objects.filter(news_status__in=["ready", "idle", "failed"], entry_status="queued")
            .order_by("updated_at", "id").values_list("id", flat=True)[:remaining]
        )
    completed = []
    for state_id in dict.fromkeys(ids):
        try:
            news_changed = _process_news(state_id)
            if news_changed:
                completed.append({"id": state_id, "kind": "news"})
                state = StockEvaluation.objects.get(pk=state_id)
                queue_entry_if_input_changed(state.instrument, reason="news_evidence_updated")
            state = StockEvaluation.objects.get(pk=state_id)
            if state.entry_status == "queued" and _process_entry(state_id):
                completed.append({"id": state_id, "kind": "entry"})
        except (StockEvaluation.DoesNotExist, IntegrityError):
            continue
        except Exception as exc:
            try:
                StockEvaluation.objects.filter(pk=state_id, news_status="running").update(
                    news_status="failed", news_error_code=type(exc).__name__[:64], news_lease_until=None
                )
            except Exception:
                pass
    return completed


def _evaluation_meta(state):
    entry_result = dict(state.entry_result or {})
    entry_result.setdefault("confidence", "待驗證")
    entry_result.setdefault(
        "confidence_reason",
        "沒有經驗證的盤中樣本外回測與機率校準資料；目前不提供進場信心或上漲機率。",
    )
    return {
        "news": {
            "status": state.news_status,
            "version": state.news_version,
            "calculation_count": state.news_calculation_count,
            "data_as_of": state.news_data_as_of.isoformat() if state.news_data_as_of else None,
            "expires_at": state.news_expires_at.isoformat() if state.news_expires_at else None,
            "evaluated_at": state.news_evaluated_at.isoformat() if state.news_evaluated_at else None,
            "change_reason": state.news_change_reason,
            "error_code": state.news_error_code,
        },
        "entry": {
            "status": state.entry_status,
            "version": state.entry_version,
            "calculation_count": state.entry_calculation_count,
            "data_as_of": state.entry_data_as_of.isoformat() if state.entry_data_as_of else None,
            "evaluated_at": state.entry_evaluated_at.isoformat() if state.entry_evaluated_at else None,
            "change_reason": state.entry_change_reason,
            "result": entry_result,
        },
    }


def _pending_payload(instrument):
    profile = CompanyProfile.objects.filter(exchange=instrument.exchange, symbol=instrument.symbol).first()
    return {
        "symbol": instrument.symbol,
        "market": instrument.exchange,
        "industry_code": profile.industry_code if profile else None,
        "industry": "評估建立中" if profile else "產業資料不足",
        "company_data_date": profile.data_date.isoformat() if profile and profile.data_date else None,
        "overall_sentiment": "待評估",
        "overall_explanation": "首次評估已排入共用背景工作；完成前不以即時計算或示範內容代替。",
        "news_evidence": {
            "level": "不足",
            "reason": "首次評估尚未完成；完成前不推定新聞中性或證據強弱。",
            "period_days": NEWS_PERIOD_DAYS,
            "direct_events": 0,
            "industry_events": 0,
            "global_background_events": 0,
            "related_evidence_events": 0,
        },
        "relevant_count": 0,
        "period_days": NEWS_PERIOD_DAYS,
        "unique_event_count": 0,
        "direct_count": 0,
        "industry_count": 0,
        "global_count": 0,
        "evidence_strength": "不足",
        "latest_successful_sync_at": None,
        "sources": [],
        "sync_runs": [],
        "count": 0,
        "results": [],
    }


def cached_evaluation_payload(instrument, limit=NEWS_RESULT_LIMIT):
    """Read saved result, compare source fingerprints, then enqueue at most one new run."""
    # Querying the selected stock may queue its Yahoo refresh, but never waits on Yahoo.
    readonly=getattr(settings,'INTRADAY_READ_ONLY_CACHE',False)
    if readonly:
        state=StockEvaluation.objects.filter(instrument=instrument).first() or StockEvaluation(instrument=instrument)
    else:
        yahoo_articles_for(instrument, MAX_ARTICLES_PER_INSTRUMENT)
        state = _queue_state(instrument)
        state.refresh_from_db()
    # Do not retag another issuer's cached payload. Older rows without either
    # field still have the instrument foreign key and remain read-only history.
    if state.news_result and (
        not isinstance(state.news_result, dict)
        or state.news_result.get("symbol", instrument.symbol) != instrument.symbol
        or state.news_result.get("market", instrument.exchange) != instrument.exchange
    ):
        result = _pending_payload(instrument)
        result["instrument_name"] = instrument.name
        result["overall_explanation"] = "新聞快取標的不符，暫不提供評估。"
        result["evaluation"] = {"news": {"status": "unavailable", "stale": True}}
        return result
    result = deepcopy(state.news_result) if state.news_result else _pending_payload(instrument)
    if state.news_result and limit < len(result.get("results", [])):
        result["results"] = result["results"][:limit]
        result["count"] = len(result["results"])
    result["symbol"] = instrument.symbol
    result["market"] = instrument.exchange
    result["instrument_name"] = instrument.name
    result["evaluation"] = _evaluation_meta(state)
    if state.news_status in {"queued", "running"} and state.news_result:
        result["evaluation"]["news"]["stale"] = True
    else:
        result["evaluation"]["news"]["stale"] = False
    if state.news_status in {"queued", "running"} and not state.news_result:
        result["overall_sentiment"] = "待評估"
        result["overall_explanation"] = "首次新聞評估已排入背景工作。"
    if readonly:
        result['readonly_acceptance']=True
        result['evaluation']['news']['stale']=True
        result['overall_explanation']='唯讀驗收：顯示已保存新聞與原評估時間，未抓取或重新評估。'
        if not state.news_result:
            result['overall_sentiment']='待評估'
            result['overall_explanation']='唯讀驗收：尚無已保存新聞評估，沒有排入背景工作。'
    return result


def cached_entry_payload(instrument):
    """Serve the saved entry result first and extend the background candle subscription."""
    from market.services.minute_candles import request_minute_refresh

    if getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
        saved=StockEvaluation.objects.filter(instrument=instrument).first() or StockEvaluation(instrument=instrument)
        metadata=_evaluation_meta(saved)['entry']
        metadata.update(status='stale',readonly_acceptance=True)
        metadata['result']={'status':'暫不評級','rating':None,'level':None,'confidence':'待驗證',
                            'reasons':['唯讀驗收未更新盤中資料；不以舊訊號評估現在進場。'],
                            'confidence_reason':'唯讀驗收未更新盤中資料，不使用舊評估作現在的進場建議。'}
        return {'symbol':instrument.symbol,'market':instrument.exchange,'instrument_name':instrument.name,
                'evaluation':metadata,'sync':{},'poll_after_seconds':60}

    request_minute_refresh(instrument)
    with transaction.atomic():
        state = _state(instrument)
        state = StockEvaluation.objects.select_for_update().get(pk=state.pk)
        if state.entry_version == 0 and state.entry_status in {"idle", "failed"}:
            state.entry_status = "queued"
            state.entry_change_reason = "first_evaluation"
            state.save(update_fields=["entry_status", "entry_change_reason", "updated_at"])
        elif state.entry_version and state.entry_status not in {"queued", "running"}:
            from market.services.minute_candles import build_entry_evaluation
            prepared = build_entry_evaluation(instrument)
            if prepared[2] != state.entry_input_hash:
                state.entry_status = "queued"
                state.entry_change_reason = "entry_inputs_changed"
                state.save(update_fields=["entry_status", "entry_change_reason", "updated_at"])
    state.refresh_from_db()
    try:
        from market.models import (
            InstitutionalFlowSyncState, MarketIndexMinuteSyncState, MinuteCandleSyncState,
        )
        sync = MinuteCandleSyncState.objects.filter(instrument=instrument).first()
        index_code = "IX0001" if instrument.exchange == Instrument.Exchange.TWSE else "IX0043"
        index_sync = MarketIndexMinuteSyncState.objects.filter(index_code=index_code).first()
        flow_sync = InstitutionalFlowSyncState.objects.filter(exchange=instrument.exchange).first()
    except Exception:
        sync = index_sync = flow_sync = None
    return {
        "symbol": instrument.symbol,
        "market": instrument.exchange,
        "instrument_name": instrument.name,
        "evaluation": _evaluation_meta(state)["entry"],
        "sync": {
            "status": sync.status if sync else "waiting",
            "latest_completed_at": sync.latest_completed_at.isoformat() if sync and sync.latest_completed_at else None,
            "intraday_fetched_at": sync.intraday_fetched_at.isoformat() if sync and sync.intraday_fetched_at else None,
            "historical_fetched_at": sync.historical_fetched_at.isoformat() if sync and sync.historical_fetched_at else None,
            "history_data_start": sync.history_data_start.isoformat() if sync and sync.history_data_start else None,
            "history_data_end": sync.history_data_end.isoformat() if sync and sync.history_data_end else None,
            "row_count": sync.row_count if sync else 0,
            "error_code": sync.last_error_code if sync else None,
            "volume_unit": "張（整股分鐘K）",
            "market_index": {
                "code": index_code if "index_code" in locals() else None,
                "status": index_sync.status if index_sync else "waiting",
                "latest_completed_at": index_sync.latest_completed_at.isoformat() if index_sync and index_sync.latest_completed_at else None,
                "row_count": index_sync.row_count if index_sync else 0,
                "turnover_unit": "新台幣元／分鐘；指數 volume 是成交金額，不是股數",
                "error_code": index_sync.last_error_code if index_sync else None,
            },
            "institutional_flow": {
                "status": flow_sync.status if flow_sync else "waiting",
                "latest_trade_date": flow_sync.latest_trade_date.isoformat() if flow_sync and flow_sync.latest_trade_date else None,
                "last_success_at": flow_sync.last_success_at.isoformat() if flow_sync and flow_sync.last_success_at else None,
                "http_status": flow_sync.last_http_status if flow_sync else None,
                "error_code": flow_sync.last_error_code if flow_sync else None,
                "note": "盤中只顯示最近已公布交易日；當日數據須待盤後官方發布。",
            },
        },
        "poll_after_seconds": 20,
    }

