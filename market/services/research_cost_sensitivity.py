"""Paired execution-cost scenarios; never retrains models or changes old labels."""

from decimal import Decimal, localcontext

from market.services.trading_costs import compute_roundtrip_net_return, standard_rate_after_cost_return


def compare_cost_scenarios(trades, profiles):
    if not profiles or len({profile.version for profile in profiles}) != len(profiles):
        raise ValueError("distinct explicit cost profiles are required")
    results = {profile.version: [] for profile in profiles}
    baseline = []
    rejected = []
    identities = set()
    for trade in trades:
        identity = (trade["symbol"], trade["entry_date"], trade["exit_date"])
        if identity in identities:
            raise ValueError("duplicate execution identity")
        identities.add(identity)
        paired = {}
        try:
            for profile in profiles:
                paired[profile.version] = compute_roundtrip_net_return(
                    trade["entry_price"], trade["exit_price"], trade["shares"],
                    entry_date=trade["entry_date"], exit_date=trade["exit_date"], unit=trade["unit"],
                    buy_profile=profile, sell_profile=profile,
                )["net_return"]
        except ValueError as error:
            rejected.append({"symbol": trade["symbol"], "entry_date": trade["entry_date"].isoformat(),
                             "exit_date": trade["exit_date"].isoformat(), "reason": str(error)})
            continue
        for version, value in paired.items():
            results[version].append(value)
        baseline.append(standard_rate_after_cost_return(trade["entry_price"], trade["exit_price"]))
    with localcontext() as context:
        context.prec = 34
        def summary(values):
            return {"count": len(values), "mean_net_return": str(sum(values, Decimal(0)) / len(values)) if values else None,
                    "positive_count": sum(value > 0 for value in values)}
        return {"status": "research_only", "servable": False, "mode": "paired_cost_sensitivity_not_model_validation",
                "fill_status": "assumed_not_observed", "accepted": len(baseline), "rejected": rejected,
                "legacy_proportional_baseline": summary(baseline),
                "scenarios": {version: summary(values) for version, values in results.items()},
                "limitations": ["Overlapping observations are not independent trades.",
                                "No capacity, queue, spread or market-impact model; slippage is an explicit proxy.",
                                "Historical broker and tax eligibility are unverified scenario assumptions."]}
