"""Daily refresh of the official listed/OTC company master in the news worker."""

from __future__ import annotations

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from market.models import CompanyProfile, GlobalNewsSyncLog, GlobalNewsSyncState, Instrument, StockEvaluation


SOURCE_KEY = "company-profiles"
SOURCE_NAME = "上市櫃公司主檔"
FEED_URL = "https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv"
REFRESH_SECONDS = 86_400
RETRY_SECONDS = 900


def _saved_evaluation_relation_inputs():
    states = list(StockEvaluation.objects.select_related("instrument"))
    if not states:
        return {}, states
    profiles = {
        (profile.exchange, profile.symbol): profile
        for profile in CompanyProfile.objects.filter(
            exchange__in={state.instrument.exchange for state in states},
            symbol__in={state.instrument.symbol for state in states},
        )
    }
    values = {}
    for state in states:
        instrument = state.instrument
        profile = profiles.get((instrument.exchange, instrument.symbol))
        values[(instrument.exchange, instrument.symbol)] = (
            instrument.name,
            profile.short_name if profile else "",
            profile.full_name if profile else "",
            profile.english_alias if profile else "",
            profile.industry_code if profile else "",
        )
    return values, states


def sync_due_company_profiles(*, force: bool = False, now=None) -> GlobalNewsSyncLog | None:
    current = now or timezone.now()
    state, _ = GlobalNewsSyncState.objects.get_or_create(
        source_key=SOURCE_KEY,
        defaults={"source_name": SOURCE_NAME, "feed_url": FEED_URL},
    )
    if not force and state.next_attempt_at and state.next_attempt_at > current:
        return None
    state.source_name = SOURCE_NAME
    state.feed_url = FEED_URL
    state.last_attempt_at = current
    state.save(update_fields=["source_name", "feed_url", "last_attempt_at", "updated_at"])
    log = GlobalNewsSyncLog.objects.create(
        source_key=SOURCE_KEY,
        source_name=SOURCE_NAME,
        started_at=current,
        status="running",
    )
    before_inputs, _ = _saved_evaluation_relation_inputs()
    before = Instrument.objects.filter(exchange=Instrument.Exchange.TPEX, active=True).count()
    output = StringIO()
    try:
        call_command("sync_company_profiles", stdout=output)
    except Exception:
        finished = timezone.now()
        state.failure_count += 1
        state.last_error_code = "COMPANY_MASTER_SYNC_FAILED"
        state.next_attempt_at = finished + timedelta(seconds=RETRY_SECONDS)
        state.save(update_fields=["failure_count", "last_error_code", "next_attempt_at", "updated_at"])
        log.status = "failed"
        log.error_code = state.last_error_code
        log.finished_at = finished
        log.save(update_fields=["status", "error_code", "finished_at"])
        return log

    finished = timezone.now()
    after = Instrument.objects.filter(exchange=Instrument.Exchange.TPEX, active=True).count()
    profile_count = CompanyProfile.objects.filter(exchange__in=["TWSE", "TPEX"]).count()
    state.last_success_at = finished
    state.next_attempt_at = finished + timedelta(seconds=REFRESH_SECONDS)
    state.last_http_status = 200
    state.last_error_code = ""
    state.failure_count = 0
    state.last_fetched_count = profile_count
    state.last_inserted_count = max(0, after - before)
    state.save(update_fields=[
        "last_success_at", "next_attempt_at", "last_http_status", "last_error_code",
        "failure_count", "last_fetched_count", "last_inserted_count", "updated_at",
    ])
    log.status = "success"
    log.http_status = 200
    log.fetched_count = profile_count
    log.inserted_count = max(0, after - before)
    log.finished_at = finished
    log.save(update_fields=["status", "http_status", "fetched_count", "inserted_count", "finished_at"])
    after_inputs, after_states = _saved_evaluation_relation_inputs()
    changed_keys = {key for key, value in after_inputs.items() if before_inputs.get(key) != value}
    if changed_keys:
        from market.services.stock_evaluations import queue_news_evaluation
        for state_row in after_states:
            instrument = state_row.instrument
            if (instrument.exchange, instrument.symbol) in changed_keys:
                queue_news_evaluation(instrument)
    return log
