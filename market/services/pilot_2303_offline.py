"""Read-only, externally reviewed 2303 opening / H3 / H5 development replay.

See docs/pilot_2303_offline.md for the trust boundary and required bundle.
No data collection, model export, registry, live probabilities or order entry.
"""
import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from math import log
import re
from statistics import fmean
import sys

from market.services.probabilistic_core import HORIZONS, opening_forecast
from market.services.probabilistic_opening import estimate, features
from market.services.research_absolute_labels import build_absolute_net_return_label
from market.services.research_corporate_actions import ActionCoverage, _action_from_record
from market.services.research_price_store import _utc
from market.services.research_total_return import ReturnBar, TAIPEI
from market.services.trading_costs import (
    BUY_COMMISSION_RATE, SELL_STOCK_TAX_RATE, CostProfile, ordinary_stock_tick,
)

SCHEMA = "twse-2303-offline-v1"
DAILY = "twse_daily_quotes"
BOUNDS = "TWSE-TWT84U-dated"
ACTIONS = "reviewed-effective-actions-v1"
LIMIT = 8_000_000
PURGE, MIN_TRAIN, MIN_TEST = 10, 80, 20
PROFILE = CostProfile(
    "pilot-2303-board-5bps-v1", date(2025, 1, 1), date(2026, 12, 31),
    BUY_COMMISSION_RATE, Decimal(10), Decimal(20), SELL_STOCK_TAX_RATE, Decimal(5),
    "Explicit offline scenario, not the private CORE settlement policy or broker fills",
)


class Blocked(ValueError):
    pass


def _require(condition, reason):
    if not condition:
        raise Blocked(reason)


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate_json_key")
    return obj


def _bad_number(_):
    raise Blocked("invalid_number")


def _timestamp(value):
    stamp = datetime.fromisoformat(value)
    _require(stamp.utcoffset() is not None, "timezone_required")
    return stamp


def _price(value):
    _require(re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,8})?", value), "invalid_price")
    number = Decimal(value)
    _require(0 < number <= 1_000_000, "invalid_price")
    return number


def _proof(record, source, as_of, *, day=None, earliest=None):
    _require(record["exchange"] == "TWSE" and record["symbol"] == "2303"
             and record["source"] == source, "wrong_instrument_or_source")
    if day is not None:
        _require(record["trade_date"] == day.isoformat(), "session_mismatch")
    _require(isinstance(record["revision"], str) and record["revision"].strip()
             and re.fullmatch("[0-9a-f]{64}", record["response_sha256"]), "invalid_receipt")
    received = _timestamp(record["received_at"])
    committed = _timestamp(record["committed_at"])
    _require((earliest is None or earliest <= received)
             and received <= committed <= as_of, "invalid_receipt_clock")
    return committed


def _signal(day):
    return datetime.combine(day, time(20), TAIPEI)


def _daily(record, day, as_of):
    observed = _proof(record, DAILY, as_of, day=day,
                      earliest=datetime.combine(day, time(13, 30), TAIPEI))
    _require(record["price_basis"] == "raw" and record["tradable"] is True
             and type(record["volume_shares"]) is int and record["volume_shares"] > 0,
             "missing_raw_tradable_daily_bar")
    band = record["bounds"]
    known = _proof(band, BOUNDS, as_of, day=day)
    low, reference, high = (_price(band[k]) for k in ("lower", "reference", "upper"))
    _require(low < reference < high and not low % ordinary_stock_tick(low)
             and not high % ordinary_stock_tick(high), "invalid_dated_bounds")
    bar = ReturnBar("TWSE", "2303", day, *(_price(record[k]) for k in ("open", "high", "low", "close")),
                    record["volume_shares"], max(observed, known), DAILY, record["revision"],
                    tradable=True, limit_down=low, limit_up=high)
    bar.validate()
    return bar, reference, known


def _coverage(record, previous, day, as_of, event_ids):
    if record is None:
        return None
    committed = _proof(record, ACTIONS, as_of, day=day,
                       earliest=datetime.combine(day, time(13, 30), TAIPEI))
    proof = ActionCoverage("TWSE", "2303", ACTIONS, date.fromisoformat(record["starts_on"]),
                           day, record["complete"], record["response_sha256"],
                           _timestamp(record["received_at"]), committed, record["revision"])
    proof.row()
    _require(proof.starts_on == previous + timedelta(days=1), "action_interval_gap")
    _require(isinstance(record["events"], list), "action_events_required")
    events = []
    for raw in record["events"]:
        event = _action_from_record(raw)
        _require((event.exchange, event.symbol, event.source) == ("TWSE", "2303", ACTIONS)
                 and proof.starts_on <= event.effective_date <= day
                 and event.available_at <= committed and event.event_id not in event_ids,
                 "invalid_event_identity_or_clock")
        event_ids.add(event.event_id)
        events.append(event)
    return proof, events


def _read(bundle, as_of):
    _require(bundle["schema"] == SCHEMA and bundle["scope"] == "offline_research_only"
             and bundle["symbol"] == "2303" and bundle["exchange"] == "TWSE",
             "wrong_bundle_scope")
    calendar = bundle["calendar"]
    days = [date.fromisoformat(s) for s in calendar["sessions"]]
    _require(2 <= len(days) <= 600 and days == sorted(set(days))
             and all(d.weekday() < 5 for d in days)
             and PROFILE.valid_from <= days[0] <= days[-1] <= PROFILE.valid_through,
             "unsupported_or_unordered_calendar")
    known = _proof(calendar, "reviewed-TWSE-calendar-v1", as_of)
    _require(known <= _signal(days[0]), "calendar_not_known_at_first_signal")
    _require(isinstance(bundle["rows"], list) and len(bundle["rows"]) == len(days),
             "missing_or_duplicate_sessions")
    bars, references, coverage, event_ids = [], [], [None], set()
    for i, (day, row) in enumerate(zip(days, bundle["rows"], strict=True)):
        bar, ref, ref_at = _daily(row, day, as_of)
        bars.append(bar)
        references.append((ref, ref_at))
        if i:
            coverage.append(_coverage(row.get("action_coverage"), days[i - 1], day, as_of, event_ids))
    return days, bars, references, coverage


def _outcome(days, bars, coverage, entry, horizon, cutoff):
    stop = entry + horizon
    if stop > len(days):
        return None, "unmatured_calendar_tail"
    span = coverage[entry:stop]
    if any(item is None or not item[0].complete for item in span):
        return None, "action_coverage_incomplete"
    receipts = [proof for proof, _ in span]
    state = dict(
        exchange="TWSE", symbol="2303", source=ACTIONS, coverage_status="complete",
        starts_on=receipts[0].starts_on, ends_on=receipts[-1].ends_on,
        coverage_available_at=_utc(max(p.available_at for p in receipts)),
        coverage_sha256=hashlib.sha256("".join(p.document_sha256 for p in receipts).encode()).hexdigest(),
        actions=[event for _, events in span for event in events],
    )
    label = build_absolute_net_return_label(
        exchange="TWSE", symbol="2303", signal_date=days[entry - 1],
        sessions=days[entry - 1:stop], horizon_sessions=horizon,
        stock_bars=bars[entry:stop], action_state=state, profile=PROFILE, label_as_of=cutoff,
    )
    if label["status"] != "ready_research_label":
        return None, label["missing_reason"]
    _require(label["available_at"] <= _utc(cutoff), "immature_label")
    return float(label["absolute_net_return"]), None


def _cohort(dataset, positions, cutoff):
    days, bars, references, coverage = dataset
    rows, missing = [], {k: Counter() for k in ("opening", "3", "5")}
    for i in positions:
        signal = _signal(days[i - 1])
        reference, known = references[i]
        if max(known, bars[i - 1].available_at) > signal:
            missing["opening"]["signal_inputs_late"] += 1
            continue
        if bars[i].available_at > cutoff:
            missing["opening"]["opening_not_observed_by_cutoff"] += 1
            continue
        prior = bars[i - 1]
        row = dict(reference=reference, actual=bars[i].open,
                   x=features((prior.open, prior.high, prior.low, prior.close)),
                   gap=float(bars[i].open / reference - 1), returns={})
        for horizon in HORIZONS:
            key = str(horizon)
            value, reason = _outcome(days, bars, coverage, i, horizon, cutoff)
            if reason:
                missing[key][reason] += 1
            else:
                row["returns"][key] = value
        rows.append(row)
    return rows, missing


def _score(key, forecast, train, test):
    if key == "opening":
        q = forecast["opening_gap_quantiles"]
        # The OHLC challenger observes only the completed previous session.
        neighbours = [dict(x=r["x"], gap=r["gap"]) for r in train]
        errors = [abs(float(r["actual"]) -
                      estimate(neighbours, r["x"], float(r["reference"]))["predicted_open"])
                  for r in test]
        return dict(
            mae_twd=fmean(abs(float(r["actual"]) - float(r["reference"]) * (1 + q["p50"])) for r in test),
            prior_ohlc_neighbours_mae_twd=fmean(errors),
            reference_mae_twd=fmean(float(abs(r["actual"] - r["reference"])) for r in test),
            coverage80=fmean(q["p10"] <= r["gap"] <= q["p90"] for r in test),
        )
    dist = forecast["returns"][key]
    p = dist["win_probability"]
    realized = [r["returns"][key] for r in test if key in r["returns"]]
    return dict(
        brier=fmean((p - (r > 0)) ** 2 for r in realized), fixed_half_brier=0.25,
        log_loss=-fmean(log(max(1e-8, p if r > 0 else 1 - p)) for r in realized),
        net_return_mae=fmean(abs(dist["mean"] - r) for r in realized),
        zero_return_mae=fmean(abs(r) for r in realized),
    )


def _run(dataset, as_of):
    days = dataset[0]
    # Choose the split from the unfiltered calendar, never the number of eligible rows.
    split = 1 + (len(days) - 1) * 3 // 4
    stop = max(1, split - PURGE)
    frozen = _signal(days[split - 1])
    train, train_missing = _cohort(dataset, range(1, stop), frozen)
    # Empirical gap and return distributions do not depend on the test-day level.
    # Only share gap quantiles; scale each test date by its own known reference.
    forecast = opening_forecast(train[-1]["reference"], train, min_samples=MIN_TRAIN) if train else None
    test, test_missing = _cohort(dataset, range(split, len(days)), as_of)
    metrics = {}
    for key in ("opening", "3", "5"):
        def count(rows):
            return len(rows) if key == "opening" else sum(key in r["returns"] for r in rows)

        n, m = count(train), count(test)
        incomplete = (train_missing["opening"] or test_missing["opening"] or train_missing[key]
                      or set(test_missing[key]) - {"unmatured_calendar_tail"})
        status = ("blocked_data" if incomplete else
                  "insufficient_data" if n < MIN_TRAIN or m < MIN_TEST else "offline_scored")
        metrics[key] = dict(status=status, training_dates=n, test_dates=m,
                            missing_training_dates=max(0, MIN_TRAIN - n),
                            missing_test_dates=max(0, MIN_TEST - m),
                            training_exclusions=dict(train_missing[key]),
                            test_exclusions=dict(test_missing[key]),
                            scores=_score(key, forecast, train, test) if status == "offline_scored" else None)
    statuses = {item["status"] for item in metrics.values()}
    return dict(status="blocked_data" if "blocked_data" in statuses else
                "insufficient_data" if "insufficient_data" in statuses else "offline_scored",
                cost_profile=PROFILE.version, training_cutoff=frozen.isoformat(),
                minimum_training_dates=MIN_TRAIN, minimum_test_dates=MIN_TEST,
                last_training_entry=days[stop-1].isoformat() if stop > 1 else None,
                last_possible_training_exit=days[stop+3].isoformat() if stop > 1 else None,
                purged_entry_dates=split-stop, first_test_entry=days[split].isoformat(),
                final_session=days[-1].isoformat(), tasks=metrics)


def evaluate(raw, *, reviewed_sha256, as_of):
    """The pinned SHA must come from independent review, NOT the input bundle."""
    report = dict(schema=SCHEMA, exchange="TWSE", symbol="2303", research_only=True,
                  servable=False, historical_pit_certified=False, true_execution_observed=False)
    try:
        _require(isinstance(raw, bytes) and len(raw) <= LIMIT, "invalid_input_size")
        digest = hashlib.sha256(raw).hexdigest()
        _require(digest == reviewed_sha256, "reviewed_bundle_hash_mismatch")
        _require(isinstance(as_of, datetime) and as_of.utcoffset() is not None
                 and as_of <= datetime.now(timezone.utc), "invalid_as_of")
        bundle = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_bad_number)
        report.update(as_of=_utc(as_of), input_sha256=digest)
        return dict(report, **_run(_read(bundle, as_of), as_of))
    except Blocked as exc:
        return dict(report, status="blocked_data", reason=str(exc))
    except (KeyError, TypeError, ValueError, ArithmeticError, RecursionError):
        return dict(report, status="blocked_data", reason="invalid_bundle_or_evidence")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-sha256", required=True)
    parser.add_argument("--as-of", type=datetime.fromisoformat, required=True)
    args = parser.parse_args(argv)
    result = evaluate(sys.stdin.buffer.read(LIMIT + 1), reviewed_sha256=args.reviewed_sha256,
                      as_of=args.as_of)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "offline_scored" else 2


if __name__ == "__main__":
    raise SystemExit(main())
