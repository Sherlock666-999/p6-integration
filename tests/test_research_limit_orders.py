from dataclasses import replace
from datetime import date, datetime, time
from decimal import Decimal as D

import pytest

from market.services.research_limit_orders import (
    TAIPEI, BuyLimitPlan, DailyExecutionBar, evaluate_daily_limit, legal_price, value_daily_limit,
)
from market.services.trading_costs import CostProfile


DAY = date(2026, 6, 2)
AS_OF = datetime(2026, 6, 2, 20, tzinfo=TAIPEI)


def plan(**changes):
    return replace(BuyLimitPlan("TWSE", "2330", datetime(2026, 6, 1, 20, tzinfo=TAIPEI),
        datetime(2026, 6, 1, 14, tzinfo=TAIPEI), datetime.combine(DAY, time(9), TAIPEI),
        datetime.combine(DAY, time(13, 30), TAIPEI), D("100"), 1000, "board"), **changes)


def bar(**changes):
    return replace(DailyExecutionBar("TWSE", "2330", DAY, datetime.combine(DAY, time(14), TAIPEI),
        D("101"), D("102"), D("99"), D("101"), 100_000, True, D("90"), D("110")), **changes)


def profile(**changes):
    return replace(CostProfile("test", date(2026, 1, 1), date(2026, 12, 31),
        D("0.001425"), D("10"), D("20"), D("0.003"), D("0"), "test scenario"), **changes)


def test_daily_trade_through_is_only_assumption_with_three_execution_scenarios():
    result = evaluate_daily_limit(plan(), bar(), as_of=AS_OF)
    assert result["touched"] and result["conservative_fill_estimate"]
    assert result["possible_fill_price"] == D("100")
    assert result["optimistic_fill_price"] == D("100")
    assert result["pessimistic_fill_price"] is None
    assert result["actually_observed_fill"] is False
    assert result["estimated_fill_probability"] is None


def test_exact_touch_is_not_conservative_fill_and_unfilled_cash_is_zero():
    result = value_daily_limit(plan(), bar(low=D("100")), as_of=AS_OF, profile=profile())
    assert result["touched"] is True
    assert result["reason"] == "exact_touch_queue_unknown"
    assert result["optimistic_fill_price"] == D("100")
    assert result["conditional_net_return"] is None
    assert result["return_per_signal_cash_baseline"] == D("0")
    assert result["optimistic_execution_return_per_signal"] == D("0.004094145372117871443835315498836664")


def test_gap_cancellation_was_precommitted_and_never_uses_future_low_as_fill():
    opening_gap = bar(open=D("98"), low=D("97"))
    cancelled = evaluate_daily_limit(plan(cancel_below=D("99")), opening_gap, as_of=AS_OF)
    assert cancelled["status"] == "cancelled"
    allowed = evaluate_daily_limit(plan(), opening_gap, as_of=AS_OF)
    assert allowed["possible_fill_price"] == D("98")
    assert allowed["possible_fill_price"] != opening_gap.low


@pytest.mark.parametrize("changes,reason", [
    ({"volume_shares": 0}, "no_executed_volume"),
    ({"volume_shares": None}, "volume_unknown"),
    ({"volume_shares": 999}, "total_session_volume_below_order_size"),
    ({"tradable": False}, "session_not_tradable"),
    ({"tradable": None}, "tradability_or_price_limits_unknown"),
    ({"limit_down": None, "limit_up": None}, "tradability_or_price_limits_unknown"),
])
def test_market_constraints_are_not_invented(changes, reason):
    result = evaluate_daily_limit(plan(), bar(**changes), as_of=AS_OF)
    assert not result["conservative_fill_estimate"]
    assert result["reason"] == reason


def test_explicit_unverified_scenario_keeps_qualification_and_locked_limit_still_excluded():
    result = evaluate_daily_limit(plan(), bar(tradable=None, limit_down=None, limit_up=None),
                                  as_of=AS_OF, allow_unverified_constraints=True)
    assert result["constraint_status"] == "assumed_unverified"
    assert result["actually_observed_fill"] is False
    locked = bar(open=D("90"), high=D("90"), low=D("90"), close=D("90"))
    result = evaluate_daily_limit(plan(), locked, as_of=AS_OF)
    assert result["reason"] == "locked_limit_queue_unknown"
    assert not result["conservative_fill_estimate"]


def test_future_data_and_partial_session_cannot_reconstruct_path():
    result = evaluate_daily_limit(plan(), bar(), as_of=datetime.combine(DAY, time(13), TAIPEI))
    assert result["status"] == "blocked_data"
    assert result["touched"] is None
    delayed = plan(eligible_start_at=datetime.combine(DAY, time(10), TAIPEI))
    assert evaluate_daily_limit(delayed, bar(), as_of=AS_OF)["status"] == "blocked_data"
    assert evaluate_daily_limit(plan(), None, as_of=AS_OF)["status"] == "blocked_data"


@pytest.mark.parametrize("changes", [
    {"symbol": "2618"}, {"exchange": "TPEX"}, {"trade_date": date(2026, 6, 3)},
])
def test_instrument_and_date_alignment(changes):
    with pytest.raises(ValueError):
        evaluate_daily_limit(plan(), bar(**changes), as_of=AS_OF)


def test_invalid_orders_and_source_bars_are_rejected():
    for changes in ({"limit_price": D("100.1")}, {"shares": True},
                    {"input_available_at": AS_OF}, {"valid_until": datetime(2026, 6, 3, 13, 30, tzinfo=TAIPEI)}):
        with pytest.raises(ValueError):
            evaluate_daily_limit(plan(**changes), bar(), as_of=AS_OF)
    with pytest.raises(ValueError):
        evaluate_daily_limit(plan(), bar(high=D("99")), as_of=AS_OF)


@pytest.mark.parametrize("raw,expected", [("9.999", "9.99"), ("50.05", "50"), ("100.49", "100"),
                                          ("500.99", "500"), ("1004.99", "1000")])
def test_candidates_are_rounded_before_future_session_is_seen(raw, expected):
    assert legal_price(D(raw), DAY, floor=True) == D(expected)


def test_valuation_uses_shared_costs_and_slippage_cannot_break_a_limit():
    result = value_daily_limit(plan(), bar(), as_of=AS_OF, profile=profile())
    # Entry 100,000 + 143; exit 101,000 - 144 - 303 = 100,553.
    assert result["conditional_net_return"] == D("0.004094145372117871443835315498836664")
    assert result["adverse_basis"].startswith("whole_session_low")
    no_fill = value_daily_limit(plan(), bar(), as_of=AS_OF, profile=profile(slippage_bps=D("10")))
    assert no_fill["reason"] == "slippage_scenario_would_violate_limit"
    assert no_fill["return_per_signal_cash_baseline"] == 0
