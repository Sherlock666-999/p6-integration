from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import parse_minute_payload
from market.services.intraday_entry_model import (
    MinuteBar,
    classify_completed_bars,
    minute_bar_completed_by,
    walk_forward_backtest,
)
from market.services.trading_costs import standard_rate_after_cost_return


TAIPEI = ZoneInfo("Asia/Taipei")


def session(day, *, base=Decimal("100"), volume=100, count=180, breakdown=False):
    bars = []
    start = datetime.combine(day, time(9, 0), tzinfo=TAIPEI)
    previous = base
    for index in range(count):
        close = base + Decimal(index) / Decimal("100")
        opened = previous
        size = volume
        if breakdown and index >= count - 3:
            close = base - Decimal(index - (count - 3) + 1)
            opened = close + Decimal("0.5")
            if index == count - 1:
                size = volume * 3
        high = max(opened, close) + Decimal("0.1")
        low = min(opened, close) - Decimal("0.1")
        bars.append(MinuteBar(start + timedelta(minutes=index), opened, high, low, close, size))
        previous = close
    return bars


def test_volume_breakdown_downgrades_even_when_prior_trend_was_positive():
    history = [session(datetime(2026, 10, 1).date() + timedelta(days=index)) for index in range(12)]
    signal = classify_completed_bars(session(datetime(2026, 10, 20).date(), breakdown=True), history)
    assert signal["available"] is True
    assert signal["continuation_risk"] == "高"
    assert signal["rating_code"] <= 2
    assert "已降至不推薦" in signal["reasons"][2]


def test_missing_same_time_history_does_not_make_a_rating():
    current = session(datetime(2026, 10, 20).date())
    result = classify_completed_bars(current, [session(datetime(2026, 10, 1).date() + timedelta(days=i)) for i in range(9)])
    assert result == {"available": False, "missing": ["至少10個可比較歷史交易日"]}


def test_walk_forward_uses_earlier_training_and_later_out_of_sample_dates():
    sessions = [session(datetime(2026, 9, 1).date() + timedelta(days=index)) for index in range(26)]
    report = walk_forward_backtest(sessions)
    assert report["sample_count"] > 0
    assert report["training_period"]["to"] < report["out_of_sample_period"]["from"]
    assert report["entry_assumption"] == "訊號時間後第一根可成交分鐘K的開盤價"
    assert report["holding_assumption"].startswith("持有訊號後首根成交K起的 30 根")
    assert all(value["confidence"] == "待驗證" for value in report["levels"].values())


def test_1030_signal_excludes_forming_bar_and_skips_zero_volume_entry():
    sessions = [session(datetime(2026, 9, 1).date() + timedelta(days=index)) for index in range(26)]
    current = sessions[10]
    forming = current[90]  # 10:30-10:31 is still forming at the 10:30 signal boundary.
    current[90] = MinuteBar(
        forming.started_at, Decimal("500"), Decimal("501"), Decimal("499"), Decimal("500"), 100,
    )
    empty = current[91]  # A zero-volume candle cannot be a simulated execution.
    current[91] = MinuteBar(empty.started_at, empty.open, empty.high, empty.low, empty.close, 0)

    report = walk_forward_backtest(sessions)
    sample = report["samples"][0]
    expected = classify_completed_bars(current[:90], sessions[:10])

    assert sample["rating"] == expected["rating"]
    assert sample["signal_at"].endswith("T10:30:00+08:00")
    assert sample["information_cutoff"].endswith("T10:30:00+08:00")
    assert sample["entry_at"].endswith("T10:32:00+08:00")
    assert sample["gross_return"] > sample["return"]
    assert report["cost_model_complete"] is False
    assert report["point_in_time_status"]
    assert all(level["confidence"] == "待驗證" for level in report["levels"].values())


def test_completed_minute_requires_elapsed_interval_and_actual_fetch_time():
    started = datetime(2026, 11, 18, 10, 30, tzinfo=TAIPEI)
    assert not minute_bar_completed_by(started, started + timedelta(seconds=59))
    assert minute_bar_completed_by(started, started + timedelta(minutes=1))
    assert not minute_bar_completed_by(started.replace(tzinfo=None), started + timedelta(minutes=1))


def test_classifier_rejects_mixed_or_future_trading_sessions():
    current_date = datetime(2026, 10, 20).date()
    current = session(current_date)
    other = session(current_date + timedelta(days=1), count=1)[0]
    mixed = classify_completed_bars([*current, other], [
        session(current_date - timedelta(days=12 + index)) for index in range(12)
    ])
    assert mixed["available"] is False

    with pytest.raises(ValueError, match="one Taipei date"):
        walk_forward_backtest([current, [*session(current_date - timedelta(days=1)), other]])


def test_standard_cost_estimate_is_decimal_and_reduces_gross_return():
    entry, exit_price = Decimal("100"), Decimal("101")
    gross = exit_price / entry - Decimal(1)
    after_cost = standard_rate_after_cost_return(entry, exit_price)
    assert after_cost < gross
    assert after_cost == (
        exit_price * (Decimal(1) - Decimal("0.001425") - Decimal("0.003"))
        / (entry * (Decimal(1) + Decimal("0.001425"))) - Decimal(1)
    )
    with pytest.raises(TypeError):
        standard_rate_after_cost_return(100.0, exit_price)


def test_parser_requires_aware_unique_minute_rows_and_integer_lot_volume():
    payload = {
        "symbol": "2330", "timeframe": "1", "data": [{
            "date": "2026-11-18T09:00:00.000+08:00", "open": 1000, "high": 1002,
            "low": 999, "close": 1001, "volume": 12,
        }],
    }
    result = parse_minute_payload(payload, "2330")
    assert result[0].volume_lots == 12
    payload["data"][0]["date"] = "2026-11-18T09:00:00"
    with pytest.raises(IntradayProviderError):
        parse_minute_payload(payload, "2330")

