from decimal import Decimal
import random


def aggregate_range_reports(symbol_reports):
    """Combine fixed-rule reports by sample/fill counts without averaging averages."""
    usable = [
        (symbol, report, report.get("out_of_sample", {}))
        for symbol, report in symbol_reports
        if report.get("out_of_sample", {}).get("count", 0) > 0
    ]
    total_count = sum(stats["count"] for _symbol, _report, stats in usable)
    touch_count = sum(stats["touch_count"] for _symbol, _report, stats in usable)
    fill_count = sum(stats["plausible_fill_count"] for _symbol, _report, stats in usable)
    returns = [
        (stats["plausible_fill_count"], stats["after_cost_mean_return"])
        for _symbol, _report, stats in usable
        if stats.get("after_cost_mean_return") is not None
    ]
    adverse = [
        (stats["plausible_fill_count"], stats["mean_max_adverse"])
        for _symbol, _report, stats in usable
        if stats.get("mean_max_adverse") is not None
    ]
    weighted_return = (
        sum((count * value for count, value in returns), Decimal(0)) / sum(count for count, _value in returns)
        if returns else None
    )
    weighted_adverse = (
        sum((count * value for count, value in adverse), Decimal(0)) / sum(count for count, _value in adverse)
        if adverse else None
    )
    return {
        "symbols_tested": len(symbol_reports),
        "symbols_with_oos_samples": len(usable),
        "symbols_with_30_or_more_oos_samples": sum(1 for _s, _r, stats in usable if stats["count"] >= 30),
        "oos_sample_count": total_count,
        "touched_count": touch_count,
        "touched_rate": Decimal(touch_count) / Decimal(total_count) if total_count else None,
        "plausible_fill_count": fill_count,
        "plausible_fill_rate_per_plan": Decimal(fill_count) / Decimal(total_count) if total_count else None,
        "plausible_fill_rate_if_touched": Decimal(fill_count) / Decimal(touch_count) if touch_count else None,
        "weighted_mean_net_return_on_plausible_fills": weighted_return,
        "weighted_mean_max_adverse_on_plausible_fills": weighted_adverse,
        "worst_max_adverse_on_plausible_fills": min(
            (stats["worst_max_adverse"] for _s, _r, stats in usable if stats.get("worst_max_adverse") is not None),
            default=None,
        ),
        "per_symbol": [
            {
                "symbol": symbol,
                "rules_version": report.get("rules_version"),
                "out_of_sample_period": report.get("out_of_sample_period"),
                "out_of_sample": stats,
                "validation_status": report.get("validation_status"),
            }
            for symbol, report, stats in usable
        ],
    }


def moving_block_range_intervals(samples, *, block_days=10, draws=500, seed=20261119):
    """Bootstrap daily sample clusters in moving blocks to retain serial dependence."""
    by_day = {}
    for sample in samples:
        by_day.setdefault(sample["signal_date"], []).append(sample["outcome"])
    days = sorted(by_day)
    if len(days) < max(20, block_days * 2):
        return None
    rng = random.Random(seed)
    results = {"touched_rate": [], "plausible_fill_rate": [], "mean_net_return": [], "mean_max_adverse": []}
    for _ in range(draws):
        selected = []
        while len(selected) < len(days):
            start = rng.randrange(max(1, len(days) - block_days + 1))
            selected.extend(days[start:start + block_days])
        outcomes = [outcome for day in selected[:len(days)] for outcome in by_day[day]]
        fills = [outcome for outcome in outcomes if outcome["plausible_fill"]]
        results["touched_rate"].append(sum(outcome["touched"] for outcome in outcomes) / len(outcomes))
        results["plausible_fill_rate"].append(len(fills) / len(outcomes))
        if fills:
            results["mean_net_return"].append(
                sum(float(outcome["after_cost_return"]) for outcome in fills) / len(fills)
            )
            results["mean_max_adverse"].append(
                sum(float(outcome["max_adverse"]) for outcome in fills) / len(fills)
            )
    intervals = {}
    for key, values in results.items():
        if not values:
            intervals[key] = None
            continue
        values.sort()
        intervals[key] = [
            values[int(0.025 * (len(values) - 1))],
            values[int(0.975 * (len(values) - 1))],
        ]
    return {"block_days": block_days, "draws": draws, "intervals_95": intervals}
