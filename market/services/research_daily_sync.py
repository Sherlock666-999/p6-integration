"""Bounded daily research synchronization using an injected, throttled provider."""

import hashlib
import json
import random
import time
from datetime import date, datetime, time as day_time, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from market.providers.intraday import IntradayProviderError
from market.services.research_price_store import PriceObservation


TAIPEI = ZoneInfo("Asia/Taipei")
RETRYABLE = {
    "UPSTREAM_RATE_LIMITED", "UPSTREAM_TIMEOUT", "UPSTREAM_CONNECTION_FAILED",
}


def sync_daily_batch(store, *, exchange, symbol, source, sessions, fetch,
                     max_requests=3, max_wait_seconds=60, dry_run=True,
                     calendar_sources=None,
                     clock=lambda: datetime.now(timezone.utc),
                     sleep=time.sleep, jitter=random.random):
    """Commit only a complete caller-specified official-session batch.

    The caller supplies a fetch wrapper that enforces the shared provider quota.
    Checkpoints track an exact date window, permitting an explicit retry/revision
    pass while preserving every version first observed in previous passes.
    """
    if type(max_requests) is not int or not 1 <= max_requests <= 10:
        raise ValueError("Request budget must be an integer between 1 and 10")
    if type(max_wait_seconds) is not int or not 0 <= max_wait_seconds <= 3600:
        raise ValueError("Wait budget must be an integer between 0 and 3600")
    if (not sessions or any(type(day) is not date for day in sessions)
            or len(set(sessions)) != len(sessions)):
        raise ValueError("A nonempty, unique official session list is required")
    ordered = sorted(sessions)
    if (ordered[-1] - ordered[0]).days >= 365:
        raise ValueError("Daily batch must span fewer than 365 days")
    if exchange not in {"TWSE", "TPEX"}:
        raise ValueError("Unsupported market")
    if any(not isinstance(value, str) or not value.strip() for value in (symbol, source)):
        raise ValueError("Stock and source identifiers are required")
    plan = {
        "exchange": exchange, "symbol": symbol, "source": source,
        "sessions": [day.isoformat() for day in ordered],
        "schema": "research-daily-v1",
    }
    job_key = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan = {**plan, "calendar_sources": calendar_sources or []}
    result = {"job_key": job_key, "requests": 0, "inserted": 0, "missing_sessions": []}
    if dry_run:
        return {**result, "status": "dry_run", "plan": plan}
    token = store.claim_job(job_key, now=clock(), seconds=max_wait_seconds + 300)
    if token is None:
        return {**result, "status": "busy"}
    try:
        run_id = store.start_run(job_key, plan, now=clock(), lease_token=token)
        try:
            outcome = _sync_claimed(
                store, exchange, symbol, source, ordered, fetch, max_requests,
                max_wait_seconds, clock, sleep, jitter, result, token, run_id,
            )
        except Exception:
            # Exception messages may contain credentials or provider payloads.
            store.finish_run(run_id, now=clock(), result={
                **result, "status": "failed", "error_code": "BATCH_PROCESSING_FAILED",
            })
            raise
        if outcome["status"] != "committed":
            store.finish_run(run_id, now=clock(), result=outcome)
        return {**outcome, "run_id": run_id}
    finally:
        store.release_job(job_key, token)


def _sync_claimed(store, exchange, symbol, source, ordered, fetch, max_requests,
                  max_wait_seconds, clock, sleep, jitter, result, lease_token, run_id):
    job_key = result["job_key"]
    expected = store.checkpoint(job_key)
    waited = 0
    for attempt in range(max_requests):
        result["requests"] += 1
        try:
            candles = list(fetch(symbol, ordered[0], ordered[-1]))
            break
        except IntradayProviderError as error:
            now = clock()
            delay = max(2 ** attempt + jitter(), error.retry_after_seconds)
            if error.retry_after_at is not None:
                delay = max(delay, (error.retry_after_at - now).total_seconds())
            if (error.code not in RETRYABLE or result["requests"] == max_requests
                    or waited + delay > max_wait_seconds):
                return {**result, "status": "failed", "error_code": error.code}
            sleep(delay)
            waited += delay
    seen = clock()
    prior = {
        row.bar_start_at.astimezone(TAIPEI).date(): row
        for row in store.as_of(
            exchange=exchange, symbol=symbol, timeframe="D", source=source,
            start_at=datetime.combine(ordered[0], day_time(9), TAIPEI),
            prediction_at=seen,
        )
    }
    observations = []
    returned = set()
    for candle in candles:
        if type(candle.trade_date) is not date or candle.trade_date not in ordered:
            raise ValueError("Source returned a date outside the official session batch")
        if candle.trade_date in returned:
            raise ValueError("Source returned a duplicate trading date")
        returned.add(candle.trade_date)
        start = datetime.combine(candle.trade_date, day_time(9), TAIPEI)
        end = datetime.combine(candle.trade_date, day_time(13, 30), TAIPEI)
        values = (candle.open, candle.high, candle.low, candle.close)
        if any(value is None for value in values):
            continue
        if any(not isinstance(value, Decimal) for value in values):
            raise ValueError("Source prices must use Decimal")
        # Canonical numeric strings keep equivalent decimal scales idempotent.
        canonical = []
        for value in values:
            text = format(value, "f")
            canonical.append(text.rstrip("0").rstrip(".") if "." in text else text)
        revision = hashlib.sha256(json.dumps(
            [*canonical, candle.volume_shares], separators=(",", ":")
        ).encode()).hexdigest()
        previous = prior.get(candle.trade_date)
        if previous is not None:
            if (values == (previous.open, previous.high, previous.low, previous.close)
                    and candle.volume_shares == previous.volume_shares):
                revision = previous.revision
            else:
                revision += "." + hashlib.sha256(previous.revision.encode()).hexdigest()
        observation = PriceObservation(
            exchange, symbol, "D", source, start, end, seen, seen, revision,
            *values, candle.volume_shares,
        )
        observation.row()
        observations.append(observation)
    complete = {row.bar_start_at.date() for row in observations}
    missing = sorted(set(ordered) - complete)
    if missing:
        return {**result, "status": "partial",
                "missing_sessions": [day.isoformat() for day in missing]}
    # Each successful observation pass has its own monotonically increasing token.
    token = str(int(expected or "0") + 1)
    manifest = [[row.bar_start_at.isoformat(), row.revision] for row in observations]
    manifest_hash = hashlib.sha256(json.dumps(
        {"job_key": job_key, "versions": manifest}, sort_keys=True,
        separators=(",", ":"),
    ).encode()).hexdigest()
    result = {**result, "input_sha256": manifest_hash, "observed_bars": len(observations),
              "input_versions": manifest}
    inserted = store.append(observations, job_key=job_key,
                            expected_checkpoint=expected, checkpoint=token,
                            lease_token=lease_token, now=clock(),
                            run_id=run_id, run_result=result,
                            expected_revisions=[
                                prior[row.bar_start_at.date()].revision
                                if row.bar_start_at.date() in prior else None
                                for row in observations
                            ])
    return {**result, "status": "committed", "inserted": inserted, "checkpoint": token}
