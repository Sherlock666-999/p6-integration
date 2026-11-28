"""Shared proportional-rate estimate for Taiwan ordinary-stock round trips.

This is deliberately an estimate: brokerage discounts, single-order minimums,
fee/tax rounding, spread, slippage, market impact, and account-specific day-trade
eligibility are not stored by this project and therefore cannot be modeled here.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, localcontext


BUY_COMMISSION_RATE = Decimal("0.001425")
SELL_COMMISSION_RATE = Decimal("0.001425")
SELL_STOCK_TAX_RATE = Decimal("0.003")
COST_MODEL_VERSION = "tw-stock-standard-rate-v1"
HISTORICAL_TWSE_TICK_VERSION = "twse-ordinary-bands-2021-20261120-reviewed-v1"
FORWARD_TWSE_TICK_VERSION = "twse-ordinary-bands-20261123-20261231-reviewed-v1"
# Maximum code-supported interval, not a review of future applicability.
# The entry renewal reader requires a separate private verified contract.
ENTRY_RENEWAL_TWSE_TICK_VERSION = "twse-ordinary-bands-entry-renewal-v1"
TICK_RULE_WINDOWS = {
    "tw-stock-bands-research-2025-2026-v1": (date(2025, 1, 1), date(2026, 12, 31)),
    HISTORICAL_TWSE_TICK_VERSION: (date(2021, 1, 1), date(2026, 11, 20)),
    FORWARD_TWSE_TICK_VERSION: (date(2026, 11, 23), date(2026, 12, 31)),
    ENTRY_RENEWAL_TWSE_TICK_VERSION: (date(2026, 12, 1), date(2027, 7, 4)),
}
COST_ASSUMPTION_TEXT = (
    "比例費用估算：買、賣手續費各按 0.1425%，賣出股票交易稅按 0.3%；"
    "未含券商折讓／單筆最低費、費用取整、價差與滑價，不能視為實際淨報酬。"
)


def standard_rate_after_cost_return(entry_price: Decimal, exit_price: Decimal) -> Decimal:
    """Return a proportional-rate estimate; it is not an account settlement quote."""
    if not isinstance(entry_price, Decimal) or not isinstance(exit_price, Decimal):
        raise TypeError("entry_price and exit_price must be Decimal values")
    if not entry_price.is_finite() or not exit_price.is_finite() or entry_price <= 0 or exit_price <= 0:
        raise ValueError("entry_price and exit_price must be finite and positive")
    buy_cost_per_share = entry_price * (Decimal(1) + BUY_COMMISSION_RATE)
    sell_net_per_share = exit_price * (
        Decimal(1) - SELL_COMMISSION_RATE - SELL_STOCK_TAX_RATE
    )
    return sell_net_per_share / buy_cost_per_share - Decimal(1)


@dataclass(frozen=True)
class CostProfile:
    """Explicit research assumptions, not a broker settlement or legal history."""

    version: str
    valid_from: date
    valid_through: date
    commission_rate: Decimal
    discount_tenths: Decimal
    minimum_fee: Decimal
    sell_tax_rate: Decimal
    slippage_bps: Decimal
    source_reference: str
    trade_type: str = "ordinary"
    tick_rule_version: str = "tw-stock-bands-research-2025-2026-v1"

    def __post_init__(self):
        if not self.version or not self.source_reference:
            raise ValueError("cost version and source_reference are required")
        if type(self.valid_from) is not date or type(self.valid_through) is not date or self.valid_from > self.valid_through:
            raise ValueError("invalid cost validity dates")
        limits = ((self.commission_rate, Decimal("0.1")), (self.discount_tenths, Decimal("10")),
                  (self.minimum_fee, Decimal("100000")), (self.sell_tax_rate, Decimal("0.1")),
                  (self.slippage_bps, Decimal("1000")))
        for value, ceiling in limits:
            if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= ceiling:
                raise ValueError("cost parameters must be finite bounded Decimal values")
        for value, places in ((self.commission_rate, 8), (self.discount_tenths, 2),
                              (self.sell_tax_rate, 8), (self.slippage_bps, 4)):
            with localcontext() as context:
                context.prec = 34
                if value != value.quantize(Decimal(1).scaleb(-places)):
                    raise ValueError("cost parameter exceeds supported decimal precision")
        if self.minimum_fee != self.minimum_fee.to_integral_value():
            raise ValueError("minimum_fee must be whole TWD")
        if self.trade_type not in ("ordinary", "day_trade_scenario"):
            raise ValueError("unsupported trade type")
        if self.tick_rule_version not in TICK_RULE_WINDOWS:
            raise ValueError("unsupported tick rule version")
        if self.tick_rule_version in {HISTORICAL_TWSE_TICK_VERSION,FORWARD_TWSE_TICK_VERSION,ENTRY_RENEWAL_TWSE_TICK_VERSION} and self.trade_type != 'ordinary':
            raise ValueError('Historical TWSE profile covers ordinary board-lot holdings only')


def ordinary_stock_tick(price: Decimal) -> Decimal:
    for ceiling, tick in (("10", "0.01"), ("50", "0.05"), ("100", "0.1"),
                          ("500", "0.5"), ("1000", "1")):
        if price < Decimal(ceiling):
            return Decimal(tick)
    return Decimal("5")


def validate_cost_date(trade_date, profile):
    """Check rule applicability independently of price/execution availability."""
    if type(trade_date) is not date or not profile.valid_from <= trade_date <= profile.valid_through:
        raise ValueError("trade date outside cost profile validity")
    verified_from, verified_through = TICK_RULE_WINDOWS[profile.tick_rule_version]
    if not verified_from <= trade_date <= verified_through:
        raise ValueError("trade date outside verified research tick-rule window")


def _validate_order(price, shares, unit, trade_date, profile):
    if not isinstance(price, Decimal) or not price.is_finite() or not 0 < price <= Decimal("1000000"):
        raise ValueError("price must be a positive Decimal within project bounds")
    if price % ordinary_stock_tick(price):
        raise ValueError("price is not a legal ordinary-stock tick")
    if type(shares) is not int or not 1 <= shares <= 10_000_000:
        raise ValueError("shares must be a positive integer within project bounds")
    if unit not in ("board", "odd") or (unit == "board" and shares % 1000) or (unit == "odd" and shares > 999):
        raise ValueError("invalid shares for trading unit")
    validate_cost_date(trade_date, profile)


def _cash(price, shares, *, trade_date, unit, profile, buy):
    with localcontext() as context:
        context.prec = 34
        _validate_order(price, shares, unit, trade_date, profile)
        adjusted = price * (Decimal(1) + (Decimal(1) if buy else Decimal(-1)) * profile.slippage_bps / Decimal(10000))
        # Adverse rounding is a cost scenario; it does not prove an executable fill.
        tick = ordinary_stock_tick(adjusted)
        execution = (adjusted // tick) * tick
        if buy and execution < adjusted:
            execution += tick
        if not 0 < execution <= Decimal("1000000"):
            raise ValueError("slippage price outside project bounds")
        amount = execution * shares
        fee = max(profile.minimum_fee, (amount * profile.commission_rate * profile.discount_tenths / Decimal(10)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        tax = Decimal(0) if buy else (amount * profile.sell_tax_rate).quantize(Decimal(1), rounding=ROUND_DOWN)
        cash = amount + fee if buy else amount - fee - tax
        return {"execution_price": execution, "amount": amount, "fee": fee, "tax": tax,
                "cash": cash, "profile_version": profile.version, "trade_date": trade_date.isoformat(),
                "unit": unit, "shares": shares, "slippage_bps": profile.slippage_bps,
                "tick_rule_version": profile.tick_rule_version}


def compute_buy_cash(price, shares, *, trade_date, unit, profile):
    return _cash(price, shares, trade_date=trade_date, unit=unit, profile=profile, buy=True)


def compute_sell_cash(price, shares, *, trade_date, unit, profile):
    return _cash(price, shares, trade_date=trade_date, unit=unit, profile=profile, buy=False)


def compute_roundtrip_net_return(entry_price, exit_price, shares, *, entry_date, exit_date,
                                 unit, buy_profile, sell_profile):
    if exit_date < entry_date:
        raise ValueError("exit precedes entry")
    if (buy_profile.trade_type == "day_trade_scenario" or sell_profile.trade_type == "day_trade_scenario") and entry_date != exit_date:
        raise ValueError("day-trade assumptions cannot be applied to overnight holdings")
    buy = compute_buy_cash(entry_price, shares, trade_date=entry_date, unit=unit, profile=buy_profile)
    sell = compute_sell_cash(exit_price, shares, trade_date=exit_date, unit=unit, profile=sell_profile)
    with localcontext() as context:
        context.prec = 34
        profit = sell["cash"] - buy["cash"]
        return {"buy": buy, "sell": sell, "net_profit": profit,
                "net_return": profit / buy["cash"], "research_only": True,
                "fill_status": "assumed_not_observed"}
