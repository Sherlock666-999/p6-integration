from datetime import date, timedelta
from decimal import Decimal

from market.services.next_day_range_research import aggregate_range_reports, moving_block_range_intervals


def test_aggregate_range_reports_weights_means_by_fill_count():
    reports = [
        ("TWSE:2330", {
            "rules_version": "next-session-zone-v1",
            "out_of_sample_period": {"from": "2025-01-01", "to": "2025-03-01"},
            "out_of_sample": {
                "count": 10, "touch_count": 8, "plausible_fill_count": 4,
                "after_cost_mean_return": Decimal("0.02"),
                "mean_max_adverse": Decimal("-0.03"),
                "worst_max_adverse": Decimal("-0.10"),
            },
            "validation_status": "sample",
        }),
        ("TPEX:6488", {
            "rules_version": "next-session-zone-v1",
            "out_of_sample_period": {"from": "2025-01-01", "to": "2025-03-01"},
            "out_of_sample": {
                "count": 20, "touch_count": 10, "plausible_fill_count": 6,
                "after_cost_mean_return": Decimal("-0.01"),
                "mean_max_adverse": Decimal("-0.05"),
                "worst_max_adverse": Decimal("-0.20"),
            },
            "validation_status": "sample",
        }),
    ]

    result = aggregate_range_reports(reports)

    assert result["oos_sample_count"] == 30
    assert result["touched_count"] == 18
    assert result["plausible_fill_count"] == 10
    assert result["weighted_mean_net_return_on_plausible_fills"] == Decimal("0.002")
    assert result["weighted_mean_max_adverse_on_plausible_fills"] == Decimal("-0.042")
    assert result["worst_max_adverse_on_plausible_fills"] == Decimal("-0.20")


def test_aggregate_range_reports_keeps_touch_and_fill_separate():
    result = aggregate_range_reports([
        ("TWSE:2330", {
            "out_of_sample": {
                "count": 7, "touch_count": 5, "plausible_fill_count": 2,
                "after_cost_mean_return": Decimal("0.01"),
                "mean_max_adverse": Decimal("-0.02"),
                "worst_max_adverse": Decimal("-0.07"),
            },
            "rules_version": "next-session-zone-v1",
            "out_of_sample_period": None,
            "validation_status": "sample",
        }),
    ])

    assert result["touched_rate"] == Decimal(5) / Decimal(7)
    assert result["plausible_fill_rate_per_plan"] == Decimal(2) / Decimal(7)
    assert result["plausible_fill_rate_if_touched"] == Decimal(2) / Decimal(5)


def test_moving_block_intervals_keep_date_clusters():
    samples = []
    for index in range(30):
        samples.append({
            "signal_date": date(2026, 1, 1) + timedelta(days=index),
            "outcome": {
                "touched": index % 2 == 0,
                "plausible_fill": True,
                "after_cost_return": Decimal("0.01") if index % 2 == 0 else Decimal("-0.02"),
                "max_adverse": Decimal("-0.01") if index % 2 == 0 else Decimal("-0.04"),
            },
        })
    result = moving_block_range_intervals(samples, block_days=5, draws=100)

    assert result["block_days"] == 5
    assert result["intervals_95"]["touched_rate"] is not None
    assert result["intervals_95"]["mean_net_return"][0] <= result["intervals_95"]["mean_net_return"][1]
