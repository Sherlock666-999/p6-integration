from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D
from io import StringIO
import json
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.services.daily_forecast_research import DailyBar
from market.services.research_limit_comparison import compare_limit_strategies, fit_low_quantile, paired_limit_intervals
from market.services.trading_costs import CostProfile


def fixture():
    dates = []
    current = date(2026, 1, 1)
    while len(dates) < 90:
        if current.weekday() < 5:
            dates.append(current)
        current += timedelta(days=1)
    bars = [DailyBar("TWSE:2330", day, D("100"), D("101"), D("99.5"), D("100"), 10000) for day in dates]
    profile = CostProfile("test", date(2026, 1, 1), date(2026, 12, 31), D("0.001425"),
                          D("10"), D("20"), D("0.003"), D("0"), "test only")
    return dates, bars, profile


def test_training_labels_mature_before_cut_and_future_lows_do_not_change_candidates():
    dates, bars, profile = fixture()
    cutoff = dates[60]
    fit = fit_low_quantile({bar.trade_date: bar for bar in bars}, dates, cutoff)
    assert fit["training_count"] == 59
    assert fit["last_training_label"] < cutoff.isoformat()
    assert fit["low_return_quantile"] == D("-0.005")
    first = compare_limit_strategies({"TWSE:2330": bars}, dates, cutoff=cutoff, profile=profile,
                                     allow_unverified_constraints=True)
    changed = [replace(bar, low=D("90")) if bar.trade_date >= cutoff else bar for bar in bars]
    second = compare_limit_strategies({"TWSE:2330": changed}, dates, cutoff=cutoff, profile=profile,
                                      allow_unverified_constraints=True)
    assert first["quantile_fits"] == second["quantile_fits"]
    for name in ("fixed_discount_0_5_percent", "training_low_quantile_25"):
        assert [row["candidates"][name] for row in first["samples"]] == [row["candidates"][name] for row in second["samples"]]
    # Previous OOS lows legitimately change later ATRs. Altering only a target's
    # future low must leave that target's complete precreated plan unchanged.
    final_changed = [*bars[:-1], replace(bars[-1], low=D("90"))]
    final = compare_limit_strategies({"TWSE:2330": final_changed}, dates, cutoff=cutoff, profile=profile,
                                     allow_unverified_constraints=True)
    assert first["samples"][-1]["candidates"] == final["samples"][-1]["candidates"]
    assert first["common_signals"] == 29
    fixed = first["strategies"]["fixed_discount_0_5_percent"]
    assert fixed["assumed_fill_count"] == 0
    assert fixed["mean_net_return_per_signal"] == 0
    assert fixed["mean_net_return_if_assumed_filled"] is None
    assert first["strategies"]["atr14_zone_upper"]["assumed_fill_count"] == 29


def test_strict_default_does_not_invent_market_constraints_or_zero_unknown_returns():
    dates, bars, profile = fixture()
    result = compare_limit_strategies({"TWSE:2330": bars}, dates, cutoff=dates[60], profile=profile)
    for summary in result["strategies"].values():
        assert summary["blocked_data"] == 29
        assert summary["mean_net_return_per_signal"] is None
        assert summary["actually_observed_fills"] == 0
    assert result["servable"] is False


def test_selector_command_requires_a_separate_later_cutoff_before_any_database_query():
    output = StringIO()
    args = ["--cutoff", "2026-04-01", "--cost-version", "test-v1",
        "--valid-from", "2025-01-01", "--valid-through", "2026-12-31", "--commission-rate", "0.001425",
        "--discount-tenths", "10", "--minimum-fee", "20", "--sell-tax-rate", "0.003",
        "--slippage-bps", "0", "--source-reference", "test assumptions"]
    with patch("market.management.commands.backtest_limit_order_model.HistoricalSeriesCache.objects") as manager:
        with pytest.raises(CommandError, match="must follow"):
            call_command("backtest_limit_order_model", *args, "--selection-cutoff", "2026-04-01", stdout=output)
        manager.filter.assert_not_called()
        manager.filter.return_value.select_related.return_value.prefetch_related.return_value = []
        call_command("backtest_limit_order_model", *args, "--selection-cutoff", "2026-07-23", stdout=output)
    assert json.loads(output.getvalue())["limit_selection"]["model"]["training_signals"] == 0


def test_legacy_touch_comparator_is_retained_with_same_cost_and_signal_cohort():
    dates, bars, profile = fixture()
    changed = [*bars[:-1], replace(bars[-1], low=D("100"))]
    result = compare_limit_strategies({"TWSE:2330": changed}, dates, cutoff=dates[60], profile=profile,
                                      allow_unverified_constraints=True)
    final = result["samples"][-1]["outcomes"]
    assert final["atr14_zone_upper"]["conservative_fill_estimate"] is False
    assert final["legacy_atr_daily_proxy"]["conservative_fill_estimate"] is True
    assert "legacy_original_proportional_return" in final["legacy_atr_daily_proxy"]
    assert len({summary["signals"] for summary in result["strategies"].values()}) == 1


def test_no_training_or_incomplete_common_data_excludes_all_strategies_together():
    dates, bars, profile = fixture()
    insufficient = compare_limit_strategies({"TWSE:2330": bars}, dates, cutoff=dates[20], profile=profile)
    assert insufficient["common_signals"] == 0
    missing = compare_limit_strategies({"TWSE:2330": bars[:-1]}, dates, cutoff=dates[60], profile=profile)
    assert missing["common_signals"] == 28
    assert all(summary["signals"] == 28 for summary in missing["strategies"].values())


def test_paired_bootstrap_retains_same_date_and_strategy_pairing():
    rows = [dict(signal_date=f"2026-01-{index+1:02d}", outcomes={
        "opening_price_reference": {"return_per_signal_cash_baseline": D("0.02")},
        "candidate": {"return_per_signal_cash_baseline": D("0.01")},
    }) for index in range(20)]
    result = paired_limit_intervals(rows, draws=30)
    assert result["paired_delta_vs_opening_95"]["candidate"] == pytest.approx([-0.01, -0.01])
    assert paired_limit_intervals(rows, draws=30) == result
    rows[-1]["outcomes"]["candidate"]["return_per_signal_cash_baseline"] = None
    assert paired_limit_intervals(rows, draws=30) is None


def test_command_parser_and_empty_read_only_query_do_not_touch_real_database():
    output = StringIO()
    with patch("market.management.commands.backtest_limit_order_model.HistoricalSeriesCache.objects") as manager:
        query = manager.filter.return_value
        query.select_related.return_value.prefetch_related.return_value = []
        call_command("backtest_limit_order_model", "--cutoff", "2026-07-23", "--cost-version", "test-v1",
            "--valid-from", "2025-01-01", "--valid-through", "2026-12-31", "--commission-rate", "0.001425",
            "--discount-tenths", "10", "--minimum-fee", "20", "--sell-tax-rate", "0.003",
            "--slippage-bps", "0", "--source-reference", "test assumptions", stdout=output)
        manager.create.assert_not_called()
    result = json.loads(output.getvalue())
    assert result["constraints"] == "strict_unknown_constraints_blocked"
    assert result["common_signals"] == 0
    assert result["servable"] is False
