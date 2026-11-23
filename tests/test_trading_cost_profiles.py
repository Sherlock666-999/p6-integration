from dataclasses import replace
from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from market.services.trading_costs import (
    CostProfile, compute_buy_cash, compute_sell_cash, compute_roundtrip_net_return,
    standard_rate_after_cost_return,
)


DAY = date(2026, 6, 1)


def profile(**changes):
    base = CostProfile("research-example-v1", date(2026, 1, 1), date(2026, 12, 31),
                       D("0.001425"), D("10"), D("20"), D("0.003"), D("0"),
                       "explicit test scenario; not an account fee schedule")
    return replace(base, **changes)


def buy(price="100", shares=1000, **kwargs):
    return compute_buy_cash(D(price), shares, trade_date=DAY, unit=kwargs.pop("unit", "board"),
                            profile=kwargs.pop("profile", profile()), **kwargs)


def test_whole_twd_rounding_and_tax_floor_have_independent_expected_values():
    # 100,000 * .001425 = 142.5 -> 143; minimum does not apply.
    assert buy()["cash"] == D("100143")
    result = compute_sell_cash(D("100"), 1000, trade_date=DAY, unit="board", profile=profile())
    assert (result["fee"], result["tax"], result["cash"]) == (D("143"), D("300"), D("99557"))
    # An odd-lot order has its own minimum; 299.97 * .003 = .89991 -> 0.
    odd = compute_sell_cash(D("9.09"), 33, trade_date=DAY, unit="odd", profile=profile())
    assert (odd["amount"], odd["fee"], odd["tax"]) == (D("299.97"), D("20"), D("0"))


def test_discount_then_round_then_minimum_and_local_precision():
    reduced = profile(discount_tenths=D("2.8"))
    with localcontext() as context:
        context.prec = 6
        assert buy(profile=reduced)["fee"] == D("40")
        result = compute_roundtrip_net_return(D("100"), D("100"), 1000, entry_date=DAY,
                    exit_date=date(2026, 6, 4), unit="board", buy_profile=reduced, sell_profile=reduced)
        assert str(result["net_return"]) == "-0.003798480607756897241103558576569372"
        assert context.prec == 6
    assert buy("10", 1, unit="odd", profile=profile(discount_tenths=D("0")))["fee"] == D("20")


@pytest.mark.parametrize("shares,unit", [(0,"odd"), (True,"odd"), (1001,"board"), (1000,"odd"), (10_001_000,"board")])
def test_quantity_and_unit_validation(shares, unit):
    with pytest.raises(ValueError):
        buy(shares=shares, unit=unit)


@pytest.mark.parametrize("price", ["0", "NaN", "Infinity", "1000005", "10.01", "50.05", "100.1", "500.5", "1001"])
def test_price_validation(price):
    with pytest.raises(ValueError):
        buy(price)


def test_dates_cost_versions_and_overnight_tax_guard():
    older = profile(version="old", valid_through=date(2026, 6, 1))
    newer = profile(version="new", valid_from=date(2026, 6, 2), sell_tax_rate=D("0.004"))
    result = compute_roundtrip_net_return(D("100"), D("100"), 1000, entry_date=DAY,
                exit_date=date(2026, 6, 4), unit="board", buy_profile=older, sell_profile=newer)
    assert result["buy"]["profile_version"] == "old"
    assert result["sell"]["tax"] == D("400")
    with pytest.raises(ValueError, match="validity"):
        buy(profile=newer)
    with pytest.raises(ValueError, match="overnight"):
        compute_roundtrip_net_return(D("100"), D("100"), 1000, entry_date=DAY,
            exit_date=date(2026, 6, 4), unit="board", buy_profile=older,
            sell_profile=profile(trade_type="day_trade_scenario", sell_tax_rate=D("0.0015")))


def test_slippage_is_adverse_tick_rounded_and_does_not_claim_observed_fill():
    config = profile(slippage_bps=D("1"))
    result = compute_roundtrip_net_return(D("49.95"), D("50"), 1000, entry_date=DAY,
        exit_date=date(2026, 6, 4), unit="board", buy_profile=config, sell_profile=config)
    assert result["buy"]["execution_price"] == D("50")
    assert result["sell"]["execution_price"] == D("49.95")
    assert result["fill_status"] == "assumed_not_observed"
    with pytest.raises(ValueError, match="slippage"):
        buy("1000000", profile=config)


def test_bad_profile_and_float_prices_are_rejected_and_legacy_baseline_is_preserved():
    for changes in ({"commission_rate": 0.001425}, {"minimum_fee": D("1.5")},
                    {"slippage_bps": D("NaN")}, {"source_reference": ""},
                    {"commission_rate": D("0.001425001")}):
        with pytest.raises(ValueError):
            profile(**changes)
    with pytest.raises(ValueError):
        compute_buy_cash(100.0, 1000, trade_date=DAY, unit="board", profile=profile())
    expected = D("0.995575") / D("1.001425") - D(1)
    assert standard_rate_after_cost_return(D("100"), D("100")) == expected


def test_tick_rule_does_not_silently_extend_to_unverified_future_dates():
    config = profile(valid_through=date(2027, 12, 31))
    with pytest.raises(ValueError, match="tick-rule window"):
        compute_buy_cash(D("1000"), 1000, trade_date=date(2027, 7, 5), unit="board", profile=config)
