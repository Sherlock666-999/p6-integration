"""Small, interpretable minute-bar entry rule and chronological validation."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal
from statistics import median
from zoneinfo import ZoneInfo

from market.services.trading_costs import (
    COST_ASSUMPTION_TEXT,
    COST_MODEL_VERSION,
    standard_rate_after_cost_return,
)


RULES_VERSION = "minute-entry-v2"
TAIPEI = ZoneInfo("Asia/Taipei")
RATINGS = {
    1: "極度不推薦", 2: "不推薦", 3: "普通", 4: "推薦", 5: "極度推薦",
}


@dataclass(frozen=True)
class MinuteBar:
    started_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_lots: int

    @property
    def completed_at(self):
        return self.started_at + timedelta(minutes=1)


def _session_date(bars):
    if not bars or any(
        bar.started_at.tzinfo is None or bar.started_at.utcoffset() is None
        for bar in bars
    ):
        return None
    dates = {bar.started_at.astimezone(TAIPEI).date() for bar in bars}
    return next(iter(dates)) if len(dates) == 1 else None


def minute_bar_completed_by(started_at, fetched_at):
    """A one-minute candle is usable only after its interval ends and it arrives."""
    if (
        started_at.tzinfo is None or started_at.utcoffset() is None
        or fetched_at.tzinfo is None or fetched_at.utcoffset() is None
    ):
        return False
    return started_at + timedelta(minutes=1) <= fetched_at


def classify_completed_bars(current_bars, prior_sessions):
    """Classify one Taipei session using traded bars and earlier sessions only."""
    bars = sorted((bar for bar in current_bars if bar.volume_lots > 0), key=lambda bar: bar.started_at)
    sessions = [
        sorted((bar for bar in items if bar.volume_lots > 0), key=lambda bar: bar.started_at)
        for items in prior_sessions
    ]
    sessions = [items for items in sessions if items]
    current_date = _session_date(bars)
    history_dates = [_session_date(items) for items in sessions]
    if (
        current_date is None
        or any(day is None or day >= current_date for day in history_dates)
        or len(set(history_dates)) != len(history_dates)
    ):
        return {"available": False, "missing": ["每組分鐘K須為單一台北交易日，歷史日須早於評估日"]}
    sessions = sessions[-20:]
    if len(bars) < 20 or len(sessions) < 10:
        return {"available": False, "missing": [
            *(["至少20根已收完分鐘K"] if len(bars) < 20 else []),
            *(["至少10個可比較歷史交易日"] if len(sessions) < 10 else []),
        ]}

    latest = bars[-1]
    latest_local = latest.started_at.astimezone(TAIPEI)
    cutoff = latest_local.timetz().replace(tzinfo=None)
    comparable = []
    for session in sessions:
        same_time = [bar for bar in session if bar.started_at.astimezone(TAIPEI).time().replace(tzinfo=None) == cutoff]
        elapsed = [bar for bar in session if bar.started_at.astimezone(TAIPEI).time().replace(tzinfo=None) <= cutoff]
        if elapsed:
            comparable.append((sum(bar.volume_lots for bar in elapsed), same_time[0].volume_lots if same_time else None))
    if len(comparable) < 10:
        return {"available": False, "missing": ["至少10個同時段有效歷史交易日"]}

    baseline_cumulative = median(value for value, _minute in comparable)
    cumulative = sum(bar.volume_lots for bar in bars)
    volume_ratio = Decimal(cumulative) / Decimal(baseline_cumulative) if baseline_cumulative else None
    minute_volumes = [minute for _value, minute in comparable if minute is not None]
    minute_baseline = median(minute_volumes) if len(minute_volumes) >= 10 else None
    minute_ratio = Decimal(latest.volume_lots) / Decimal(minute_baseline) if minute_baseline else None

    day_return = latest.close / bars[0].open - Decimal(1)
    trend_anchor = bars[-20].close
    short_trend = latest.close / trend_anchor - Decimal(1) if trend_anchor else Decimal(0)
    traded_volume = cumulative
    vwap = (
        sum(((bar.open + bar.high + bar.low + bar.close) / Decimal(4)) * bar.volume_lots for bar in bars)
        / Decimal(traded_volume)
    ) if traded_volume else latest.close
    recent = bars[-21:-1]
    prior_low = min((bar.low for bar in recent), default=latest.low)
    last_three = bars[-3:]
    selling = (
        latest.close < latest.open
        and len(last_three) == 3
        and last_three[-1].close < last_three[-2].close < last_three[-3].close
    )
    breakdown = latest.close < prior_low
    continuation_risk = "高" if breakdown and selling and minute_ratio is not None and minute_ratio >= Decimal("1.5") else "一般"

    score = 3
    if day_return >= Decimal("0.01"):
        score += 1
    elif day_return <= Decimal("-0.01"):
        score -= 1
    if short_trend >= Decimal("0.005") and latest.close >= vwap:
        score += 1
    elif short_trend <= Decimal("-0.005") and latest.close < vwap:
        score -= 1
    score = max(1, min(5, score))
    if continuation_risk == "高":
        score = min(score, 2)

    reasons = [
        f"當日相對首根完成K變動 {day_return * 100:.2f}%；近20根變動 {short_trend * 100:.2f}%。",
        f"同時段累計量比 {volume_ratio:.2f} 倍；收盤相對分鐘VWAP {'在上方' if latest.close >= vwap else '在下方'}。" if volume_ratio is not None
        else "歷史同時段成交量為零或不足，無法計算量比。",
    ]
    if continuation_risk == "高":
        reasons.append(
            f"續跌風險高：收盤跌破此前20根最低價 {prior_low}，末根量為歷史同分鐘中位數的 {minute_ratio:.2f} 倍，且近三根收盤連跌；評級已降至不推薦。"
        )
    else:
        reasons.append("最近20根未同時出現放量破低及連續收低；若後續放量破低，原判斷失效並須降級。")

    return {
        "available": True,
        "rating_code": score,
        "rating": RATINGS[score],
        "continuation_risk": continuation_risk,
        "data_as_of": latest.completed_at,
        "day_return": day_return,
        "short_trend": short_trend,
        "volume_ratio": volume_ratio,
        "minute_volume_ratio": minute_ratio,
        "vwap": vwap,
        "breakdown": breakdown,
        "reasons": reasons,
        "invalidation": "已收完K放量跌破近20根低點且近三根連續收低時，將評級上限降至不推薦。",
    }


def walk_forward_backtest(sessions, *, signal_time=time(10, 30), horizon_bars=30, minimum_level_samples=30):
    """Split single-symbol sessions by time and trade only after the signal boundary."""
    ordered = []
    seen_dates = set()
    for raw_day in sessions:
        if not raw_day:
            continue
        day = sorted(raw_day, key=lambda bar: bar.started_at)
        session_date = _session_date(day)
        if session_date is None:
            raise ValueError("Each backtest session must contain timezone-aware bars from one Taipei date")
        if session_date in seen_dates:
            raise ValueError("A backtest may contain at most one session per Taipei date")
        seen_dates.add(session_date)
        traded = [bar for bar in day if bar.volume_lots > 0]
        if traded:
            ordered.append(traded)
    ordered.sort(key=lambda day: _session_date(day))
    samples = []
    for index in range(10, len(ordered)):
        day = ordered[index]
        signal_at = datetime.combine(_session_date(day), signal_time, tzinfo=TAIPEI)
        partial = [
            bar for bar in day
            if bar.volume_lots > 0 and bar.completed_at.astimezone(TAIPEI) <= signal_at
        ]
        if len(partial) < 20:
            continue
        start = _session_date(day)
        prior = ordered[max(0, index - 20):index]
        signal = classify_completed_bars(partial, prior)
        if not signal.get("available"):
            continue
        future = [bar for bar in day if bar.started_at > signal_at and bar.volume_lots > 0]
        if len(future) < horizon_bars:
            continue
        period = future[:horizon_bars]
        entry = period[0].open
        if entry <= 0:
            continue
        gross_return = period[-1].close / entry - Decimal(1)
        estimated_after_cost_return = standard_rate_after_cost_return(entry, period[-1].close)
        adverse = min(bar.low for bar in period) / entry - Decimal(1)
        samples.append({
            "date": start.isoformat(), "rating": signal["rating"],
            "signal_at": signal_at.isoformat(),
            "information_cutoff": signal["data_as_of"].isoformat(),
            "entry_at": period[0].started_at.isoformat(),
            "entry_price": entry,
            "gross_return": gross_return,
            "return": estimated_after_cost_return,
            "adverse": adverse,
            "cost_model_complete": False,
        })

    split = int(len(samples) * 0.7)
    if samples and split == 0:
        split = 1
    train, test = samples[:split], samples[split:]
    levels = {}
    for rating in RATINGS.values():
        training = [item for item in train if item["rating"] == rating]
        testing = [item for item in test if item["rating"] == rating]
        levels[rating] = {
            "training": _stats(training), "out_of_sample": _stats(testing),
            "confidence": _confidence(training, testing, minimum_level_samples),
        }
    return {
        "rules_version": RULES_VERSION,
        "cost_model_version": COST_MODEL_VERSION,
        "cost_assumption": COST_ASSUMPTION_TEXT,
        "cost_model_complete": False,
        "point_in_time_status": "分鐘K未保存逐根實際到站時間；本歷史結果是重播，不能當成已證明無前視偏誤的樣本外績效。",
        "return_basis": "mean_return 為比例費用估算後報酬；不含券商最低費／折讓、費用取整、價差或滑價。",
        "sample_count": len(samples),
        "training_count": len(train),
        "out_of_sample_count": len(test),
        "training_period": _period(train),
        "out_of_sample_period": _period(test),
        "signal_time": signal_time.strftime("%H:%M"),
        "information_cutoff_rule": "只使用分鐘K完成時間不晚於固定訊號時間的成交K。",
        "execution_rule": "模擬成交取訊號時間之後第一根成交量大於零分鐘K的開盤；不使用形成中K或零成交K。",
        "entry_assumption": "訊號時間後第一根可成交分鐘K的開盤價",
        "holding_assumption": f"持有訊號後首根成交K起的 {horizon_bars} 根有效分鐘K；停牌／無成交分鐘不補造K線",
        "minimum_level_samples": minimum_level_samples,
        "levels": levels,
        "samples": samples,
    }


def _stats(samples):
    if not samples:
        return {"count": 0, "mean_return": None, "median_return": None, "mean_gross_return": None, "mean_max_adverse": None, "worst_max_adverse": None}
    returns = [item["return"] for item in samples]
    gross_returns = [item["gross_return"] for item in samples]
    adverse = [item["adverse"] for item in samples]
    return {
        "count": len(samples),
        "mean_return": sum(returns) / len(returns),
        "median_return": Decimal(str(median(returns))),
        "mean_gross_return": sum(gross_returns) / len(gross_returns),
        "mean_max_adverse": sum(adverse) / len(adverse),
        "worst_max_adverse": min(adverse),
    }


def _period(samples):
    return {"from": samples[0]["date"], "to": samples[-1]["date"]} if samples else None


def _confidence(training, testing, minimum):
    if not all(item.get("cost_model_complete", False) for item in [*training, *testing]):
        return "待驗證"
    if len(training) < minimum or len(testing) < minimum:
        return "待驗證"
    train_return = sum(item["return"] for item in training) / len(training)
    test_return = sum(item["return"] for item in testing) / len(testing)
    if train_return * test_return < 0:
        return "低"
    if len(training) >= 100 and len(testing) >= 100:
        return "高"
    return "中"
