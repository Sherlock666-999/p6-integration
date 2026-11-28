"""Bounded follow-up of the pre-open 11/30 research comparison."""
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from time import sleep
from uuid import uuid4
import json
import os
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.services.fugle_minute_permission import AFTER_CLOSE_CAPTURE_START, reviewed_minute_permission
from market.services.fugle_readonly_control import configured_control
from market.services.research_2330_entry_runtime import context_for_horizon
from market.services.research_2330_entry_settlement import _day_minutes, evaluate, effective_outcome_state, empty, run_settlement
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_2330_next_preview import read_preview, read_reference_prices
from market.services.research_minute_source import ResearchMinuteSourceStore, validate_packet
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI

ENTRY = date(2026, 11, 30)
ENDPOINTS = (ENTRY, date(2026, 12, 2), date(2026, 12, 4))
GRANT = "v3-2330-preview-followup-permission.reviewed.json"
DAILY_GRANT = "v3-2330-daily-followup-permission.reviewed.json"
# Only these pre-reservation guard rejections can safely release this worker's
# one-attempt marker. An actual HTTP attempt or ambiguous crash consumes it.
LOCAL_RETRYABLE = {"SHARED_PROVIDER_COOLDOWN", "ACTIVE_SYMBOL_LIMIT", "UPSTREAM_RATE_LIMITED"}


def release_unspent_attempt(root, attempt, error, *, checked_at):
    if error.code not in LOCAL_RETRYABLE or getattr(error, "fugle_request_attempted", False):
        return False
    # Keep a separate durable audit record before reopening the attempt.
    # The shared account ledger remains authoritative for the next request.
    path = root / f"v3-2330-preview-deferred-{uuid4().hex}.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(dict(attempt=attempt.name, checked_at=checked_at.isoformat(),
                       code=error.code, requests=0, retry_after_seconds=error.retry_after_seconds,
                       retry_after_at=error.retry_after_at.isoformat() if error.retry_after_at else None), stream)
    attempt.unlink()
    return True


def outcome_summary(outcomes):
    states = Counter()
    by_horizon = {"3": Counter(), "5": Counter()}
    for item in outcomes:
        state = effective_outcome_state(item["outcome"])
        states[state] += 1
        by_horizon[str(item["horizon"])][state] += 1
    if not states:
        status = "no_outcomes"
    elif len(states) == 1:
        status = next(iter(states))
    else:
        status = "partial"
    return dict(settlement_status=status, outcome_states=dict(states),
                outcome_states_by_horizon={h: dict(counts) for h, counts in by_horizon.items() if counts},
                settlement_complete=bool(states) and set(states) <= {
                    "observed_price_only_proxy", "excluded_holder_action"})


def capture_completed_session(root, day, grant, permission, *, now):
    """One shared after-close attempt per market session, including frozen-plan jobs."""
    local = now.astimezone(TAIPEI)
    if local.date() != day or local.time() < AFTER_CLOSE_CAPTURE_START:
        return dict(requests=0, source_status="outside_authorized_window")
    result = dict(requests=0, source_status="original_minutes_already_present")
    try:
        _, bars, _ = _day_minutes(root, day, now)
    except sqlite3.Error:
        # A damaged/busy original archive is not proof of absent data.
        # Do not spend a request that may not be safely persisted.
        return dict(result,source_status="blocked_minute_archive")
    except (OSError, ValueError, KeyError, TypeError):
        bars = []
    if bars and len(bars) == 266:
        return result
    attempt = root / f"v3-2330-preview-minute-attempt-{day}.json"
    try:
        with attempt.open("x", encoding="utf-8") as stream:
            json.dump({"attempted_at": now.isoformat(), "market_date": day.isoformat()}, stream)
    except FileExistsError:
        return dict(result, source_status="already_attempted_today")
    try:
        with override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant):
            receipt = FugleMinuteCandleProvider(settings.FUGLE_API_KEY).fetch_intraday_receipt()
        result["requests"] = 1
        market_day, _, complete = validate_packet(receipt, now=datetime.now(timezone.utc))
        if market_day != day:
            raise ValueError("Fugle market date differs from target date")
        result["source"] = ResearchMinuteSourceStore(root / "v3-cached-minute-observations.sqlite3").ingest(
            receipt, permission_sha256=permission["sha256"])
        _, verified, _ = _day_minutes(root, day, datetime.now(timezone.utc))
        result["source_status"] = "received_266_bars" if len(complete) == 266 and len(verified) == 266 else "received_incomplete_session"
    except IntradayProviderError as error:
        result.update(source_status=error.code, retry_after_seconds=error.retry_after_seconds,
                      retry_after_at=error.retry_after_at.isoformat() if error.retry_after_at else None,
                      requests=int(bool(getattr(error, "fugle_request_attempted", False))))
        result["retry_unspent_attempt"] = release_unspent_attempt(
            root, attempt, error, checked_at=datetime.now(timezone.utc))
    except sqlite3.Error:
        result["source_status"] = "blocked_minute_archive"
    except (OSError, ValueError, KeyError, TypeError):
        result["source_status"] = "invalid_or_unavailable_original_receipt"
    return result


def capture_with_bounded_retry(root, day, grant, permission, *, now, retry_unspent_once=False):
    """Retry a rejected local reservation once, never a sent or ambiguous HTTP."""
    result = capture_completed_session(root, day, grant, permission, now=now)
    if not (retry_unspent_once and result.get("retry_unspent_attempt") is True
            and result["requests"] == 0):
        return result
    seconds = result.get("retry_after_seconds")
    if type(seconds) is not int or not 1 <= seconds <= 60:
        return result
    retry_at = now + timedelta(seconds=seconds)
    if result.get("retry_after_at"):
        retry_at = max(retry_at, datetime.fromisoformat(result["retry_after_at"]))
    current = datetime.now(timezone.utc)
    delay = max(1, (retry_at-current).total_seconds()+1)
    if delay > 61 or (current+timedelta(seconds=delay)).astimezone(TAIPEI).date() != day:
        return result
    sleep(delay)
    later = datetime.now(timezone.utc)
    if (later < retry_at or later.astimezone(TAIPEI).date() != day
            or later.astimezone(TAIPEI).time() < AFTER_CLOSE_CAPTURE_START):
        return result
    # Do not use an expired grant or bypass a shared cooldown on retry.
    try:
        renewed = reviewed_minute_permission(settings.FUGLE_API_KEY, grant, now=later)
        if renewed["sha256"] != permission["sha256"]:
            return dict(result, retry_status="blocked_permission_changed")
    except (OSError, ValueError, TypeError, KeyError):
        return dict(result, retry_status="blocked_source_permission")
    retried = capture_completed_session(root, day, grant, renewed, now=later)
    return dict(retried, retry_count=1, initial_source_status=result["source_status"],
                initial_requests=0)


def daily_capture_calendar(root, now):
    day = now.astimezone(TAIPEI).date()
    cal = root / "v3-calendar-observations.sqlite3"
    if not cal.is_file() or cal.is_symlink():
        return "blocked_calendar"
    try:
        result = ResearchCalendarStore(cal).sessions_as_of(
            exchange="TWSE", since=day, until=day, prediction_at=now)
        if result["status"] != "available":
            return "blocked_calendar"
        for source in result["sources"]:
            validate_calendar_supplements(source, as_of=now)
        return "trading_session" if day in result["sessions"] else "closed_session"
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        return "blocked_calendar"


def persist_report(root, result):
    """Keep each actual execution outcome, not just successful settlements."""
    checked = datetime.fromisoformat(result["checked_at"])
    prefix = "v3-2330-daily-followup" if result["daily"] else "v3-2330-preview-followup"
    path = root / f"{prefix}-{checked.strftime('%Y%m%dT%H%M%S%f')}-{uuid4().hex}.json"
    # A report is private local audit evidence, never a published prediction.
    # Exclusive creation prevents repeated invocations from replacing evidence.
    with path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    return path


def frozen_outcomes(root, preview, references, *, as_of):
    signal = datetime.fromisoformat(preview["created_at"])
    anchor = date.fromisoformat(preview["price_session"])
    cache = {}
    outcomes = []
    for row in references["rows"]:
        horizon = row["horizon"]
        context = context_for_horizon(root, "next_session", signal, horizon, price_session=anchor)
        if context["entry_date"] != ENTRY.isoformat() or context["exit_date"] != row["exit_date"]:
            raise ValueError("Frozen holding period changed")
        for scenario, price in (("frozen_wait", None), ("exploratory", row["exploratory_price"]),
                                ("fixed_discount", row["fixed_discount_price"])):
            if scenario != "frozen_wait" and price is None:
                continue
            record = dict(signal_at=preview["created_at"], created_at=preview["created_at"], horizon=horizon,
                          slot="next_session", input_sha256=preview["input_sha256"], context=context,
                          output={"limit_scenario": dict(status="research_candidate" if price else "wait",
                                       candidate_price=price, strategy="2330-adaptive-price-policy-v2")})
            try:
                outcome = evaluate(root, record, as_of, cache, price_session=anchor)
            except (OSError, ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error):
                outcome = empty("blocked_data", "invalid_or_unavailable_entry_outcome_evidence", row["exit_date"])
            outcomes.append(dict(horizon=horizon, scenario=scenario, price=price, outcome=outcome))
    return outcomes


class Command(BaseCommand):
    help = "Check or run the three authorized after-close 2330 research follow-up dates."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--retry-unspent-once", action="store_true",
                            help="At most one bounded retry after an unspent local reservation rejection.")
        parser.add_argument("--daily", action="store_true",
                            help="Separately authorized ongoing 2330 after-close capture and saved-score settlement.")
        parser.add_argument("--settle-retained-only", action="store_true",
                            help="Re-evaluate the frozen plan on a later date; no HTTP or historical-source substitution.")
        parser.add_argument("--inspect-retained", action="store_true",
                            help="Check frozen scenarios at the current time without HTTP or archive writes.")

    def handle(self, *args, **options):
        root = options["root"].resolve()
        now = datetime.now(timezone.utc)
        local = now.astimezone(TAIPEI)
        if not getattr(settings, "INTRADAY_READ_ONLY_CACHE", False):
            raise CommandError("Read-only acceptance settings required")
        daily = options["daily"]
        grant = root / (DAILY_GRANT if daily else GRANT)
        retained_only = options["settle_retained_only"]
        inspect = options["inspect_retained"]
        if inspect and (daily or options["execute"] or retained_only or options["retry_unspent_once"]):
            raise CommandError("--inspect-retained is a standalone read-only check")
        if retained_only and not options["execute"]:
            raise CommandError("--settle-retained-only requires --execute")
        result = dict(research_only=True, servable=False, date=local.date().isoformat(),
                      daily=daily, requests=0, outcomes=[], settlement_complete=False,
                      mode="inspect_retained" if inspect else "retained_only" if retained_only else "bounded_capture")
        def emit(**fields):
            result.update(fields)
            if options["execute"]:
                result.setdefault("checked_at",datetime.now(timezone.utc).isoformat())
                result.setdefault("business_status",result["status"])
                persist_report(root,result)
            self.stdout.write(json.dumps(result,ensure_ascii=False,allow_nan=False))
        if options["execute"] and not daily and (
                (retained_only and local.date() < ENTRY)
                or (not retained_only and (local.date() not in ENDPOINTS or local.time() < AFTER_CLOSE_CAPTURE_START))):
            emit(status="outside_authorized_window")
            return
        try:
            permission = reviewed_minute_permission(settings.FUGLE_API_KEY, grant, now=now)
            if not (retained_only or inspect):
                control = configured_control(settings.FUGLE_API_KEY)
                if control is None or not control.path.is_file():
                    raise ValueError("Shared account ledger missing")
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            emit(status="blocked_source_permission")
            return
        if daily:
            if not options["execute"]:
                emit(status="ready_to_schedule",capture_scope="one_current_completed_TWSE2330_session")
                return
            # Never retrieve yesterday's minutes from today's intraday URL.
            # Off-hours or closed-session invocation can still settle retained
            # evidence, including previously matured scheduled scores.
            if retained_only or local.time() < AFTER_CLOSE_CAPTURE_START:
                result["source_status"] = "retained_only_no_http"
            else:
                calendar = daily_capture_calendar(root, now)
                if calendar == "trading_session":
                    result.update(capture_with_bounded_retry(root, local.date(), grant, permission, now=now,
                        retry_unspent_once=options["retry_unspent_once"]))
                else:
                    result["source_status"] = calendar
            try:
                result["entry_research_settlement"] = run_settlement(root, execute=True)
                result["settlement_complete"] = result["entry_research_settlement"]["settlement_complete"]
                result["business_status"] = result["entry_research_settlement"]["business_status"]
            except (OSError, ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error):
                result["entry_research_settlement"] = dict(status="blocked_data",
                    business_status="blocked_settlement",settlement_complete=False,
                    missing=["invalid_or_unavailable_entry_outcome_evidence"])
                result["business_status"] = "blocked_settlement"
            if result["source_status"] not in {"retained_only_no_http", "closed_session",
                                                "original_minutes_already_present", "received_266_bars"}:
                result["business_status"] = "blocked_capture"
            emit(status="daily_followup_checked")
            return
        # Read the frozen pre-open artifacts as of their original research window.
        reference_cutoff = datetime.combine(ENTRY, time(8, 59), TAIPEI)
        if inspect:
            reference_cutoff = min(now, reference_cutoff)
        preview = read_preview(root, as_of=reference_cutoff)
        references = read_reference_prices(root, preview, as_of=reference_cutoff) if preview else None
        if not preview or not references or preview["target_date"] != ENTRY.isoformat():
            if options["execute"]:
                emit(status="blocked_frozen_preview")
            raise CommandError("Frozen pre-open evidence missing or changed")
        if not (options["execute"] or inspect):
            emit(status="ready_to_schedule",endpoints=list(map(str,ENDPOINTS)))
            return
        # Fixed dates were reviewed, but an actual official session can still
        # be cancelled. Never capture a closed/unverified current session.
        if retained_only or inspect:
            result["source_status"] = "retained_only_no_http"
        else:
            calendar = daily_capture_calendar(root,now)
            if calendar == "trading_session":
                result.update(capture_with_bounded_retry(root, local.date(), grant, permission, now=now,
                            retry_unspent_once=options["retry_unspent_once"]))
            else:
                result["source_status"] = calendar
        cutoff = datetime.now(timezone.utc)
        try:
            result["outcomes"] = frozen_outcomes(root, preview, references, as_of=cutoff)
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error):
            if not inspect:
                emit(status="blocked_frozen_context",preview_sha256=sha(preview))
            raise CommandError("Frozen holding period unavailable or changed") from None
        result.update(outcome_summary(result["outcomes"]))
        # A valid invocation or exit code is not evidence of a completed capture.
        if not (retained_only or inspect) and result["source_status"] not in {"original_minutes_already_present", "received_266_bars"}:
            result["business_status"] = "blocked_capture"
        elif result["settlement_complete"]:
            result["business_status"] = "settlement_complete"
        else:
            result["business_status"] = result["settlement_status"]
        emit(status="followup_checked", checked_at=cutoff.isoformat(), preview_sha256=sha(preview))
