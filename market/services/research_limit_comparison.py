"""Fixed, predeclared daily-limit comparisons on a shared chronological cut."""

from collections import Counter
from datetime import datetime, time
from decimal import Decimal, ROUND_FLOOR, localcontext
import random

from market.services.next_day_range_model import DailyBar, calculate_zone, complete_bar, evaluate_session
from market.services.research_limit_orders import (
    TAIPEI, BuyLimitPlan, DailyExecutionBar, legal_price, value_daily_limit,
)
from market.services.trading_costs import compute_roundtrip_net_return


COMPARISON_VERSION = "daily-limit-comparison-v1"
QUANTILE = Decimal("0.25")
MINIMUM_QUANTILE_TRAINING = 30


def fit_low_quantile(bars, sessions, cutoff):
    """Fit only next-session-low labels strictly before the common OOS cut."""
    values = []
    last_label = None
    for previous, current in zip(sessions, sessions[1:]):
        if current >= cutoff:
            break
        before, after = bars.get(previous), bars.get(current)
        if before is None or after is None or not complete_bar(before) or not complete_bar(after):
            continue
        if type(after.volume_shares) is not int or after.volume_shares <= 0:
            continue
        with localcontext() as context:
            context.prec = 34
            values.append(after.low / before.close - Decimal(1))
        last_label = current
    values.sort()
    if len(values) < MINIMUM_QUANTILE_TRAINING:
        return None
    index = int((Decimal(len(values) - 1) * QUANTILE).to_integral_value(rounding=ROUND_FLOOR))
    return {"quantile": QUANTILE, "low_return_quantile": values[index], "training_count": len(values),
            "last_training_label": last_label.isoformat(), "method": "fixed_training_empirical_lower_order_statistic"}


def create_candidates(history, *, exchange, symbol, target_date, quantile_fit, shares):
    """No target OHLC input is accepted while building orders."""
    if not history or any(row.trade_date >= target_date for row in history) or any(
        first.trade_date >= second.trade_date for first, second in zip(history, history[1:])
    ):
        raise ValueError("candidate history must be chronological and precede target session")
    zone = calculate_zone(history)
    if zone is None or quantile_fit is None:
        return None
    signal = history[-1]
    signal_at = datetime.combine(signal.trade_date, time(20), TAIPEI)
    common = dict(exchange=exchange, symbol=symbol, order_created_at=signal_at,
                  input_available_at=signal_at, eligible_start_at=datetime.combine(target_date, time(9), TAIPEI),
                  valid_until=datetime.combine(target_date, time(13, 30), TAIPEI), shares=shares, unit="board")
    with localcontext() as context:
        context.prec = 34
        candidates = {
            "atr14_zone_upper": BuyLimitPlan(**common, limit_price=legal_price(zone["upper"], target_date), cancel_below=zone["lower"]),
            "fixed_discount_0_5_percent": BuyLimitPlan(**common, limit_price=legal_price(signal.close * Decimal("0.995"), target_date, floor=True)),
            "training_low_quantile_25": BuyLimitPlan(**common, limit_price=legal_price(signal.close * (Decimal(1) + quantile_fit["low_return_quantile"]), target_date, floor=True)),
        }
    for plan in candidates.values():
        plan.validate()
    return candidates


def _summary(rows):
    valid = [row for row in rows if row["return_per_signal_cash_baseline"] is not None]
    fills = [row for row in valid if row.get("conservative_fill_estimate")]
    with localcontext() as context:
        context.prec = 34
        def average(values):
            normalized = []
            for value in values:
                if isinstance(value, (float, bool)):
                    raise ValueError("summary monetary values require Decimal or decimal text")
                decimal = value if isinstance(value, Decimal) else Decimal(value)
                if not decimal.is_finite():
                    raise ValueError("summary monetary values must be finite")
                normalized.append(decimal)
            return sum(normalized, Decimal(0)) / Decimal(len(normalized)) if normalized else None
        optimistic = [row.get("optimistic_execution_return_per_signal") for row in rows]
        return {"signals": len(rows), "valued_signals": len(valid), "blocked_data": len(rows) - len(valid),
                "touch_count": sum(row.get("touched") is True for row in rows),
                "assumed_fill_count": len(fills), "actually_observed_fills": 0,
                "mean_net_return_per_signal": average([row["return_per_signal_cash_baseline"] for row in valid]) if len(valid) == len(rows) else None,
                "mean_net_return_on_valued_subset": average([row["return_per_signal_cash_baseline"] for row in valid]),
                "mean_optimistic_execution_return_per_signal": average(optimistic) if all(value is not None for value in optimistic) else None,
                "pessimistic_no_fill_cash_return": Decimal(0) if len(valid) == len(rows) and rows else None,
                "mean_net_return_if_assumed_filled": average([row["conditional_net_return"] for row in fills]),
                "mean_max_adverse_bound_if_assumed_filled": average([row["max_adverse_bound"] for row in fills]),
                "no_fill_fraction_on_valued_signals": Decimal(len(valid) - len(fills)) / len(valid) if valid else None,
                "reason_counts": dict(Counter(row["reason"] for row in rows))}


def paired_limit_intervals(rows, *, block_days=10, draws=500, seed=20261120):
    """Resample shared signal dates, retaining cross-stock and strategy pairing."""
    if not rows:
        return None
    strategies = tuple(rows[0]["outcomes"])
    by_day = {}
    for row in rows:
        if tuple(row["outcomes"]) != strategies or any(
            outcome["return_per_signal_cash_baseline"] is None for outcome in row["outcomes"].values()
        ):
            return None
        aggregate = by_day.setdefault(row["signal_date"], {"count": 0, **dict.fromkeys(strategies, 0.0)})
        aggregate["count"] += 1
        for name, outcome in row["outcomes"].items():
            aggregate[name] += float(outcome["return_per_signal_cash_baseline"])
    days = sorted(by_day)
    if type(block_days) is not int or block_days < 1 or type(draws) is not int or draws < 20:
        raise ValueError("invalid paired bootstrap settings")
    if len(days) < max(20, block_days * 2):
        return None
    rng = random.Random(seed)
    simulated = {name: [] for name in strategies}
    differences = {name: [] for name in strategies if name != "opening_price_reference"}
    for _ in range(draws):
        selected = []
        while len(selected) < len(days):
            start = rng.randrange(len(days) - block_days + 1)
            selected.extend(days[start:start + block_days])
        selected = selected[:len(days)]
        denominator = sum(by_day[day]["count"] for day in selected)
        means = {name: sum(by_day[day][name] for day in selected) / denominator for name in strategies}
        for name, value in means.items():
            simulated[name].append(value)
        for name in differences:
            differences[name].append(means[name] - means["opening_price_reference"])
    def interval(values):
        ordered = sorted(values)
        return [ordered[int(Decimal("0.025") * (len(ordered) - 1))], ordered[int(Decimal("0.975") * (len(ordered) - 1))]]
    return {"method": "paired_moving_signal_date_blocks", "block_days": block_days, "draws": draws, "seed": seed,
            "mean_per_signal_95": {name: interval(values) for name, values in simulated.items()},
            "paired_delta_vs_opening_95": {name: interval(values) for name, values in differences.items()},
            "limitations": "Conditional on this unadjusted selected dataset and execution assumptions; not predictive calibration."}


def compare_limit_strategies(bars_by_symbol, sessions, *, cutoff, profile, allow_unverified_constraints=False):
    """Compare all candidates on one common sample; no post-test selection."""
    sessions = sorted(set(sessions))
    output = {name: [] for name in ("opening_price_reference", "legacy_atr_daily_proxy", "atr14_zone_upper", "fixed_discount_0_5_percent", "training_low_quantile_25")}
    rows = []
    fits = {}
    excluded = []
    pinball = []
    quantile_covered = 0
    for identity, source_bars in sorted(bars_by_symbol.items()):
        exchange, symbol = identity.split(":", 1)
        if any(row.symbol != identity for row in source_bars):
            raise ValueError("daily series contains another stock")
        bars = {row.trade_date: row for row in source_bars}
        if len(bars) != len(source_bars):
            raise ValueError("duplicate daily rows require explicit version selection")
        fit = fit_low_quantile(bars, sessions, cutoff)
        fits[identity] = fit
        if fit is None:
            excluded.append({"symbol": identity, "reason": "fewer_than_30_training_labels"})
            continue
        for index in range(15, len(sessions)):
            signal_date, target_date = sessions[index - 1], sessions[index]
            if signal_date < cutoff:
                continue
            history = [bars.get(day) for day in sessions[index - 15:index]]
            target = bars.get(target_date)
            if target is None or any(row is None for row in history):
                excluded.append({"symbol": identity, "signal_date": signal_date.isoformat(), "reason": "missing_common_price_window"})
                continue
            history = [DailyBar(row.trade_date, row.open, row.high, row.low, row.close) for row in history]
            try:
                plans = create_candidates(history, exchange=exchange, symbol=symbol, target_date=target_date,
                                          quantile_fit=fit, shares=1000)
                if plans is None:
                    raise ValueError("invalid ATR history")
                observation = DailyExecutionBar(exchange, symbol, target_date,
                    datetime.combine(target_date, time(20), TAIPEI), target.open, target.high, target.low,
                    target.close, target.volume_shares)
                outcomes = {name: value_daily_limit(plan, observation, as_of=observation.available_at, profile=profile,
                                                    allow_unverified_constraints=allow_unverified_constraints)
                            for name, plan in plans.items()}
                # The opening reference uses exactly the same constraints and order size;
                # its realized open is a benchmark execution assumption, not an input signal.
                if not allow_unverified_constraints or target.volume_shares is None:
                    opening = dict(status="blocked_data", conservative_fill_estimate=False, touched=None,
                        conditional_net_return=None, return_per_signal_cash_baseline=None, max_adverse_bound=None,
                        reason="opening_reference_constraints_or_volume_unknown")
                elif target.volume_shares is not None and target.volume_shares >= 1000:
                    cost = compute_roundtrip_net_return(target.open, target.close, 1000,
                        entry_date=target_date, exit_date=target_date, unit="board", buy_profile=profile, sell_profile=profile)
                    with localcontext() as context:
                        context.prec = 34
                        adverse = min(Decimal(0), target.low / cost["buy"]["execution_price"] - Decimal(1))
                    opening = dict(status="fillable_under_assumption", conservative_fill_estimate=True,
                        touched=True, conditional_net_return=cost["net_return"],
                        return_per_signal_cash_baseline=cost["net_return"], max_adverse_bound=adverse,
                        optimistic_execution_return_per_signal=cost["net_return"],
                        reason="opening_auction_assumed_not_observed")
                else:
                    opening = dict(status="unfilled", conservative_fill_estimate=False, touched=False,
                        conditional_net_return=None, return_per_signal_cash_baseline=Decimal(0), max_adverse_bound=None,
                        optimistic_execution_return_per_signal=Decimal(0),
                        reason="opening_reference_insufficient_volume")
                outcomes["opening_price_reference"] = opening
                # Retain the original v1 touch/fill policy as an explicit comparator,
                # revalued with the identical cost profile and common observations.
                if not allow_unverified_constraints or target.volume_shares is None:
                    legacy = dict(status="blocked_data", conservative_fill_estimate=False, touched=None,
                        conditional_net_return=None, return_per_signal_cash_baseline=None, max_adverse_bound=None,
                        reason="legacy_reference_constraints_or_volume_unknown")
                else:
                    zone = calculate_zone(history)
                    old = evaluate_session(zone, DailyBar(target_date, target.open, target.high, target.low, target.close))
                    legacy = dict(status="unfilled", conservative_fill_estimate=False, touched=old["touched"],
                        conditional_net_return=None, return_per_signal_cash_baseline=Decimal(0), max_adverse_bound=None,
                        optimistic_execution_return_per_signal=Decimal(0), reason="legacy_no_assumed_fill")
                    if old["plausible_fill"] and target.volume_shares >= 1000:
                        legacy_cost = compute_roundtrip_net_return(old["fill_price"], target.close, 1000,
                            entry_date=target_date, exit_date=target_date, unit="board", buy_profile=profile, sell_profile=profile)
                        if legacy_cost["buy"]["execution_price"] <= zone["upper"]:
                            legacy.update(status="fillable_under_assumption", conservative_fill_estimate=True,
                                conditional_net_return=legacy_cost["net_return"],
                                return_per_signal_cash_baseline=legacy_cost["net_return"],
                                optimistic_execution_return_per_signal=legacy_cost["net_return"],
                                max_adverse_bound=old["max_adverse"], reason="legacy_v1_daily_proxy_not_observed",
                                legacy_original_proportional_return=old["after_cost_return"])
                outcomes["legacy_atr_daily_proxy"] = legacy
                with localcontext() as context:
                    context.prec = 34
                    actual_low_return = target.low / history[-1].close - Decimal(1)
                    error = actual_low_return - fit["low_return_quantile"]
                    pinball.append(max(QUANTILE * error, (QUANTILE - Decimal(1)) * error))
                    quantile_covered += actual_low_return <= fit["low_return_quantile"]
            except (ValueError, ArithmeticError) as error:
                excluded.append({"symbol": identity, "signal_date": signal_date.isoformat(), "reason": str(error)})
                continue
            for name, outcome in outcomes.items():
                output[name].append(outcome)
            with localcontext() as context:
                context.prec = 34
                atr_plan = plans["atr14_zone_upper"]
                signal_features = {"zone_width_fraction": (atr_plan.limit_price - atr_plan.cancel_below) / atr_plan.limit_price}
            rows.append({"symbol": identity, "signal_date": signal_date.isoformat(), "target_date": target_date.isoformat(),
                         "signal_features": signal_features,
                         "candidates": {name: {"limit_price": plan.limit_price, "cancel_below": plan.cancel_below,
                                                "order_created_at": plan.order_created_at.isoformat(),
                                                "eligible_start_at": plan.eligible_start_at.isoformat(),
                                                "valid_until": plan.valid_until.isoformat(),
                                                "estimated_fill_probability": None,
                                                "no_fill_probability": None} for name, plan in plans.items()},
                         "outcomes": outcomes})
    with localcontext() as context:
        context.prec = 34
        mean_loss = sum(pinball, Decimal(0)) / len(pinball) if pinball else None
        coverage = Decimal(quantile_covered) / len(pinball) if pinball else None
    return {"comparison_version": COMPARISON_VERSION, "status": "research_only", "servable": False,
            "cutoff": cutoff.isoformat(), "common_signals": len(rows), "cost_profile_version": profile.version,
            "constraints": "explicit_unverified_scenario" if allow_unverified_constraints else "strict_unknown_constraints_blocked",
            "historical_availability": "unverified_replay_assumed_20_00_not_observed_availability",
            "calendar": "supplied_sessions_not_independently_verified", "series_adjusted": False,
            "quantile_fits": fits, "quantile_oos_pinball_loss": mean_loss, "quantile_oos_coverage": coverage,
            "strategies": {name: _summary(values) for name, values in output.items()},
            "excluded": excluded, "samples": rows, "paired_moving_block_intervals": paired_limit_intervals(rows),
            "limitations": ["No official session limit, suspension or historical first-availability records in this input.",
                            "Daily volume is not volume available at the order price; partial fills cannot be established.",
                            "No intraday path or broker fills; whole-session lows provide adverse bounds only.",
                            "ATR gap cancellation is a conditional opening scenario; no executable auction cancellation is established.",
                            "The quantile is a fixed unconditional training baseline, not optimized limit selection.",
                            "Unfilled signals use zero cash return; this is not a funded portfolio backtest."]}
