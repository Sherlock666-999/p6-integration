from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
import math
import json

from market.services.daily_forecast_research import (
    FEATURE_NAMES,
    DailyBar,
    build_samples,
    observed_sessions,
    walk_forward_evaluate,
)
from market.services.research_model_artifacts import predict_fold_artifact


def _make_bars(*, symbols=("2330", "2881", "6488"), sessions=240):
    bars_by_symbol = {}
    for symbol_index, symbol in enumerate(symbols):
        rows = []
        close = Decimal("100") + Decimal(symbol_index * 11)
        for index in range(sessions):
            current_date = date(2025, 1, 1) + timedelta(days=index)
            regime = 1 if ((index // 12 + symbol_index) % 2 == 0) else -1
            step = Decimal(regime) * Decimal("0.003") + Decimal((index + symbol_index) % 3 - 1) * Decimal("0.0002")
            opened = close
            close = opened * (Decimal(1) + step)
            high = max(opened, close) * Decimal("1.005")
            low = min(opened, close) * Decimal("0.995")
            volume = 1000 + (index * 37 + symbol_index * 29) % 600
            rows.append(DailyBar(
                symbol=symbol,
                trade_date=current_date,
                open=opened,
                high=high,
                low=low,
                close=close,
                volume_shares=volume,
            ))
        bars_by_symbol[symbol] = rows
    return bars_by_symbol


def test_build_samples_uses_next_session_open_and_horizon_close():
    bars = _make_bars(symbols=("2330",), sessions=45)
    samples, quality = build_samples(bars, horizon=3)
    first = samples[0]

    assert first.signal_date == bars["2330"][20].trade_date
    assert first.entry_date == bars["2330"][21].trade_date
    assert first.exit_date == bars["2330"][23].trade_date
    assert quality["samples"] == len(samples)
    assert quality["symbols"] == 1
    assert math.isfinite(first.features[0])
    assert first.net_return < first.raw_return
    assert first.max_adverse <= 0


def test_future_bar_change_cannot_change_signal_features():
    original = _make_bars(symbols=("2330",), sessions=45)
    changed = _make_bars(symbols=("2330",), sessions=45)
    future = changed["2330"][23]
    raised_close = future.close * Decimal("1.10")
    changed["2330"][23] = replace(
        future,
        close=raised_close,
        high=max(future.open, raised_close) * Decimal("1.01"),
    )
    before, _ = build_samples(original, horizon=3)
    after, _ = build_samples(changed, horizon=3)

    assert before[0].features == after[0].features
    assert before[0].net_return != after[0].net_return


def test_walk_forward_labels_mature_before_test_and_is_research_only():
    bars = _make_bars()
    samples, quality = build_samples(bars, horizon=3)
    result = walk_forward_evaluate(
        samples,
        observed_sessions(bars),
        horizon=3,
        minimum_train_dates=70,
        calibration_dates=20,
        test_block_dates=20,
        include_artifacts=True,
    )
    completed_folds = [fold for fold in result["folds"] if fold["status"] in {"calibrated", "uncalibrated"}]

    assert quality["samples"] > 300
    assert result["status"] == "RESEARCH_ONLY"
    assert result["probability_gate"]["can_publish_probability"] is False
    artifact = json.loads(json.dumps(result["model_artifacts"][0], allow_nan=False))
    sample = next(row for row in samples if row.signal_date.isoformat() == artifact["test_from"])
    prediction = predict_fold_artifact(
        artifact, features=dict(zip(FEATURE_NAMES, sample.features)), signal_date=sample.signal_date,
    )
    assert 0 <= prediction["probability"] <= 1
    assert prediction["servable"] is False
    assert prediction == predict_fold_artifact(
        json.loads(json.dumps(artifact)), features=dict(zip(FEATURE_NAMES, sample.features)),
        signal_date=sample.signal_date,
    )
    assert completed_folds
    for fold in completed_folds:
        assert fold["training_labels_end_before"] < fold["calibration_from"]
        assert fold["calibration_labels_end_before"] < fold["test_from"]
    assert result["oos"]["count"] == result["oos_sample_count"]
    interval = result["oos"]["wilson_95_independence_assumption"]
    assert interval[0] <= result["oos"]["observed_net_win_rate"] <= interval[1]
    assert result["oos"]["observed_net_win_rate_moving_block_bootstrap_95"] is not None
    assert result["probability_gate"]["can_publish_probability"] is False


def test_insufficient_history_does_not_make_up_metrics():
    bars = _make_bars(symbols=("2330",), sessions=25)
    samples, _ = build_samples(bars, horizon=5)
    result = walk_forward_evaluate(samples, observed_sessions(bars), horizon=5)

    assert samples == []
    assert result["status"] == "insufficient_data"
    assert result["oos"] is None


def test_only_supported_horizons_are_accepted():
    bars = _make_bars(symbols=("2330",), sessions=30)
    try:
        build_samples(bars, horizon=4)
    except ValueError as error:
        assert "3 or 5" in str(error)
    else:
        raise AssertionError("unsupported horizon must be rejected")
