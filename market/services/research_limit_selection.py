"""Frozen conditional utility selection for research-only limit candidates.

Selection never receives the target candle or realized target outcomes. The
training input must come from a prior, separately fitted candidate generator.
No statistical claim here substitutes for PIT or execution validation.
"""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal, localcontext
import hashlib
import json
import random

from market.services.research_limit_comparison import _summary, paired_limit_intervals
from market.services.research_limit_orders import BuyLimitPlan, TAIPEI


SELECTION_VERSION = "conditional-limit-utility-v1"
CANDIDATES = ("atr14_zone_upper", "fixed_discount_0_5_percent", "training_low_quantile_25")
MINIMUM_DATES = 30
MINIMUM_FILLS = 10
RISK_PENALTY = Decimal("0.5")
ZONE_WIDTH_THRESHOLD = Decimal("0.015")
BOOTSTRAP_DRAWS = 500
BLOCK_DAYS = 10
SEED = 20261120


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False, default=str).encode()).hexdigest()


def _decimal(value):
    if isinstance(value, float) or isinstance(value, bool):
        raise ValueError("utility monetary inputs must use Decimal or decimal text")
    result = value if isinstance(value, Decimal) else Decimal(value)
    if not result.is_finite():
        raise ValueError("utility inputs must be finite")
    return result


def _regime(features):
    value = _decimal(features["zone_width_fraction"])
    if value < 0 or value > 1:
        raise ValueError("invalid signal zone-width feature")
    return "wide_zone" if value >= ZONE_WIDTH_THRESHOLD else "narrow_zone"


def _training_stats(rows, candidate):
    valid = [row for row in rows if row["outcomes"][candidate]["return_per_signal_cash_baseline"] is not None]
    for row in valid:
        outcome = row["outcomes"][candidate]
        if type(outcome["conservative_fill_estimate"]) is not bool:
            raise ValueError("scenario fill indicator must be bool")
        if outcome["conservative_fill_estimate"]:
            if (_decimal(outcome["max_adverse_bound"]) > 0 or
                    _decimal(outcome["conditional_net_return"]) != _decimal(outcome["return_per_signal_cash_baseline"])):
                raise ValueError("inconsistent filled outcome or adverse bound")
        elif _decimal(outcome["return_per_signal_cash_baseline"]) != 0:
            raise ValueError("unfilled cash baseline must be zero")
    with localcontext() as context:
        context.prec = 34
        n = len(valid)
        fills = [row for row in valid if row["outcomes"][candidate]["conservative_fill_estimate"]]
        net = [_decimal(row["outcomes"][candidate]["return_per_signal_cash_baseline"]) for row in valid]
        downside = [max(Decimal(0), -_decimal(row["outcomes"][candidate]["max_adverse_bound"]))
                    if row["outcomes"][candidate]["conservative_fill_estimate"] else Decimal(0) for row in valid]
        dates = {row["signal_date"] for row in valid}
        values = [value - RISK_PENALTY * risk for value, risk in zip(net, downside)]
        lower = upper = None
        if len(dates) >= MINIMUM_DATES and len(fills) >= MINIMUM_FILLS and n == len(rows):
            # This model conditions on one symbol, so one observation per signal date.
            rng = random.Random(SEED)
            simulated = []
            for _ in range(BOOTSTRAP_DRAWS):
                selected = []
                while len(selected) < n:
                    start = rng.randrange(n - BLOCK_DAYS + 1)
                    selected.extend(values[start:start + BLOCK_DAYS])
                simulated.append(sum(selected[:n], Decimal(0)) / n)
            simulated.sort()
            lower, upper = simulated[int(Decimal("0.025") * (BOOTSTRAP_DRAWS - 1))], simulated[int(Decimal("0.975") * (BOOTSTRAP_DRAWS - 1))]
        fill_frequency = Decimal(len(fills)) / n if n else None
        conditional_net = sum((_decimal(row["outcomes"][candidate]["conditional_net_return"]) for row in fills), Decimal(0)) / len(fills) if fills else None
        expected = sum(net, Decimal(0)) / n if n else None
        risk = sum(downside, Decimal(0)) / n if n else None
        mean = sum(values, Decimal(0)) / n if n else None
        return {"signals": len(rows), "valid_signals": n, "independent_signal_dates": len(dates),
                "assumed_fills": len(fills), "estimated_scenario_fill_frequency": fill_frequency,
                "conditional_net_return_if_assumed_filled": conditional_net,
                "expected_per_signal_net_return": expected, "expected_downside_bound_per_signal": risk,
                "utility_mean": mean, "utility_block_95": [lower, upper],
                "eligible": lower is not None and lower > 0,
                "eligibility_reason": "positive_training_utility_lower_bound" if lower is not None and lower > 0 else
                    "insufficient_complete_sample" if lower is None else "utility_lower_bound_not_positive"}


def fit_limit_selector(comparison, *, evaluation_cutoff):
    if type(evaluation_cutoff) is not date or date.fromisoformat(comparison["cutoff"]) >= evaluation_cutoff:
        raise ValueError("candidate fitting cutoff must precede selector evaluation")
    rows = comparison["samples"]
    identities = set()
    training = []
    grouped = {}
    for symbol, fit in comparison["quantile_fits"].items():
        if fit is not None and date.fromisoformat(fit["last_training_label"]) >= date.fromisoformat(comparison["cutoff"]):
            raise ValueError("candidate fit includes later labels")
    for row in sorted(rows, key=lambda row: (row["signal_date"], row["symbol"])):
        signal, target = date.fromisoformat(row["signal_date"]), date.fromisoformat(row["target_date"])
        if target <= signal:
            raise ValueError("limit outcome must mature after its signal")
        identity = row["symbol"], signal
        if identity in identities:
            raise ValueError("duplicate stock signal in selection input")
        identities.add(identity)
        if target >= evaluation_cutoff or signal >= evaluation_cutoff:
            continue
        if signal < date.fromisoformat(comparison["cutoff"]):
            raise ValueError("selector training precedes candidate fit cutoff")
        if comparison["quantile_fits"].get(row["symbol"]) is None:
            raise ValueError("selector stock has no prior candidate fit")
        regime = _regime(row["signal_features"])
        training.append(row)
        for group in (row["symbol"] + "|" + regime, row["symbol"] + "|all"):
            grouped.setdefault(group, []).append(row)
    statistics = {key: {candidate: _training_stats(group, candidate) for candidate in CANDIDATES}
                  for key, group in sorted(grouped.items())}
    model = {"schema": SELECTION_VERSION, "status": "research_only", "servable": False,
             "candidate_cutoff": comparison["cutoff"], "evaluation_cutoff": evaluation_cutoff.isoformat(),
             "training_signals": len(training),
             "training_from": min((row["signal_date"] for row in training), default=None),
             "training_labels_end": max((row["target_date"] for row in training), default=None),
             "training_sha256": _digest(training), "candidate_fits_sha256": _digest(comparison["quantile_fits"]),
             "cost_profile_version": comparison["cost_profile_version"], "constraints": comparison["constraints"],
             "historical_availability": comparison["historical_availability"],
             "rule": {"risk_penalty": str(RISK_PENALTY), "zone_width_threshold": str(ZONE_WIDTH_THRESHOLD),
                      "minimum_dates": MINIMUM_DATES, "minimum_fills": MINIMUM_FILLS,
                      "bootstrap_draws": BOOTSTRAP_DRAWS, "block_days": BLOCK_DAYS, "seed": SEED,
                      "tie_break": "highest_utility_lower_bound_then_mean_then_candidate_name",
                      "fallback": "same_symbol_all_regimes_when_regime_sample_incomplete",
                      "wait_cash_return": "0"}, "groups": statistics}
    model["model_sha256"] = _digest(model)
    return model


def validate_selector_integrity(model):
    if model.get("schema") != SELECTION_VERSION or model.get("status") != "research_only" or model.get("servable") is not False:
        raise ValueError("unsupported or unsafe limit selector")
    if model.get("model_sha256") != _digest({key: value for key, value in model.items() if key != "model_sha256"}):
        raise ValueError("limit selector integrity failure")
    return model["model_sha256"]


def select_limit_candidate(model, *, symbol, signal_date, signal_features, candidates):
    expected = validate_selector_integrity(model)
    signal = date.fromisoformat(signal_date)
    if signal < date.fromisoformat(model["evaluation_cutoff"]) or (model["training_labels_end"] is not None and
        signal <= date.fromisoformat(model["training_labels_end"])):
        raise ValueError("signal precedes model eligibility or label maturity")
    regime = _regime(signal_features)
    key = symbol + "|" + regime
    stats = model["groups"].get(key, {})
    if not stats or any(item["eligibility_reason"] == "insufficient_complete_sample" for item in stats.values()):
        key = symbol + "|all"
        stats = model["groups"].get(key, {})
    eligible = [(name, item) for name, item in stats.items() if item["eligible"] and name in candidates]
    eligible.sort(key=lambda pair: (-_decimal(pair[1]["utility_block_95"][0]), -_decimal(pair[1]["utility_mean"]), pair[0]))
    base = {"symbol": symbol, "signal_date": signal_date, "model_sha256": expected,
            "condition_group": key, "status": "research_only", "servable": False,
            "actual_fill_probability": None, "confidence": "待驗證"}
    if not eligible:
        return {**base, "decision": "wait", "selected_candidate": None, "limit_price": None,
                "reason": "No complete conditional sample with positive risk-penalized utility lower bound."}
    name, selected = eligible[0]
    candidate = candidates[name]
    try:
        exchange, code = symbol.split(":", 1)
        created = datetime.fromisoformat(candidate["order_created_at"])
        order = BuyLimitPlan(exchange, code, created, created,
            datetime.fromisoformat(candidate["eligible_start_at"]), datetime.fromisoformat(candidate["valid_until"]),
            _decimal(candidate["limit_price"]), 1000, "board",
            _decimal(candidate["cancel_below"]) if candidate.get("cancel_below") is not None else None)
        order.validate()
        if created.astimezone(TAIPEI).date() != signal:
            raise ValueError("candidate creation does not match signal date")
    except (KeyError, TypeError) as error:
        raise ValueError("selected candidate requires a complete time-bounded price plan") from error
    return {**base, "decision": "research_candidate", "selected_candidate": name,
            "limit_price": str(order.limit_price), "estimates": selected,
            "reason": "Frozen prior-data conditional utility qualifies under research execution assumptions."}


def backtest_limit_selector(comparison, *, evaluation_cutoff):
    model = fit_limit_selector(comparison, evaluation_cutoff=evaluation_cutoff)
    decisions = []
    paired = []
    realized = []
    for row in comparison["samples"]:
        if date.fromisoformat(row["signal_date"]) < evaluation_cutoff:
            continue
        # Deliberately exclude target outcomes from the decision function.
        decision = select_limit_candidate(model, symbol=row["symbol"], signal_date=row["signal_date"],
            signal_features=row["signal_features"], candidates=row["candidates"])
        name = decision["selected_candidate"]
        outcome = row["outcomes"][name] if name else dict(status="wait", touched=False,
            conservative_fill_estimate=False, conditional_net_return=None, return_per_signal_cash_baseline=Decimal(0),
            max_adverse_bound=None, optimistic_execution_return_per_signal=Decimal(0), reason="wait_precommitted_cash_baseline")
        realized.append(outcome)
        decisions.append({**decision, "target_date": row["target_date"], "realized_outcome": outcome})
        paired.append({"signal_date": row["signal_date"], "outcomes": {
            "opening_price_reference": row["outcomes"]["opening_price_reference"], "frozen_utility_selector": outcome}})
    return {"schema": "limit-selector-validation-v1", "status": "research_only", "servable": False,
            "model": model, "out_of_sample": _summary(realized), "decisions": decisions,
            "decision_counts": dict(Counter(decision["decision"] for decision in decisions)),
            "paired_moving_block_intervals": paired_limit_intervals(paired),
            "holdout_status": "chronological_research_reused_period_not_untouched_final_holdout",
            "limitations": ["Empirical conditional scenario frequencies are not calibrated broker fill probabilities.",
                            "Utility uses whole-session adverse bounds and excludes funding and waiting opportunity cost.",
                            "The regime threshold, risk penalty and sample requirements are frozen research assumptions.",
                            "No PIT, price-limit, suspension or executable opening-cancellation validation; no production recommendations."]}


def validate_saved_selector_report(report, *, recompute=False):
    """Verify a frozen JSON artifact, optionally reproduce training and decisions."""
    validation = report["limit_selection"]
    if validation.get("schema") != "limit-selector-validation-v1" or validation.get("servable") is not False:
        raise ValueError("unsupported selector validation artifact")
    model = validation["model"]
    model_sha = validate_selector_integrity(model)
    result = {"model_sha256": model_sha, "artifact_integrity": True,
              "recomputed_model_verified": False, "replayed_decisions_verified": False,
              "status": "research_only", "servable": False, "production_predictions_enabled": False,
              "historical_availability": model["historical_availability"],
              "holdout_status": validation["holdout_status"]}
    if recompute:
        if "samples" not in report or "decisions" not in validation:
            raise ValueError("full samples and decisions are required for reproducibility validation")
        replayed = backtest_limit_selector(report, evaluation_cutoff=date.fromisoformat(model["evaluation_cutoff"]))
        if replayed["model"]["model_sha256"] != model_sha:
            raise ValueError("recomputed selector training evidence differs")
        if _digest(replayed) != _digest(validation):
            raise ValueError("replayed selector decisions or metrics differ")
        result.update(recomputed_model_verified=True, replayed_decisions_verified=True,
                      replayed_decision_count=len(replayed["decisions"]),
                      decision_counts=replayed["decision_counts"])
    return result
