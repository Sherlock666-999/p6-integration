"""Conditional 3/5-day outcomes for the existing five-minute reference price."""
from bisect import bisect_right
from decimal import Decimal

from market.services.probabilistic_core import legal_passive_price

VERSION="core-v2-5m-conditional-returns-v1"
MIN_DATES=20
HORIZONS=("3","5")


def ratio(limited, current):
    # Both sides use the same precision. Legal tick spacing is much wider.
    return round(float(Decimal(str(limited))/Decimal(str(current))),14)


def thresholds(config, reference, current, future_low, first_nonwinning):
    """Return monotone activation marks over raw price ratios.

    A price equal to the future low cannot penetrate. A price equal to
    first_nonwinning is a valid entry with nonpositive net return.
    """
    cap=legal_passive_price(config,current,current,reference)
    if cap is None or cap<=future_low:
        return None
    crossing=future_low+config.tick(future_low)
    loss_level=max(crossing,first_nonwinning) if first_nonwinning is not None else None
    return ratio(crossing,current),ratio(loss_level,current) if loss_level is not None and loss_level<=cap else None


def conditionals(slot_data, limit, current):
    if not slot_data or limit is None:
        return None
    raw=ratio(limit,current)
    output={}
    for h in HORIZONS:
        arrays=slot_data[h]
        count=bisect_right(arrays["dates"],raw)
        entries=bisect_right(arrays["entries"],raw)
        losses=bisect_right(arrays["nonwins"],raw)
        if losses>entries:
            raise ValueError("Invalid return curve")
        output[h]={"samples":count,"assumed_scenario_entries":entries,
                   "win_probability":(entries-losses)/entries if entries and count>=MIN_DATES else None}
    return output
