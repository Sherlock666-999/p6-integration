"""Settlement for actual opening observations and conservative assumed penetration."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from market.services.probabilistic_core import HORIZONS, is_future_minute


@dataclass(frozen=True)
class ObservedMinute:
    clock: object
    start_at: object
    low: Decimal
    volume: int


def full_minute_evidence(record, window, price, observed_at):
    """Separate diagnostics only. Never determine entry, returns, or legacy scores."""
    def evaluate(key, basis):
        result = dict(basis=basis, true_execution_observed=False, touched=None,
                      strict_penetration=None, status="clock_unavailable")
        try:
            cutoff = datetime.fromisoformat(record["data_cutoff"])
            generated = datetime.fromisoformat(record["generated_at"])
            boundary = datetime.fromisoformat(record[key])
            if any(t.utcoffset() is None for t in (cutoff, generated, boundary, observed_at)):
                return result
            if not cutoff <= generated <= boundary <= observed_at:
                return result
        except (KeyError, TypeError, ValueError, AttributeError):
            return result
        start = boundary.replace(second=0, microsecond=0)
        if start < boundary:
            start += timedelta(minutes=1)
        bars = [b for b in window if b.start_at >= start]
        result.update(boundary_at=boundary.isoformat(), eligible_from=start.isoformat(),
                      full_bars=len(bars))
        if not bars:
            result["status"] = "no_full_minute"
            return result
        if any(b.start_at.second or b.start_at.microsecond or
               b.clock.event_at != b.start_at + timedelta(minutes=1) for b in bars):
            result["status"] = "minute_shape_unverified"
            return result
        relevant = [b for b in bars if b.volume > 0]
        if not relevant:
            result["status"] = "no_positive_volume"
            return result
        low = min(b.low for b in relevant)
        first = min((b.start_at for b in relevant if b.low < price), default=None)
        result.update(status="observed", actual_remaining_low=float(low), touched=low <= price,
                      strict_penetration=first is not None,
                      first_penetration_bar_start=first.isoformat() if first else None)
        return result

    # The old ledger has generated_at only. A proxy must never be counted as a
    # registry publication observation, nor does the receipt prove a UI render.
    output = {"post_publication_full_minutes": evaluate(
        "registry_commit_observed_at", "registry_commit_observed_v1")}
    if output["post_publication_full_minutes"]["status"] == "clock_unavailable":
        output["post_generation_full_minutes"] = evaluate("generated_at", "generation_proxy_v1")
    return output


def settle_forecast(record, *, sessions, daily, future_minutes, verified_window, corporate_actions,
                    actions_complete, observed_at, net_return):
    """Caller supplies a reviewed exchange calendar and as-of-validated inputs."""
    import datetime as dt
    target=dt.date.fromisoformat(record["target_session"])
    if target not in sessions:
        return {}
    forecast=record.get("forecast") or {}
    kind=record["forecast_type"]
    result={}
    entry=None
    if kind=="opening":
        observed=daily.get(target)
        if observed is None:
            return {}
        entry=observed.open
        reference=forecast.get("reference")
        if reference and forecast.get("predicted_open") is not None:
            result["opening"]=dict(actual_open=float(entry),relative_gap=float(entry/Decimal(str(reference))-1),
                                   absolute_error=abs(float(entry)-forecast["predicted_open"]),
                                   interval_hit=forecast["opening_price_quantiles"]["p10"]<=float(entry)
                                   <=forecast["opening_price_quantiles"]["p90"])
    elif kind=="intraday":
        if not verified_window:
            return {}
        cutoff=dt.datetime.fromisoformat(record["data_cutoff"])
        window=[b for b in future_minutes if is_future_minute(b.start_at,cutoff)]
        if not window or any(not b.clock.known_at(observed_at) for b in window):
            return {}
        relevant=[b for b in window if b.volume>0]
        actual_low=float(min(b.low for b in relevant)) if relevant else None
        if forecast.get("reference_buy") is None:
            if forecast.get("remaining_low_quantiles") is None:
                return {}
            return {"touch":dict(actual_remaining_low=actual_low,price_only=True)}
        price=Decimal(str(forecast["reference_buy"]))
        touched=any(b.low<=price for b in relevant)
        first=min((b for b in relevant if b.low<price),key=lambda b:b.start_at,default=None)
        result["touch"]=dict(touched=touched,strict_penetration=first is not None,
                             actual_remaining_low=actual_low,
                             first_penetration_at=first.start_at.isoformat() if first else None,
                             true_execution_observed=False)
        result["touch"]["window_basis"]="data_cutoff_v1"
        result["touch"].update(full_minute_evidence(record, window, price, observed_at))
        if first is not None:
            entry=price
    if entry is None:
        return result
    start=sessions.index(target)
    for horizon in HORIZONS:
        span=sessions[start:start+horizon]
        if len(span)<horizon or span[-1] not in daily or not actions_complete(target,span[-1]):
            continue
        cash=Decimal(0)
        invalid=False
        for action in corporate_actions:
            if not target<action.effective_date<=span[-1]:
                continue
            if action.kind=="cash_dividend":
                cash+=action.cash_per_old_share
            elif action.kind!="issuer_share_count_change":
                invalid=True
        if invalid:
            continue
        try:
            out=net_return(entry,daily[span[-1]].close,target,span[-1],cash)
        except ValueError:
            # An unsupported cost basis invalidates only this return horizon.
            continue
        result[str(horizon)]=dict(entry_session=target.isoformat(),exit_session=span[-1].isoformat(),
                                 assumed_entry=float(entry),official_exit=float(daily[span[-1]].close),
                                 dividend_per_share=float(cash),net_return=float(out),win=out>0,
                                 true_execution_observed=False)
    return result
