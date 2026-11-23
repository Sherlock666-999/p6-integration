"""Explainable next-session pullback zone and conservative daily-bar replay."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_FLOOR
from statistics import median

from market.services.trading_costs import (
    COST_ASSUMPTION_TEXT,
    COST_MODEL_VERSION,
    standard_rate_after_cost_return,
)


RULES_VERSION = "next-session-zone-v1"
ATR_PERIOD = 14
ZONE_ATR_FRACTION = Decimal("0.5")


@dataclass(frozen=True)
class DailyBar:
    trade_date: date
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None


def complete_bar(bar):
    values = (bar.open, bar.high, bar.low, bar.close)
    if any(value is None or not value.is_finite() or value <= 0 for value in values):
        return False
    return (bar.low <= min(bar.open, bar.close)
            and bar.high >= max(bar.open, bar.close)
            and bar.low <= bar.high)


def price_tick(price):
    if price < Decimal("10"):
        return Decimal("0.01")
    if price < Decimal("50"):
        return Decimal("0.05")
    if price < Decimal("100"):
        return Decimal("0.10")
    if price < Decimal("500"):
        return Decimal("0.50")
    if price < Decimal("1000"):
        return Decimal("1")
    return Decimal("5")


def _floor_legal_price(price):
    candidate = max(price_tick(price), price)
    for _ in range(3):
        tick = price_tick(candidate)
        candidate = (candidate / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
    return candidate


def true_range(current, previous_close):
    return max(current.high - current.low,
               abs(current.high - previous_close),
               abs(current.low - previous_close))


def calculate_zone(history):
    """Use 14 completed true ranges; zone is last close minus half ATR through close."""
    bars = list(history)
    if len(bars) < ATR_PERIOD + 1 or any(not complete_bar(row) for row in bars[-(ATR_PERIOD + 1):]):
        return None
    window = bars[-(ATR_PERIOD + 1):]
    ranges = [true_range(window[index], window[index - 1].close) for index in range(1, len(window))]
    atr = sum(ranges, Decimal(0)) / Decimal(ATR_PERIOD)
    upper = window[-1].close
    raw_lower = upper - ZONE_ATR_FRACTION * atr
    if raw_lower <= 0:
        return None
    lower = _floor_legal_price(raw_lower)
    if lower <= 0 or lower >= upper:
        return None
    return {
        "basis_date": window[-1].trade_date,
        "lower": lower,
        "upper": upper,
        "atr14": atr,
        "tick": price_tick(lower),
        "lookback": ATR_PERIOD,
    }


def evaluate_session(zone, bar):
    """Separate a price-range touch from a fill that daily OHLC supports conservatively."""
    if not complete_bar(bar):
        return {"touched": False, "plausible_fill": False, "reason": "下一交易日日 OHLC 不完整。"}
    lower, upper = zone["lower"], zone["upper"]
    touched = bar.low <= upper and bar.high >= lower
    if not touched:
        return {"touched": False, "plausible_fill": False, "reason": "當日高低價未進入區間。"}

    # The plan is canceled when the session opens below the whole zone. Daily bars
    # cannot prove a later re-entry path, so do not infer a fill from that candle.
    if bar.open < lower:
        return {
            "touched": True, "plausible_fill": False, "reason": "向下跳空開在區間下方；保守取消當日計畫，不推定日內曾回到區間。",
        }
    if lower <= bar.open <= upper:
        fill = bar.open
        fill_basis = "開盤落在區間內，以開盤價估算可成交。"
    elif bar.open > upper and bar.low <= upper:
        fill = upper
        fill_basis = "開盤高於區間、低點穿越上緣，以穿越上緣價估算；未假設更佳成交。"
    else:
        return {"touched": True, "plausible_fill": False, "reason": "雖觸及區間，但日線無法確認保守成交條件。"}

    close = bar.close
    after_cost_return = standard_rate_after_cost_return(fill, close)
    max_adverse = min(Decimal(0), bar.low / fill - Decimal(1))
    return {
        "touched": True,
        "plausible_fill": True,
        "fill_price": fill,
        "after_cost_return": after_cost_return,
        "cost_assumption": COST_ASSUMPTION_TEXT,
        "max_adverse": max_adverse,
        "reason": fill_basis,
    }


def _stats(samples):
    touched = sum(1 for sample in samples if sample["outcome"]["touched"])
    fills = [sample["outcome"] for sample in samples if sample["outcome"]["plausible_fill"]]
    returns = [row["after_cost_return"] for row in fills]
    adverse = [row["max_adverse"] for row in fills]
    n = len(samples)
    return {
        "count": n,
        "touch_count": touched,
        "touch_rate": Decimal(touched) / Decimal(n) if n else None,
        "plausible_fill_count": len(fills),
        "plausible_fill_rate": Decimal(len(fills)) / Decimal(n) if n else None,
        "after_cost_mean_return": sum(returns, Decimal(0)) / Decimal(len(returns)) if returns else None,
        "after_cost_median_return": Decimal(str(median(returns))) if returns else None,
        "mean_max_adverse": sum(adverse, Decimal(0)) / Decimal(len(adverse)) if adverse else None,
        "worst_max_adverse": min(adverse) if adverse else None,
    }


def build_range_samples(bars_by_date, official_sessions):
    """Create one-session pullback observations from prior completed daily bars."""
    sessions = sorted(set(official_sessions))
    samples, missing_future = [], 0
    for index in range(ATR_PERIOD + 1, len(sessions)):
        signal_date = sessions[index - 1]
        target_date = sessions[index]
        history_dates = sessions[index - (ATR_PERIOD + 1):index]
        history = [bars_by_date.get(value) for value in history_dates]
        if any(row is None for row in history):
            continue
        zone = calculate_zone(history)
        if zone is None:
            continue
        future = bars_by_date.get(target_date)
        if future is None:
            missing_future += 1
            continue
        outcome = evaluate_session(zone, future)
        samples.append({"signal_date": signal_date, "target_date": target_date, "zone": zone, "outcome": outcome})
    return samples, missing_future


def walk_forward_range_backtest(bars_by_date, official_sessions, *, train_fraction=Decimal("0.7"),
                                out_of_sample_start=None):
    """Fixed rule with chronological split; optional common date cut for multi-stock research."""
    samples, missing_future = build_range_samples(bars_by_date, official_sessions)
    if out_of_sample_start is None:
        split = int(len(samples) * train_fraction)
        train, test = samples[:split], samples[split:]
        split_method = "依每檔樣本時間排序，較早 70% 訓練、較晚 30% 樣本外；規則參數固定，未以測試段調參。"
    else:
        train = [sample for sample in samples if sample["target_date"] < out_of_sample_start]
        test = [sample for sample in samples if sample["signal_date"] >= out_of_sample_start]
        split_method = "各檔共用同一樣本外切點；訓練標籤需在切點前成熟，切點前未成熟列排除；固定規則不調參。"
    return {
        "rules_version": RULES_VERSION,
        "cost_model_version": COST_MODEL_VERSION,
        "split_method": split_method,
        "split_date": test[0]["signal_date"].isoformat() if test else None,
        "training": _stats(train),
        "out_of_sample": _stats(test),
        "training_period": _period(train),
        "out_of_sample_period": _period(test),
        "missing_next_session_bars": missing_future,
        "sample_count": len(samples),
        "validation_status": "研究中：樣本外少於 30 筆" if len(test) < 30 else "固定規則研究結果",
        "cost_assumption": COST_ASSUMPTION_TEXT,
    }

def _period(samples):
    if not samples:
        return None
    return {"from": samples[0]["signal_date"].isoformat(), "to": samples[-1]["signal_date"].isoformat()}
