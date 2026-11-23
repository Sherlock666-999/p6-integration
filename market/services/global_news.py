"""MySQL-backed news synchronization, event de-duplication and read-only API payloads."""

from __future__ import annotations

from datetime import timedelta
import hashlib

from django.db import IntegrityError, transaction
from django.utils import timezone
from zoneinfo import ZoneInfo

from market.models import (
    CompanyAnnouncement,
    CompanyProfile,
    GlobalNewsArticle,
    GlobalNewsEvent,
    GlobalNewsSyncLog,
    GlobalNewsSyncState,
    Instrument,
)
from market.services.company_announcements import SOURCES as ANNOUNCEMENT_SOURCES
from market.providers.global_news import FEEDS, FEED_BY_KEY, FeedError, FeedSpec, fetch_article_summary, fetch_feed
from market.services.news_analysis import (
    NewsImpact,
    aggregate_impacts,
    assess_news,
    detect_facts,
    event_key,
    summarize_zh,
)
from market.services.news_evidence import (
    claim_status_label,
    classify_claim,
    capacity_project_details,
    capacity_project_signature,
    event_date_hint,
    event_signature,
    evidence_assessment,
    evidence_topics,
    group_story_copies,
    normalized_text,
    outlook_period,
)
from market.services.yahoo_stock_news import (
    MAX_ARTICLES_PER_INSTRUMENT,
    yahoo_articles_for,
    source_urls as yahoo_source_urls,
)
from market.providers.yahoo_stock_news import FEED_URL as YAHOO_FEED_URL
from market.services.stock_industries import industry_for_code


DEFAULT_INTERVAL_SECONDS = 900
MIN_RETRY_SECONDS = 60
MAX_RETRY_SECONDS = 900
MAX_ARTICLES_PER_SOURCE = 60
TAIPEI = ZoneInfo("Asia/Taipei")
EVIDENCE_RANK = {"不足": 0, "弱": 1, "中": 2, "強": 3}
OFFICIAL_SOURCE_KEYS = set(FEED_BY_KEY) | {value[0] for value in ANNOUNCEMENT_SOURCES.values()}


def taipei_iso(value):
    return value.astimezone(TAIPEI).isoformat(timespec="seconds") if value else None


def _source_role(source_key: str, publisher: str = "") -> str:
    if source_key in OFFICIAL_SOURCE_KEYS:
        return "official"
    if publisher and publisher != "未標示":
        return "named_media"
    return "rss_summary"


def _source_role_label(role: str) -> str:
    return {
        "official": "原始發布者／官方公告",
        "named_media": "具名供稿媒體",
        "rss_summary": "來源平台摘要",
    }.get(role, "來源未確認")


def _display_sentiment(value: str) -> str:
    return {
        "強烈偏多": "偏多",
        "強烈偏空": "偏空",
        "資料不足": "待確認",
        "無足夠資料": "待確認",
        "與本股關聯不足": "待確認",
    }.get(value, value or "待確認")


def _impact_period(claim_status: str, body: str) -> str:
    period = outlook_period(body)
    if claim_status in {"outlook", "negotiating"}:
        return period or "前瞻期間未明確載明"
    return "原文未載明；追蹤下一次營收／財報或事件進度"


def _event_evidence(*, title, body, source_key, source_name, publisher="", url="",
                    published_at=None, first_seen_at=None, company="", impact=None,
                    claim_status=None):
    claim_status = claim_status or classify_claim(body)
    role = _source_role(source_key, publisher)
    relation = impact.relation_status if impact else "relevant"
    grade = evidence_assessment(
        title=title,
        body=body,
        source_role=role,
        claim_status=claim_status,
        relation_status=relation,
    )
    excerpt = grade["supporting_sentence"]
    topic_list = evidence_topics(title, body)
    event_date = event_date_hint(body)
    if not event_date:
        event_date = "事件日期未載明"
    sentiment = _display_sentiment(impact.sentiment if impact else "待確認")
    if relation == "relevant":
        company_label = "全球市場背景"
    else:
        company_label = company or "公司關聯待確認"
    return {
        "level": grade["level"],
        "level_reason": grade["reason"],
        "company": company_label,
        "event": title,
        "claim_status": claim_status,
        "claim_label": claim_status_label(claim_status),
        "event_time": event_date,
        "source_role": _source_role_label(role),
        "source_name": source_name,
        "published_at": taipei_iso(published_at),
        "first_seen_at": taipei_iso(first_seen_at),
        "supporting_sentence": excerpt,
        "topics": topic_list,
        "original_url": url,
        "impact": sentiment,
        "impact_period": _impact_period(claim_status, body),
        "impact_reason": impact.reason if impact else "尚未建立可追溯的個股傳導理由。",
    }


def _all_profile_aliases():
    values = []
    for short_name, full_name, english_alias in CompanyProfile.objects.values_list(
        "short_name", "full_name", "english_alias"
    ):
        values.extend((short_name, full_name, english_alias))
    return tuple(dict.fromkeys(value.strip() for value in values if value and value.strip()))


def _retry_delay(failures: int) -> int:
    return min(MAX_RETRY_SECONDS, MIN_RETRY_SECONDS * (2 ** min(max(failures - 1, 0), 4)))


def _state_for(spec: FeedSpec) -> GlobalNewsSyncState:
    state, _ = GlobalNewsSyncState.objects.get_or_create(
        source_key=spec.key,
        defaults={"source_name": spec.name, "feed_url": spec.feed_url},
    )
    changed = []
    if state.source_name != spec.name:
        state.source_name = spec.name
        changed.append("source_name")
    if state.feed_url != spec.feed_url:
        state.feed_url = spec.feed_url
        changed.append("feed_url")
    if changed:
        state.save(update_fields=[*changed, "updated_at"])
    return state


def _create_or_get_event(key: str, title: str, category: str, summary: str, facts: tuple[str, ...], published_at):
    try:
        event, created = GlobalNewsEvent.objects.get_or_create(
            event_key=key,
            defaults={
                "title": title,
                "category": category,
                "summary_zh": summary,
                "fact_codes": list(facts),
                "published_at": published_at,
            },
        )
    except IntegrityError:
        event = GlobalNewsEvent.objects.get(event_key=key)
        created = False
    if not created:
        merged_facts = sorted(set(event.fact_codes or ()) | set(facts))
        updates = []
        if merged_facts != event.fact_codes:
            event.fact_codes = merged_facts
            updates.append("fact_codes")
        if len(summary) > len(event.summary_zh):
            event.summary_zh = summary
            event.category = category
            updates.extend(["summary_zh", "category"])
        if published_at and (event.published_at is None or published_at > event.published_at):
            event.published_at = published_at
            updates.append("published_at")
        if updates:
            event.save(update_fields=[*set(updates), "updated_at"])
    return event


def _source_event_key(title: str, evidence: str) -> str:
    """Use substantive identical article text to group headline variants/reprints."""
    body = normalized_text(evidence)
    if len(body) >= 120:
        return hashlib.sha256(("article-body:" + body).encode("utf-8")).hexdigest()
    return event_key(title)


def sync_source(spec: FeedSpec, *, now=None) -> GlobalNewsSyncLog:
    started_at = now or timezone.now()
    state = _state_for(spec)
    state.last_attempt_at = started_at
    state.save(update_fields=["last_attempt_at", "updated_at"])
    log = GlobalNewsSyncLog.objects.create(
        source_key=spec.key,
        source_name=spec.name,
        started_at=started_at,
        status="running",
    )
    try:
        items, http_status, etag, last_modified = fetch_feed(
            spec, etag=state.etag, last_modified=state.last_modified
        )
    except FeedError as exc:
        finished_at = timezone.now()
        state.failure_count += 1
        state.last_http_status = exc.http_status
        state.last_error_code = exc.code
        state.next_attempt_at = finished_at + timedelta(seconds=_retry_delay(state.failure_count))
        state.save(update_fields=[
            "failure_count", "last_http_status", "last_error_code", "next_attempt_at", "updated_at",
        ])
        log.status = "failed"
        log.http_status = exc.http_status
        log.error_code = exc.code
        log.finished_at = finished_at
        log.save(update_fields=["status", "http_status", "error_code", "finished_at"])
        return log

    fetched = 0
    inserted = 0
    duplicates = 0
    changed_event_ids = set()
    if http_status != 304:
        items = items[:MAX_ARTICLES_PER_SOURCE]
        fetched = len(items)
        existing_articles = {
            article.url_sha256: article
            for article in GlobalNewsArticle.objects.filter(source_key=spec.key).select_related("event")
        }
        detail_fetches = 0
        for item in items:
            url_hash = hashlib.sha256(item.original_url.encode("utf-8")).hexdigest()
            existing = existing_articles.get(url_hash)
            unchanged_body = bool(existing and (
                existing.source_text == item.source_text
                or (item.source_text and existing.source_text.startswith(item.source_text))
            ))
            if existing and existing.title == item.title and unchanged_body:
                duplicates += 1
                continue
            evidence = item.source_text
            if len(evidence) < 400 and detail_fetches < 3:
                evidence = fetch_article_summary(item, spec) or evidence
                detail_fetches += 1
            if existing and existing.title == item.title and existing.source_text == evidence:
                duplicates += 1
                continue
            facts = detect_facts(spec.key, item.title, evidence)
            category, summary = summarize_zh(spec.key, item.title, facts)
            key = _source_event_key(item.title, evidence)
            try:
                with transaction.atomic():
                    if existing:
                        event = GlobalNewsEvent.objects.select_for_update().get(pk=existing.event_id)
                        event.title = item.title
                        event.category = category
                        event.summary_zh = summary
                        # A correction replaces the old evidence instead of unioning facts.
                        event.fact_codes = list(facts)
                        event.published_at = item.published_at
                        event.save(update_fields=[
                            "title", "category", "summary_zh", "fact_codes", "published_at", "updated_at",
                        ])
                        existing.title = item.title
                        existing.source_text = evidence
                        existing.published_at = item.published_at
                        existing.fetched_at = timezone.now()
                        existing.save(update_fields=["title", "source_text", "published_at", "fetched_at"])
                        changed_event_ids.add(event.pk)
                        created = False
                    else:
                        event = _create_or_get_event(key, item.title, category, summary, facts, item.published_at)
                        _article, created = GlobalNewsArticle.objects.get_or_create(
                            source_key=spec.key,
                            url_sha256=url_hash,
                            defaults={
                                "event": event,
                                "source_name": spec.name,
                                "title": item.title,
                                "source_text": evidence,
                                "original_url": item.original_url,
                                "published_at": item.published_at,
                            },
                        )
                        if created:
                            changed_event_ids.add(event.pk)
                if created:
                    inserted += 1
                else:
                    duplicates += 1
            except IntegrityError:
                duplicates += 1

    finished_at = timezone.now()
    state.last_success_at = finished_at
    state.next_attempt_at = finished_at + timedelta(seconds=spec.interval_seconds or DEFAULT_INTERVAL_SECONDS)
    state.etag = etag
    state.last_modified = last_modified
    state.last_http_status = http_status
    state.last_error_code = ""
    state.failure_count = 0
    state.last_fetched_count = fetched
    state.last_inserted_count = inserted
    state.save(update_fields=[
        "last_success_at", "next_attempt_at", "etag", "last_modified", "last_http_status",
        "last_error_code", "failure_count", "last_fetched_count", "last_inserted_count", "updated_at",
    ])
    log.status = "not_modified" if http_status == 304 else "success"
    log.http_status = http_status
    log.fetched_count = fetched
    log.inserted_count = inserted
    log.duplicate_count = duplicates
    log.finished_at = finished_at
    log.save(update_fields=[
        "status", "http_status", "fetched_count", "inserted_count", "duplicate_count", "finished_at",
    ])
    log.changed_event_ids = sorted(changed_event_ids)
    return log


def sync_due_sources(*, force=False, now=None) -> list[GlobalNewsSyncLog]:
    current = now or timezone.now()
    results = []
    for spec in FEEDS:
        state = GlobalNewsSyncState.objects.filter(source_key=spec.key).first()
        if not force and state and state.next_attempt_at and state.next_attempt_at > current:
            continue
        results.append(sync_source(spec, now=current))
    return results


def seconds_until_next_sync(now=None) -> int:
    current = now or timezone.now()
    due_times = list(
        GlobalNewsSyncState.objects.filter(source_key__in=[feed.key for feed in FEEDS])
        .exclude(next_attempt_at__isnull=True)
        .values_list("next_attempt_at", flat=True)
    )
    if len(due_times) < len(FEEDS):
        return 0
    return max(0, int((min(due_times) - current).total_seconds()))


def build_news_payload(symbol: str, limit: int = 30, *, exchange: str | None = None) -> dict:
    limit = max(1, min(limit, 60))
    instrument_query = Instrument.objects.filter(
        symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK
    )
    if exchange:
        instrument_query = instrument_query.filter(exchange=exchange)
    instrument = instrument_query.order_by("exchange").first()
    company_profile = None
    company_aliases = ()
    all_company_aliases = _all_profile_aliases()
    if instrument:
        company_profile = CompanyProfile.objects.filter(exchange=instrument.exchange, symbol=symbol).first()
        from market.services.stock_evaluations import _aliases
        company_aliases = tuple(_aliases(instrument, company_profile))
        all_company_aliases = tuple(dict.fromkeys((*all_company_aliases, *company_aliases)))

    cutoff = timezone.now() - timedelta(days=7)
    events = list(
        GlobalNewsEvent.objects.prefetch_related("articles")
        .filter(published_at__gte=cutoff)
        .order_by("-published_at", "-id")[:MAX_ARTICLES_PER_SOURCE]
    )
    impacts = []
    results = []
    seen_event_keys = set()
    seen_story_signatures = set()
    for event in events:
        articles = sorted(
            event.articles.all(),
            key=lambda article: (article.published_at or event.published_at, article.source_key),
            reverse=True,
        )
        if not articles:
            continue
        title_key = event_key(event.title)
        event_identity = event.event_key or title_key
        primary = articles[0]
        signature = capacity_project_signature(symbol, event.title, primary.source_text) or event_signature(event.title, primary.source_text)
        if event_identity in seen_event_keys or title_key in seen_event_keys or signature in seen_story_signatures:
            continue
        seen_event_keys.update((event_identity, title_key))
        seen_story_signatures.add(signature)
        body = primary.source_text or ""
        impact = assess_news(
            symbol,
            event.title,
            body,
            tuple(event.fact_codes or ()),
            company_aliases=company_aliases,
            all_company_aliases=all_company_aliases,
            company_name=instrument.name if instrument else "",
            industry_code=company_profile.industry_code if company_profile else "",
            global_background=True,
        )
        impacts.append(impact)
        primary_source_key = primary.source_key
        evidence = _event_evidence(
            title=event.title,
            body=body,
            source_key=primary_source_key,
            source_name=primary.source_name,
            url=primary.original_url,
            published_at=primary.published_at or event.published_at,
            first_seen_at=primary.fetched_at,
            company=instrument.name if instrument else "",
            impact=impact,
        )
        results.append({
            "title": event.title,
            "category": event.category,
            "summary_zh": event.summary_zh,
            "published_at": taipei_iso(event.published_at),
            "first_seen_at": taipei_iso(primary.fetched_at),
            "relation_status": impact.relation_status,
            "sentiment": _display_sentiment(impact.sentiment),
            "confidence": impact.confidence,
            "reason": impact.reason,
            "claim_status": evidence["claim_status"],
            "evidence": evidence,
            "impact_scope": ", ".join(evidence["topics"]) or "原文尚未指出具體營運項目",
            "impact_period": evidence["impact_period"],
            "include_in_overall": impact.include_in_overall,
            "sources": [
                {
                    "key": article.source_key,
                    "name": article.source_name,
                    "title": article.title,
                    "url": article.original_url,
                    "published_at": taipei_iso(article.published_at),
                    "landing_url": FEED_BY_KEY[article.source_key].landing_url if article.source_key in FEED_BY_KEY else "",
                    "terms_url": FEED_BY_KEY[article.source_key].terms_url if article.source_key in FEED_BY_KEY else "",
                }
                for article in articles
            ],
        })
    yahoo_state = None
    if instrument:
        yahoo_rows, yahoo_state = yahoo_articles_for(instrument, MAX_ARTICLES_PER_INSTRUMENT)
        yahoo_groups = group_story_copies(yahoo_rows, company_key=symbol)
        for signature, copies in yahoo_groups.items():
            # Prefer a bylined report and the fullest retained summary for one
            # source card; every copy URL remains visible beneath that card.
            article = max(copies, key=lambda item: (
                item.publisher != "未標示", len(item.summary or ""), item.published_at, -item.id
            ))
            title_key = event_key(article.title)
            if title_key in seen_event_keys or signature in seen_story_signatures:
                continue
            seen_event_keys.add(title_key)
            seen_story_signatures.add(signature)
            project_details = capacity_project_details(article.title, article.summary)
            if project_details:
                impact = NewsImpact(
                    relation_status="direct",
                    sentiment="待確認",
                    confidence="低",
                    reason=(
                        f"{project_details['decision_status']}{project_details['production_status']}"
                        "建廠規劃只能說明潛在中長期供給能力，未核實成為南亞的新增訂單、當期營收或獲利；"
                        "不以產能規劃直接計入方向分數。"
                    ),
                    score=None,
                    include_in_overall=False,
                )
            else:
                impact = NewsImpact(
                    relation_status=article.relation_status,
                    sentiment=_display_sentiment(article.sentiment),
                    confidence=article.confidence,
                    reason=article.reason,
                    score=article.score,
                    include_in_overall=article.include_in_overall,
                )
            impacts.append(impact)
            urls = yahoo_source_urls()
            primary_source = article.publisher if article.publisher != "未標示" else "Yahoo股市 RSS"
            evidence = _event_evidence(
                title=article.title,
                body=article.summary,
                source_key="yahoo-stock-rss",
                source_name=primary_source,
                publisher=article.publisher,
                url=article.original_url,
                published_at=article.published_at,
                first_seen_at=min((copy.first_seen_at for copy in copies), default=article.first_seen_at),
                company=instrument.name,
                impact=impact,
                claim_status=article.claim_status,
            )
            evidence.update(project_details)
            results.append({
                "title": article.title,
                "category": article.category,
                "claim_status": article.claim_status,
                # Yahoo RSS summaries are displayed as supplied, without rewriting.
                "summary_zh": article.summary,
                "published_at": taipei_iso(article.published_at),
                "first_seen_at": taipei_iso(min((copy.first_seen_at for copy in copies), default=article.first_seen_at)),
                "relation_status": impact.relation_status,
                "sentiment": _display_sentiment(impact.sentiment),
                "confidence": impact.confidence,
                "reason": impact.reason,
                "score": article.score,
                "evidence_terms": article.evidence_terms,
                "evidence": evidence,
                "impact_scope": ", ".join(evidence["topics"]) or "原文尚未指出具體營運項目",
                "impact_period": evidence["impact_period"],
                "event_stage": project_details,
                "long_term_impact": project_details.get("long_term_impact", ""),
                "include_in_overall": impact.include_in_overall,
                "sources": [
                    {
                        "key": "yahoo-stock-rss",
                        "name": "Yahoo股市",
                        "publisher": copy.publisher,
                        "title": copy.title,
                        "url": copy.original_url,
                        "published_at": taipei_iso(copy.published_at),
                        "landing_url": urls["feed_help_url"],
                        "terms_url": urls["terms_url"],
                    }
                    for copy in copies
                ],
            })
        announcements = CompanyAnnouncement.objects.filter(
            exchange=instrument.exchange, symbol=symbol,
            published_at__gte=cutoff,
        ).order_by("-published_at")[:limit]
        for announcement in announcements:
            title_key = event_key(announcement.title)
            signature = event_signature(announcement.title, announcement.description)
            if title_key in seen_event_keys or signature in seen_story_signatures:
                continue
            seen_event_keys.add(title_key)
            seen_story_signatures.add(signature)
            key, name, url = ANNOUNCEMENT_SOURCES[announcement.exchange]
            from market.services.news_evidence import (
                claim_label, classify_claim, directional_signals, has_substantive_body,
            )
            body = announcement.description or ""
            claim_status = classify_claim(body)
            positive, negative = directional_signals(announcement.title, announcement.description)
            substantive = has_substantive_body(announcement.title, announcement.description)
            score = None
            sentiment = "待確認"
            confidence = "低"
            include_in_overall = False
            if claim_status == "denied":
                reason = "公司透過官方代號配對的公告否認／澄清相關說法；已撤回該傳聞的方向分數，不推論公司營運轉差。"
            elif claim_status == "rumour":
                reason = "公告描述的是尚未證實的市場傳聞；不納入方向分數，等待正式事實。"
            elif claim_status == "negotiating":
                reason = "官方內容僅支持洽談／協商中；尚未確認簽約或訂單，不納入已實現營運方向分數。"
            elif positive and negative:
                reason = "官方公告內文同時包含正負營運訊號；方向相抵，待逐項核實。"
            elif not substantive:
                reason = "官方公告已依市場與公司代號核實，但說明欄僅重述主旨或缺乏可量化營運事實；保留原始主旨，不計方向分數。"
            elif positive or negative:
                selected = positive or negative
                sentiment, score, _rule, phrase = max(selected, key=lambda row: abs(row[1]))
                sentiment = _display_sentiment(sentiment)
                confidence = "低" if claim_status in {"outlook", "negotiating"} else "中"
                include_in_overall = True
                reason = (
                    f"{announcement.company_name}於官方重大訊息（{taipei_iso(announcement.published_at)}）說明「{phrase}」；"
                    f"聲明狀態：{claim_label(claim_status)}"
                    f"{f'，期間：{outlook_period(body)}' if claim_status == 'outlook' and outlook_period(body) else ''}。僅依公告內文判讀，不延伸推估未揭露金額。"
                )
            else:
                reason = "官方公告依代號直接關聯；內文沒有可追溯的需求、成本、訂單或風險方向證據，待確認。"
            evidence = _event_evidence(
                title=announcement.title,
                body=body,
                source_key=key,
                source_name=name,
                url=announcement.source_url,
                published_at=announcement.published_at,
                first_seen_at=announcement.first_seen_at,
                company=announcement.company_name,
                impact=NewsImpact(
                    relation_status="direct", sentiment=sentiment, confidence=confidence,
                    reason=reason, score=score, include_in_overall=include_in_overall,
                ),
                claim_status=claim_status,
            )
            impacts.append(NewsImpact(
                relation_status="direct",
                sentiment=sentiment,
                confidence=confidence,
                reason=reason,
                score=score,
                include_in_overall=include_in_overall,
            ))
            results.append({
                "title": announcement.title, "category": "company_announcement",
                "summary_zh": announcement.description or "官方每日重大訊息依公司代號配對；原始每日彙總檔會更新，請至公開資訊觀測站依公司與時間查詢歷史原文。",
                "published_at": taipei_iso(announcement.published_at),
                "first_seen_at": taipei_iso(announcement.first_seen_at),
                "claim_status": claim_status,
                "evidence": evidence,
                "relation_status": "direct", "sentiment": sentiment, "confidence": confidence,
                "score": score, "reason": reason,
                "impact_scope": ", ".join(evidence["topics"]) or "原文尚未指出具體營運項目",
                "impact_period": evidence["impact_period"],
                "include_in_overall": include_in_overall,
                "sources": [{"key": key, "name": name, "title": announcement.title,
                             "url": announcement.source_url or url, "published_at": taipei_iso(announcement.published_at),
                             "landing_url": "https://data.gov.tw/dataset/18415" if instrument.exchange == "TWSE" else "https://data.gov.tw/dataset/18418",
                             "terms_url": "https://data.gov.tw/license"}],
            })
    results.sort(key=lambda row: row["published_at"] or "", reverse=True)
    unique_event_count = len(results)
    direct_count = sum(row["relation_status"] == "direct" for row in results)
    industry_count = sum(row["relation_status"] == "industry" for row in results)
    global_count = sum(row["relation_status"] == "relevant" for row in results)
    results = results[:limit]
    label, _aggregate_explanation, relevant_count = aggregate_impacts(impacts)
    eligible = [impact for impact in impacts if impact.include_in_overall and impact.score is not None]
    if not eligible:
        label = "待確認"
        explanation = "近七日無可判讀事件；" if unique_event_count == 0 else "近七日沒有足以判斷個股方向的事件；"
        explanation += (
            f"目前收錄 {unique_event_count} 件獨立事件（直接 {direct_count}、間接 {industry_count}、全球背景 {global_count}），"
            "資料不足不代表中性。"
        )
    else:
        explanation = (
            f"近 7 日 {unique_event_count} 件獨立事件：直接 {direct_count}、間接 {industry_count}、全球背景 {global_count}；"
            f"{relevant_count} 件有可追溯方向證據；不代表股價上漲機率。"
        )

    related_results = [
        row for row in results
        if row.get("relation_status") in {"direct", "industry"}
    ]
    best_evidence = max(
        (row.get("evidence", {}).get("level", "不足") for row in related_results),
        key=lambda level: EVIDENCE_RANK.get(level, 0),
        default="不足",
    )
    evidence_strength = best_evidence
    if best_evidence == "不足":
        evidence_reason = "近七日沒有與本股有明確直接或產業關聯、且含原文支持句的事件；資料不足不代表中性。"
    else:
        strongest = next(
            (row for row in related_results if row.get("evidence", {}).get("level") == best_evidence),
            None,
        )
        evidence_reason = (
            f"以逐件原文支持評級，最強為{best_evidence}；"
            f"直接事件 {direct_count} 件、產業間接事件 {industry_count} 件。"
            f"代表事件：{strongest.get('title', '未提供標題')}。"
            "事件數或證據強弱不是股價上漲機率。"
            if strongest else "近七日沒有可分級的個股新聞證據。"
        )
    news_evidence = {
        "level": evidence_strength,
        "reason": evidence_reason,
        "period_days": 7,
        "direct_events": direct_count,
        "industry_events": industry_count,
        "global_background_events": global_count,
        "related_evidence_events": sum(
            row.get("evidence", {}).get("level") != "不足" for row in related_results
        ),
    }
    if label == "待確認":
        explanation += f"新聞證據：{evidence_strength}；{evidence_reason}"

    states = {row.source_key: row for row in GlobalNewsSyncState.objects.filter(source_key__in=FEED_BY_KEY)}
    sources = []
    for spec in FEEDS:
        state = states.get(spec.key)
        sources.append({
            "key": spec.key,
            "name": spec.name,
            "landing_url": spec.landing_url,
            "terms_url": spec.terms_url,
            "interval_seconds": spec.interval_seconds,
            "last_attempt_at": taipei_iso(state.last_attempt_at) if state else None,
            "last_success_at": taipei_iso(state.last_success_at) if state else None,
            "last_http_status": state.last_http_status if state else None,
            "last_error_code": state.last_error_code if state else "",
            "last_fetched_count": state.last_fetched_count if state else 0,
            "last_inserted_count": state.last_inserted_count if state else 0,
            "next_attempt_at": taipei_iso(state.next_attempt_at) if state else None,
        })
    for exchange, (key, name, url) in ANNOUNCEMENT_SOURCES.items():
        state = GlobalNewsSyncState.objects.filter(source_key=key).first()
        sources.append({"key": key, "name": name + "（每日更新）", "landing_url": "https://data.gov.tw/dataset/18415" if exchange == "TWSE" else "https://data.gov.tw/dataset/18418", "terms_url": "https://data.gov.tw/license", "interval_seconds": 86400,
                        "last_attempt_at": taipei_iso(state.last_attempt_at) if state else None,
                        "last_success_at": taipei_iso(state.last_success_at) if state else None,
                        "last_http_status": state.last_http_status if state else None,
                        "last_error_code": state.last_error_code if state else "",
                        "last_fetched_count": state.last_fetched_count if state else 0,
                        "last_inserted_count": state.last_inserted_count if state else 0,
                        "next_attempt_at": taipei_iso(state.next_attempt_at) if state else None})
    yahoo_urls = yahoo_source_urls()
    company_master_state = GlobalNewsSyncState.objects.filter(source_key="company-profiles").first()
    sources.append({
        "key": "company-profiles",
        "name": "證交所／櫃買公司主檔（每日）",
        "landing_url": "https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv",
        "terms_url": "https://data.gov.tw/license",
        "interval_seconds": 86400,
        "last_attempt_at": taipei_iso(company_master_state.last_attempt_at) if company_master_state else None,
        "last_success_at": taipei_iso(company_master_state.last_success_at) if company_master_state else None,
        "last_http_status": company_master_state.last_http_status if company_master_state else None,
        "last_error_code": company_master_state.last_error_code if company_master_state else "",
        "last_fetched_count": company_master_state.last_fetched_count if company_master_state else 0,
        "last_inserted_count": company_master_state.last_inserted_count if company_master_state else 0,
        "next_attempt_at": taipei_iso(company_master_state.next_attempt_at) if company_master_state else None,
    })
    sources.append({
        "key": "yahoo-stock-rss",
        "name": "Yahoo股市個股 RSS（選股後更新）",
        "landing_url": yahoo_urls["feed_help_url"],
        "terms_url": yahoo_urls["terms_url"],
        "feed_url": YAHOO_FEED_URL.format(symbol=symbol),
        "interval_seconds": 900,
        "status": yahoo_state.status if yahoo_state else "idle",
        "last_attempt_at": taipei_iso(yahoo_state.last_attempt_at) if yahoo_state else None,
        "last_success_at": taipei_iso(yahoo_state.last_success_at) if yahoo_state else None,
        "last_http_status": yahoo_state.last_http_status if yahoo_state else None,
        "last_error_code": yahoo_state.last_error_code if yahoo_state else "",
        "last_fetched_count": yahoo_state.last_fetched_count if yahoo_state else 0,
        "last_inserted_count": yahoo_state.last_inserted_count if yahoo_state else 0,
        "next_attempt_at": taipei_iso(yahoo_state.next_attempt_at) if yahoo_state else None,
    })
    runs = GlobalNewsSyncLog.objects.order_by("-started_at", "-id")[:16]
    sync_runs = [
        {
            "source_key": run.source_key,
            "source_name": run.source_name,
            "started_at": taipei_iso(run.started_at),
            "finished_at": taipei_iso(run.finished_at),
            "status": run.status,
            "http_status": run.http_status,
            "fetched_count": run.fetched_count,
            "inserted_count": run.inserted_count,
            "duplicate_count": run.duplicate_count,
            "error_code": run.error_code,
        }
        for run in runs
    ]
    successful = [state.last_success_at for state in states.values() if state.last_success_at]
    successful.extend(state.last_success_at for state in GlobalNewsSyncState.objects.filter(
        source_key__in=[value[0] for value in ANNOUNCEMENT_SOURCES.values()],
        last_success_at__isnull=False,
    ))
    if yahoo_state and yahoo_state.last_success_at:
        successful.append(yahoo_state.last_success_at)
    yahoo_sync_pending = bool(yahoo_state and yahoo_state.status in {"queued", "running"})
    industry = industry_for_code(company_profile.industry_code) if company_profile else None
    return {
        "symbol": symbol,
        "market": instrument.exchange if instrument else None,
        "industry_code": company_profile.industry_code if company_profile else None,
        "industry": industry[0] if industry else "產業資料不足",
        "company_data_date": company_profile.data_date.isoformat() if company_profile and company_profile.data_date else None,
        "company_master_last_success_at": taipei_iso(company_master_state.last_success_at) if company_master_state else None,
        "overall_sentiment": label,
        "overall_explanation": explanation,
        "relevant_count": relevant_count,
        "period_days": 7,
        "unique_event_count": unique_event_count,
        "direct_count": direct_count,
        "industry_count": industry_count,
        "global_count": global_count,
        "evidence_strength": evidence_strength,
        "news_evidence": news_evidence,
        "yahoo_sync_status": yahoo_state.status if yahoo_state else "idle",
        "yahoo_sync_pending": yahoo_sync_pending,
        "latest_successful_sync_at": taipei_iso(max(successful)) if successful else None,
        "sources": sources,
        "sync_runs": sync_runs,
        "count": len(results),
        "results": results,
    }
