"""Generalized forecast distributions, detached from provider and storage."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_FLOOR, localcontext
from fractions import Fraction
from math import ceil, isfinite
from statistics import mean
from typing import Callable

from market.services.trading_costs import ordinary_stock_tick

SCHEMA = "market-probability-v1"
MAPPED_EVALUATION = "mapped-legal-ticks-v1"
MAPPED_CALIBRATION = "empirical-mapped-ticks-v1"
HORIZONS = (3, 5)


def matches_mapped_evaluation(metadata, replay):
    return (bool(metadata.get("model_sha256")) and replay.get("evaluation_version")==MAPPED_EVALUATION
            and all(metadata.get(key)==replay.get(key) for key in ("symbol","market","model_sha256")))


@dataclass(frozen=True)
class InstrumentConfig:
    symbol: str
    market: str
    tick: Callable[[Decimal], Decimal] = ordinary_stock_tick
    price_band: Callable[[Decimal], tuple[Decimal, Decimal]] | None = None


@dataclass(frozen=True)
class ObservationClock:
    event_at: datetime
    available_at: datetime
    fetched_at: datetime
    source: str
    revision: str

    def known_at(self, cutoff: datetime) -> bool:
        times = (self.event_at, self.available_at, self.fetched_at, cutoff)
        return (all(t.utcoffset() is not None for t in times) and bool(self.source and self.revision)
                and self.event_at <= self.available_at <= cutoff and self.fetched_at <= cutoff)


def is_future_minute(bar_start: datetime, cutoff: datetime) -> bool:
    """Provider bars are start-stamped; a bar crossing the cutoff is ineligible."""
    return bar_start.utcoffset() is not None and cutoff.utcoffset() is not None and bar_start >= cutoff


def empirical_quantiles(outcomes):
    values = sorted(float(x) for x in outcomes)
    if not values or not all(isfinite(x) for x in values):
        return None
    return {name: values[max(0, ceil(level*len(values))-1)]
            for name,level in (("p10",.1),("p50",.5),("p90",.9))}


def empirical_percentile(outcomes, fraction):
    if not 0 < fraction <= 1 or not outcomes:
        raise ValueError("Invalid empirical percentile")
    values=sorted(outcomes)
    return values[ceil(fraction*len(values))-1]


def return_summary(outcomes, *, min_samples=20):
    """Null is evidence unavailable. A genuine observed zero rate stays zero."""
    values=[float(value) for value in outcomes if value is not None and isfinite(value)]
    if len(values)<min_samples:
        return {"samples":len(values),"mean":None,"quantiles":None,"win_probability":None,
                "loss_probability":None,"downside":None,"cvar5":None}
    lower=sorted(values)[:max(1,ceil(.05*len(values)))]
    return {"samples":len(values),"mean":mean(values),"quantiles":empirical_quantiles(values),
            "win_probability":sum(x>0 for x in values)/len(values),
            "loss_probability":sum(x<0 for x in values)/len(values),
            "downside":mean(max(0,-x) for x in values),"cvar5":mean(lower)}


def opening_forecast(reference: Decimal, scenarios, *, min_samples=20):
    if not reference.is_finite() or reference<=0:
        raise ValueError("Invalid official reference")
    gaps=[r["gap"] for r in scenarios]
    dist=empirical_quantiles(gaps) if len(gaps)>=min_samples else None
    return {"reference":float(reference),"predicted_open":float(reference)*(1+dist["p50"]) if dist else None,
            "opening_gap_quantiles":dist,
            "opening_price_quantiles":{k:float(reference)*(1+v) for k,v in dist.items()} if dist else None,
            "opening_direction":{key:sum(test(x) for x in gaps)/len(gaps)
                                 for key,test in (("up",lambda x:x>0),("flat",lambda x:x==0),("down",lambda x:x<0))}
            if dist else None,
            "returns":{str(h):return_summary([r["returns"].get(str(h)) for r in scenarios],
                                             min_samples=min_samples) for h in HORIZONS},
            "samples":len(gaps),"evidence_status":"historical_estimate" if dist else "insufficient_data"}


def legal_passive_price(config: InstrumentConfig, raw: Decimal, current: Decimal, reference: Decimal):
    if config.price_band is None:
        return None
    lower,upper=config.price_band(reference)
    bound=min(raw,current,upper)
    step=config.tick(bound) if bound>0 else None
    if not step or step<=0:
        return None
    price=(bound/step).to_integral_value(rounding=ROUND_FLOOR)*step
    # At a band boundary use the resulting price's tick to verify legality.
    if price<lower or price<=0 or price%config.tick(price):
        return None
    return price


def intraday_band_block_reason(*, action_coverage, dated_bounds, legal_bounds):
    """Require evidence for both the reference and the applicable price band.

    A dated official band also carries its official reference price. Other band
    sources only establish the limits, so they are usable when the corporate
    action review independently confirms the reference calculation.
    """
    if dated_bounds:
        return None
    if action_coverage != "complete":
        return "盤中參考價的公司行動覆蓋不完整"
    if not legal_bounds:
        return "盤中缺少適用當日的官方合法價格範圍"
    return None


def exact_quote_quantile(current, scenarios, fraction):
    """Research only: rank actual low/current ratios; never round up a sub-tick."""
    q = Fraction(str(fraction))
    if not 0 < q <= 1 or not scenarios:
        raise ValueError("Invalid empirical percentile")
    ratios = []
    for row in scenarios:
        try:
            low, base = (Fraction(str(row[key])) for key in ("low", "current"))
        except (KeyError, ZeroDivisionError, ValueError) as exc:
            raise ValueError("Exact comparison requires original low/current prices") from exc
        if low <= 0 or base <= 0:
            raise ValueError("Non-positive historical price")
        ratios.append(low / base)
    rank = ceil(q * len(ratios)) - 1
    raw = Fraction(current) * sorted(ratios)[rank]
    with localcontext() as context:
        # The quotient may repeat. A lower-bound conversion cannot move a genuine
        # sub-tick up to the next boundary. Exact ticks remain exactly representable.
        context.prec = max(50, len(str(raw.numerator)) + len(str(raw.denominator)) + 4)
        context.rounding = ROUND_FLOOR
        return Decimal(raw.numerator) / Decimal(raw.denominator)


def intraday_forecast(config, current, reference, scenarios, returns_at_price, *,
                      target_touch=.65,min_samples=20,scenario_limit=None,exact_q65=False):
    """One row per date; price, strict penetration and returns share a cohort."""
    if not current.is_finite() or not reference.is_finite() or min(current,reference)<=0:
        raise ValueError("Invalid current or reference price")
    if len(scenarios)<min_samples:
        return {"reference_buy":None,"touch_probability":None,"strict_penetration_probability":None,
                "remaining_low_quantiles":None,"returns":None,"samples":len(scenarios),
                "evidence_status":"insufficient_data"}
    lows=[r["relative_low"] for r in scenarios]
    # Existing calibration and published quotes keep the original computation.
    if exact_q65:
        raw = exact_quote_quantile(current, scenarios, target_touch)
        with localcontext() as context:
            context.prec = max(50, len(raw.as_tuple().digits) + 16)
            context.rounding = ROUND_FLOOR
            price = legal_passive_price(config,raw,current,reference)
    else:
        price=legal_passive_price(config,current*Decimal(str(1+empirical_percentile(lows,target_touch))),current,reference)
    low_band={k:float(current)*(1+v) for k,v in empirical_quantiles(lows).items()}
    if price is None:
        return {"reference_buy":None,"touch_probability":None,"strict_penetration_probability":None,
                "remaining_low_quantiles":low_band,"returns":None,"samples":len(scenarios),
                "evidence_status":"legal_reference_unavailable"}
    threshold=price/current-1
    if scenario_limit is None:
        threshold=float(threshold)
        touched=[r for r in scenarios if r["relative_low"]<=threshold+1e-12]
        crossed=[r for r in scenarios if r["relative_low"]<threshold-1e-12]
    else:
        mapped=[(r,scenario_limit(r,threshold)) for r in scenarios]
        touched=[r for r,limit in mapped if limit is not None and Decimal(r["low"])<=limit]
        crossed=[r for r,limit in mapped if limit is not None and Decimal(r["low"])<limit]
    conditional={}
    for h in HORIZONS:
        values=[returns_at_price(r,threshold,h) for r in crossed]
        summary=return_summary(values,min_samples=min_samples)
        # Missing hold labels must not masquerade as observations of no profit.
        summary["joint_win_probability"]=(len(crossed)/len(scenarios)*summary["win_probability"]
            if summary["win_probability"] is not None and len(values)==summary["samples"] else None)
        conditional[str(h)]=summary
    return {"reference_buy":float(price),"touch_probability":len(touched)/len(scenarios),
            "strict_penetration_probability":len(crossed)/len(scenarios),
            "remaining_low_quantiles":low_band,"returns":conditional,"samples":len(scenarios),
            "evidence_status":"historical_estimate"}
