"""Research execution assumptions for one-session ordinary-stock buy limits.

Daily candles can demonstrate a touch, never an observed broker fill. The strict
path requires separately supplied market constraints; an explicit scenario path
can describe their absence without silently asserting tradability.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_FLOOR, localcontext

from market.services.trading_costs import CostProfile, compute_roundtrip_net_return


TAIPEI = timezone(timedelta(hours=8))
EXECUTION_VERSION = "daily-buy-limit-assumptions-v1"


def _aware(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("order and observation timestamps require timezone")
    return value.astimezone(TAIPEI)


def legal_price(price, trade_date, *, floor=False):
    # Shares the ordinary-stock schedule with the versioned cost interface.
    from market.services.trading_costs import ordinary_stock_tick

    if type(trade_date) is not date or not date(2025, 1, 1) <= trade_date <= date(2026, 12, 31):
        raise ValueError("trade date outside verified research tick-rule window")
    if not isinstance(price, Decimal) or not price.is_finite() or not 0 < price <= Decimal("1000000"):
        raise ValueError("price outside supported Decimal bounds")
    with localcontext() as context:
        context.prec = 34
        tick = ordinary_stock_tick(price)
        result = (price / tick).to_integral_value(rounding=ROUND_FLOOR) * tick if floor else price
        if result <= 0 or result % ordinary_stock_tick(result):
            raise ValueError("price is not a legal ordinary-stock tick")
        return result


@dataclass(frozen=True)
class BuyLimitPlan:
    exchange: str
    symbol: str
    order_created_at: datetime
    input_available_at: datetime
    eligible_start_at: datetime
    valid_until: datetime
    limit_price: Decimal
    shares: int
    unit: str
    cancel_below: Decimal | None = None

    def validate(self):
        created, available, start, end = map(_aware, (self.order_created_at, self.input_available_at,
                                                      self.eligible_start_at, self.valid_until))
        if self.exchange not in {"TWSE", "TPEX"} or not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("market and stock identity are required")
        if available > created or not created < start < end or created.date() >= start.date():
            raise ValueError("input, creation and next-session eligibility are not chronological")
        if start.date() != end.date() or start.time() < time(9) or end.time() > time(13, 30):
            raise ValueError("order must expire within one ordinary trading session")
        legal_price(self.limit_price, start.date())
        if self.cancel_below is not None and (legal_price(self.cancel_below, start.date()) > self.limit_price):
            raise ValueError("cancellation floor exceeds buy limit")
        if type(self.shares) is not int or not 1 <= self.shares <= 10_000_000:
            raise ValueError("invalid share count")
        if self.unit not in {"board", "odd"} or (self.unit == "board" and self.shares % 1000) or (self.unit == "odd" and self.shares > 999):
            raise ValueError("invalid order unit")


@dataclass(frozen=True)
class DailyExecutionBar:
    exchange: str
    symbol: str
    trade_date: date
    available_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_shares: int | None
    tradable: bool | None = None
    limit_down: Decimal | None = None
    limit_up: Decimal | None = None

    def validate(self):
        available = _aware(self.available_at)
        if available < datetime.combine(self.trade_date, time(13, 30), TAIPEI):
            raise ValueError("daily observation cannot be available before session completion")
        for price in (self.open, self.high, self.low, self.close):
            legal_price(price, self.trade_date)
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("inconsistent daily OHLC")
        if self.volume_shares is not None and (type(self.volume_shares) is not int or self.volume_shares < 0):
            raise ValueError("volume must be integer shares or unknown")
        if self.tradable is not None and type(self.tradable) is not bool:
            raise ValueError("tradability must be explicit bool or unknown")
        if (self.limit_down is None) != (self.limit_up is None):
            raise ValueError("daily price bounds require both limits")
        if self.limit_down is not None:
            legal_price(self.limit_down, self.trade_date)
            legal_price(self.limit_up, self.trade_date)
            if not self.limit_down <= self.low <= self.high <= self.limit_up:
                raise ValueError("daily OHLC contradicts declared price bounds")


def evaluate_daily_limit(plan, bar, *, as_of, allow_unverified_constraints=False):
    """Separate strict eligibility, optimistic touch and conservative proxy fills."""
    plan.validate()
    result = {"execution_version": EXECUTION_VERSION, "status": "unfilled", "touched": None,
              "actually_observed_fill": False, "estimated_fill_probability": None,
              "possible_fill_price": None, "conservative_fill_estimate": False,
              "optimistic_fill_price": None, "pessimistic_fill_price": None,
              "constraint_status": "unverified", "reason": "", "cancelled_at": None}
    if bar is None:
        return {**result, "status": "blocked_data", "reason": "missing_daily_bar"}
    bar.validate()
    if (plan.exchange, plan.symbol, _aware(plan.eligible_start_at).date()) != (bar.exchange, bar.symbol, bar.trade_date):
        raise ValueError("order and execution market, stock or session mismatch")
    if _aware(as_of) < _aware(bar.available_at):
        return {**result, "status": "blocked_data", "reason": "daily_bar_not_yet_available"}
    if (_aware(plan.eligible_start_at).time() != time(9)
            or _aware(plan.valid_until).time() != time(13, 30)):
        return {**result, "status": "blocked_data", "reason": "daily_OHLC_cannot_resolve_partial_session_order"}
    touched = bar.low <= plan.limit_price
    result["touched"] = touched
    if bar.tradable is False:
        return {**result, "status": "cancelled", "reason": "session_not_tradable"}
    if bar.volume_shares is None:
        return {**result, "status": "blocked_data", "reason": "volume_unknown"}
    if not bar.volume_shares:
        return {**result, "reason": "no_executed_volume", "cancelled_at": plan.valid_until.isoformat()}
    if plan.cancel_below is not None and bar.open < plan.cancel_below:
        return {**result, "status": "cancelled", "reason": "opening_gap_below_precommitted_floor"}
    if bar.limit_down is not None and not bar.limit_down <= plan.limit_price <= bar.limit_up:
        return {**result, "status": "cancelled", "reason": "order_outside_session_price_limits"}
    missing = bar.tradable is None or bar.limit_down is None
    result["constraint_status"] = "assumed_unverified" if missing else "supplied_not_independently_verified"
    if missing and not allow_unverified_constraints:
        return {**result, "status": "blocked_data", "reason": "tradability_or_price_limits_unknown"}
    if not touched:
        return {**result, "reason": "limit_not_touched", "cancelled_at": plan.valid_until.isoformat()}
    if bar.volume_shares < plan.shares:
        return {**result, "reason": "total_session_volume_below_order_size", "cancelled_at": plan.valid_until.isoformat()}
    result["optimistic_fill_price"] = min(bar.open, plan.limit_price)
    if bar.limit_down is not None and bar.low == bar.high and bar.low in (bar.limit_down, bar.limit_up):
        return {**result, "reason": "locked_limit_queue_unknown", "cancelled_at": plan.valid_until.isoformat()}
    if bar.low == plan.limit_price:
        return {**result, "reason": "exact_touch_queue_unknown", "cancelled_at": plan.valid_until.isoformat()}
    return {**result, "status": "fillable_under_assumption", "conservative_fill_estimate": True,
            "possible_fill_price": min(bar.open, plan.limit_price),
            "reason": "positive_volume_and_strict_trade_through_not_observed_broker_fill"}


def value_daily_limit(plan, bar, *, as_of, profile: CostProfile, allow_unverified_constraints=False):
    outcome = evaluate_daily_limit(plan, bar, as_of=as_of,
                                   allow_unverified_constraints=allow_unverified_constraints)
    optimistic = None if outcome["status"] == "blocked_data" else Decimal(0)
    if outcome["optimistic_fill_price"] is not None:
        optimistic_cost = compute_roundtrip_net_return(outcome["optimistic_fill_price"], bar.close, plan.shares,
            entry_date=bar.trade_date, exit_date=bar.trade_date, unit=plan.unit,
            buy_profile=profile, sell_profile=profile)
        if optimistic_cost["buy"]["execution_price"] <= plan.limit_price:
            optimistic = optimistic_cost["net_return"]
    outcome.update(optimistic_execution_return_per_signal=optimistic,
                   pessimistic_no_fill_return_per_signal=None if outcome["status"] == "blocked_data" else Decimal(0))
    if not outcome["conservative_fill_estimate"]:
        return {**outcome, "conditional_net_return": None, "return_per_signal_cash_baseline":
                None if outcome["status"] == "blocked_data" else Decimal(0), "max_adverse_bound": None}
    cost = compute_roundtrip_net_return(outcome["possible_fill_price"], bar.close, plan.shares,
        entry_date=bar.trade_date, exit_date=bar.trade_date, unit=plan.unit,
        buy_profile=profile, sell_profile=profile)
    # A buy limit cannot be made a more expensive market order by a cost proxy.
    if cost["buy"]["execution_price"] > plan.limit_price:
        return {**outcome, "status": "unfilled", "conservative_fill_estimate": False,
                "possible_fill_price": None, "reason": "slippage_scenario_would_violate_limit",
                "conditional_net_return": None, "return_per_signal_cash_baseline": Decimal(0),
                "max_adverse_bound": None}
    with localcontext() as context:
        context.prec = 34
        adverse = min(Decimal(0), bar.low / cost["buy"]["execution_price"] - Decimal(1))
    return {**outcome, "conditional_net_return": cost["net_return"],
            "return_per_signal_cash_baseline": cost["net_return"], "max_adverse_bound": adverse,
            "cost_profile_version": profile.version,
            "adverse_basis": "whole_session_low_is_conservative_bound_not_known_post_fill_path"}
