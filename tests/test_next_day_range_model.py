from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from market.services.next_day_range_model import (
    DailyBar,
    calculate_zone,
    evaluate_session,
    price_tick,
    walk_forward_range_backtest,
)
from market.services.next_day_range import _backtest_cache_key


def bars(count, *, close=Decimal("100"), high=Decimal("101"), low=Decimal("99")):
    start = date(2026, 1, 1)
    rows, day = [], start
    while len(rows) < count:
        if day.weekday() < 5:
            rows.append(DailyBar(day, close, high, low, close))
        day += timedelta(days=1)
    return rows


def test_atr14_zone_uses_completed_ohlc_and_rounds_down_to_legal_tick():
    rows = bars(15)
    zone = calculate_zone(rows)
    assert zone["basis_date"] == rows[-1].trade_date
    assert zone["atr14"] == Decimal("2")
    assert zone["lower"] == Decimal("99.00")
    assert zone["upper"] == Decimal("100")
    assert price_tick(Decimal("9.99")) == Decimal("0.01")
    assert price_tick(Decimal("10")) == Decimal("0.05")
    assert price_tick(Decimal("500")) == Decimal("1")
    assert price_tick(Decimal("1000")) == Decimal("5")


def test_range_requires_fifteen_complete_daily_bars_and_rejects_missing_ohlc():
    assert calculate_zone(bars(14)) is None
    rows = bars(15)
    rows[-1] = DailyBar(rows[-1].trade_date, None, rows[-1].high, rows[-1].low, rows[-1].close)
    assert calculate_zone(rows) is None
    volatile = [DailyBar(row.trade_date, Decimal("100"), Decimal("201"), Decimal("0.01"), Decimal("100"))
                for row in bars(15)]
    assert calculate_zone(volatile) is None


def test_touch_is_not_the_same_as_conservative_plausible_fill():
    zone = {"lower": Decimal("99"), "upper": Decimal("100")}
    gap_below = DailyBar(date(2026, 1, 16), Decimal("98"), Decimal("100"), Decimal("97"), Decimal("99"))
    result = evaluate_session(zone, gap_below)
    assert result["touched"] is True
    assert result["plausible_fill"] is False
    assert "跳空" in result["reason"]

    open_inside = DailyBar(date(2026, 1, 16), Decimal("99.5"), Decimal("101"), Decimal("99"), Decimal("100"))
    result = evaluate_session(zone, open_inside)
    expected = (Decimal("100") * (Decimal(1) - Decimal("0.001425") - Decimal("0.003"))
                / (Decimal("99.5") * (Decimal(1) + Decimal("0.001425"))) - Decimal(1))
    assert result["touched"] is True
    assert result["plausible_fill"] is True
    assert result["fill_price"] == Decimal("99.5")
    assert result["after_cost_return"] == expected
    assert result["max_adverse"] == Decimal("99") / Decimal("99.5") - Decimal(1)

    outside = DailyBar(date(2026, 1, 16), Decimal("102"), Decimal("104"), Decimal("101"), Decimal("103"))
    result = evaluate_session(zone, outside)
    assert result["touched"] is False
    assert result["plausible_fill"] is False


def test_crossing_from_above_has_plausible_fill_at_upper_without_intrabar_guess():
    zone = {"lower": Decimal("99"), "upper": Decimal("100")}
    session = DailyBar(date(2026, 1, 16), Decimal("101"), Decimal("102"), Decimal("98"), Decimal("100"))
    result = evaluate_session(zone, session)
    assert result["touched"] and result["plausible_fill"]
    assert result["fill_price"] == Decimal("100")
    assert result["max_adverse"] == Decimal("-0.02")


def test_backtest_splits_by_date_and_excludes_missing_official_next_session_bar():
    rows = bars(70)
    by_date = {row.trade_date: row for row in rows}
    sessions = [row.trade_date for row in rows]
    missing_date = sessions[40]
    del by_date[missing_date]
    result = walk_forward_range_backtest(by_date, sessions)
    assert result["rules_version"] == "next-session-zone-v1"
    assert result["sample_count"] > 30
    assert result["training"]["count"] + result["out_of_sample"]["count"] == result["sample_count"]
    assert result["out_of_sample"]["count"] > 0
    assert result["missing_next_session_bars"] >= 1
    assert "70%" in result["split_method"]


def test_backtest_can_share_one_oos_date_and_mature_labels_before_cut():
    rows = bars(90)
    by_date = {row.trade_date: row for row in rows}
    sessions = [row.trade_date for row in rows]
    cutoff = sessions[60]

    result = walk_forward_range_backtest(by_date, sessions, out_of_sample_start=cutoff)

    assert result["training"]["count"] > 0
    assert result["out_of_sample"]["count"] > 0
    assert result["training_period"]["to"] < cutoff.isoformat()
    assert result["out_of_sample_period"]["from"] >= cutoff.isoformat()
    assert result["split_date"] >= cutoff.isoformat()


def test_backtest_cache_isolated_by_instrument_and_daily_bar_version():
    rows = bars(45)
    twse_2330 = SimpleNamespace(exchange="TWSE", symbol="2330")
    twse_2317 = SimpleNamespace(exchange="TWSE", symbol="2317")
    original = _backtest_cache_key(twse_2330, rows, "FugleHistoricalProvider")
    other_instrument = _backtest_cache_key(twse_2317, rows, "FugleHistoricalProvider")
    changed_rows = [*rows[:-1], DailyBar(rows[-1].trade_date, Decimal("101"), Decimal("102"), Decimal("100"), Decimal("101"))]
    new_data_version = _backtest_cache_key(twse_2330, changed_rows, "FugleHistoricalProvider")
    assert original != other_instrument
    assert original != new_data_version
