"""Research-only chronological 3/5-session forecast validation.

The runner is intentionally not connected to a product API. Raw prices and
outcomes stay Decimal; floats are used only inside standardized ML features.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import math
import random
from statistics import mean, median, pstdev

from market.services.trading_costs import COST_MODEL_VERSION, standard_rate_after_cost_return
from market.services.research_manifest import sample_manifest


RULES_VERSION = "daily-forecast-research-v1"
FEATURE_NAMES = ("return_1d", "return_5d", "return_20d", "volatility_20d", "sma20_gap", "volume_ratio", "volume_missing")
BOOTSTRAP_DRAWS = 500
BOOTSTRAP_BLOCK_DAYS = 10


@dataclass(frozen=True)
class DailyBar:
    symbol: str
    trade_date: date
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal
    volume_shares: int | None = None


@dataclass(frozen=True)
class ForecastSample:
    symbol: str
    signal_date: date
    entry_date: date
    exit_date: date
    features: tuple[float, ...]
    net_return: Decimal
    raw_return: Decimal
    max_adverse: Decimal


def _valid_bar(bar: DailyBar) -> bool:
    prices = (bar.open, bar.high, bar.low, bar.close)
    if any(value is None or not isinstance(value, Decimal) or not value.is_finite() or value <= 0 for value in prices):
        return False
    return bar.low <= min(bar.open, bar.close) and bar.high >= max(bar.open, bar.close) and bar.low <= bar.high


def observed_sessions(bars_by_symbol: dict[str, list[DailyBar]]) -> list[date]:
    """Return the sorted union of structurally valid market sessions."""
    return sorted({bar.trade_date for bars in bars_by_symbol.values() for bar in bars if _valid_bar(bar)})


def daily_price_features(window):
    """The same 21 completed daily bars feed historical and prospective features."""
    if len(window) != 21 or any(not _valid_bar(bar) for bar in window):
        raise ValueError('Daily features require 21 valid completed bars')
    if (len({bar.symbol for bar in window}) != 1
            or [bar.trade_date for bar in window] != sorted({bar.trade_date for bar in window})):
        raise ValueError('Daily feature bars must have one identity and ordered unique dates')
    closes=[bar.close for bar in window]
    daily_returns=[float(closes[i]/closes[i-1]-Decimal(1)) for i in range(1,21)]
    missing=(type(window[-1].volume_shares) is not int or window[-1].volume_shares<=0
             or any(type(bar.volume_shares) is not int or bar.volume_shares<=0 for bar in window[:-1]))
    ratio=0.0 if missing else float(window[-1].volume_shares/(sum(bar.volume_shares for bar in window[:-1])/20))
    return (float(closes[-1]/closes[-2]-Decimal(1)),float(closes[-1]/closes[-6]-Decimal(1)),
            float(closes[-1]/closes[0]-Decimal(1)),pstdev(daily_returns),
            float(closes[-1]/(sum(closes[-20:],Decimal(0))/Decimal(20))-Decimal(1)),ratio,float(missing))


def build_samples(bars_by_symbol: dict[str, list[DailyBar]], *, horizon: int):
    """Build close-time features and next-session-open outcomes on shared sessions."""
    if type(horizon) is not int or horizon not in (3, 5):
        raise ValueError("horizon must be 3 or 5 sessions")
    cleaned: dict[str, dict[date, DailyBar]] = {}
    all_sessions: set[date] = set()
    invalid_rows = duplicate_rows = 0
    for symbol, bars in bars_by_symbol.items():
        by_date: dict[date, DailyBar] = {}
        for bar in bars:
            if bar.symbol != symbol or not _valid_bar(bar):
                invalid_rows += 1
                continue
            if bar.trade_date in by_date:
                duplicate_rows += 1
                continue
            by_date[bar.trade_date] = bar
            all_sessions.add(bar.trade_date)
        cleaned[symbol] = by_date

    sessions = sorted(all_sessions)
    session_index = {day: index for index, day in enumerate(sessions)}
    samples: list[ForecastSample] = []
    missing_window = 0
    for symbol, by_date in cleaned.items():
        for index in range(20, len(sessions) - horizon):
            signal_date = sessions[index]
            needed = sessions[index - 20:index + horizon + 1]
            bars = [by_date.get(day) for day in needed]
            if any(bar is None for bar in bars):
                missing_window += 1
                continue
            signal = bars[20]
            entry = bars[21]
            exit_bar = bars[20 + horizon]
            closes = [bar.close for bar in bars[:21]]
            if any(value is None or value <= 0 for value in closes):
                missing_window += 1
                continue

            features = daily_price_features(bars[:21])

            entry_price = entry.open
            exit_price = exit_bar.close
            raw_return = exit_price / entry_price - Decimal(1)
            net_return = standard_rate_after_cost_return(entry_price, exit_price)
            adverse_low = min(bar.low for bar in bars[21:21 + horizon])
            max_adverse = min(Decimal(0), adverse_low / entry_price - Decimal(1))
            samples.append(ForecastSample(
                symbol=symbol,
                signal_date=signal_date,
                entry_date=entry.trade_date,
                exit_date=exit_bar.trade_date,
                features=features,
                net_return=net_return,
                raw_return=raw_return,
                max_adverse=max_adverse,
            ))

    samples.sort(key=lambda sample: (sample.signal_date, sample.symbol))
    return samples, {
        "observed_sessions": len(sessions),
        "symbols": len(cleaned),
        "samples": len(samples),
        "invalid_rows": invalid_rows,
        "duplicate_rows": duplicate_rows,
        "missing_windows": missing_window,
        "first_session": sessions[0].isoformat() if sessions else None,
        "last_session": sessions[-1].isoformat() if sessions else None,
    }


def _sigmoid(value: float) -> float:
    value = max(-35.0, min(35.0, value))
    return 1.0 / (1.0 + math.exp(-value))


def _dot(weights: list[float], values: tuple[float, ...]) -> float:
    return sum(weight * value for weight, value in zip(weights, values))


def _standardizer(train: list[ForecastSample], *, feature_count=len(FEATURE_NAMES)):
    if any(len(sample.features) != feature_count for sample in train):
        raise ValueError("Training feature dimension does not match")
    means = [mean(sample.features[column] for sample in train) for column in range(feature_count)]
    scales = []
    for column, center in enumerate(means):
        scale = pstdev(sample.features[column] for sample in train)
        scales.append(scale if scale > 1e-12 else 1.0)
    return means, scales


def _scaled(sample: ForecastSample, means: list[float], scales: list[float]) -> tuple[float, ...]:
    return tuple((value - means[index]) / scales[index] for index, value in enumerate(sample.features))


def _solve_linear(matrix: list[list[float]], vector: list[float]):
    size = len(vector)
    augmented = [matrix[row][:] + [vector[row]] for row in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    value - factor * pivot_value
                    for value, pivot_value in zip(augmented[row], augmented[column])
                ]
    return [augmented[row][-1] for row in range(size)]


def _fit_logistic(train: list[ForecastSample], means: list[float], scales: list[float], *, penalty=0.5):
    if type(penalty) not in (int,float) or not math.isfinite(penalty) or penalty<0:
        raise ValueError('Finite nonnegative regularization coefficient required')
    labels = [1.0 if sample.net_return > 0 else 0.0 for sample in train]
    if not labels or min(labels) == max(labels):
        return None
    dimension = len(means) + 1
    rows = [(1.0, *_scaled(sample, means, scales)) for sample in train]
    parameters = [math.log((sum(labels) + 0.5) / (len(labels) - sum(labels) + 0.5))] + [0.0] * len(means)
    for _ in range(35):
        gradient = [0.0] * dimension
        hessian = [[0.0] * dimension for _ in range(dimension)]
        for row, label in zip(rows, labels):
            probability = _sigmoid(_dot(parameters, row))
            weight = probability * (1.0 - probability)
            error = label - probability
            for left in range(dimension):
                gradient[left] += error * row[left]
                for right in range(dimension):
                    hessian[left][right] += weight * row[left] * row[right]
        for column in range(1, dimension):
            gradient[column] -= penalty * parameters[column]
            hessian[column][column] += penalty
        delta = _solve_linear(hessian, gradient)
        if delta is None:
            break
        delta = [max(-3.0, min(3.0, value)) for value in delta]
        parameters = [value + change for value, change in zip(parameters, delta)]
        if max(abs(value) for value in delta) < 1e-7:
            break
    return {"intercept": parameters[0], "weights": parameters[1:], "means": means, "scales": scales}


def _logit(model, sample: ForecastSample) -> float:
    return model["intercept"] + _dot(model["weights"], _scaled(sample, model["means"], model["scales"]))


def _fit_ridge(train: list[ForecastSample], means: list[float], scales: list[float], target_name: str, *, penalty=1.0):
    if type(penalty) not in (int,float) or not math.isfinite(penalty) or penalty<0:
        raise ValueError('Finite nonnegative regularization coefficient required')
    targets = [float(getattr(sample, target_name)) for sample in train]
    if not targets:
        return None
    dimension = len(means) + 1
    gram = [[0.0] * dimension for _ in range(dimension)]
    cross = [0.0] * dimension
    for sample, target in zip(train, targets):
        row = (1.0, *_scaled(sample, means, scales))
        for left in range(dimension):
            cross[left] += row[left] * target
            for right in range(dimension):
                gram[left][right] += row[left] * row[right]
    for column in range(1, dimension):
        gram[column][column] += penalty
    parameters = _solve_linear(gram, cross)
    if parameters is None:
        return None
    return {"intercept": parameters[0], "weights": parameters[1:], "means": means, "scales": scales}


def _fit_calibrator(logits: list[float], labels: list[float]):
    if len(labels) < 30 or min(labels, default=0.0) == max(labels, default=0.0):
        return None
    intercept, slope = 0.0, 1.0
    penalty = 0.05
    for _ in range(80):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for logit, label in zip(logits, labels):
            probability = _sigmoid(intercept + slope * logit)
            weight = probability * (1.0 - probability)
            error = probability - label
            g0 += error
            g1 += error * logit
            h00 += weight
            h01 += weight * logit
            h11 += weight * logit * logit
        g1 += penalty * slope
        h11 += penalty
        determinant = h00 * h11 - h01 * h01
        if determinant <= 1e-12:
            break
        delta0 = (h11 * g0 - h01 * g1) / determinant
        delta1 = (-h01 * g0 + h00 * g1) / determinant
        intercept -= max(-2.0, min(2.0, delta0))
        slope -= max(-1.0, min(1.0, delta1))
        slope = max(-10.0, min(10.0, slope))
        if abs(delta0) + abs(delta1) < 1e-7:
            break
    return (intercept, slope)


def _probability_interval(values: list[float]):
    if not values:
        return None
    mean_value = sum(values) / len(values)
    z = 1.959963984540054
    denominator = 1 + z * z / len(values)
    center = (mean_value + z * z / (2 * len(values))) / denominator
    margin = z * math.sqrt(mean_value * (1 - mean_value) / len(values) + z * z / (4 * len(values) ** 2)) / denominator
    return [max(0.0, center - margin), min(1.0, center + margin)]


def _moving_block_bootstrap(rows: list[dict], key: str, *, block_days=BOOTSTRAP_BLOCK_DAYS,
                            draws=BOOTSTRAP_DRAWS, seed=20261119):
    by_day: dict[date, list[dict]] = {}
    for row in rows:
        by_day.setdefault(row["signal_date"], []).append(row)
    days = sorted(by_day)
    if len(days) < max(10, block_days * 2):
        return None
    rng = random.Random(seed)
    outcomes = []
    for _ in range(draws):
        selected = []
        while len(selected) < len(days):
            start = rng.randrange(max(1, len(days) - block_days + 1))
            selected.extend(days[start:start + block_days])
        selected = selected[:len(days)]
        values = [row[key] for day in selected for row in by_day[day]]
        if values:
            outcomes.append(sum(values) / len(values))
    outcomes.sort()
    return [outcomes[int(0.025 * (len(outcomes) - 1))], outcomes[int(0.975 * (len(outcomes) - 1))]]


def _expected_calibration_error(rows: list[dict], bins=10):
    if not rows:
        return None
    error = 0.0
    for index in range(bins):
        lower, upper = index / bins, (index + 1) / bins
        subset = [row for row in rows if lower <= row["probability"] < upper or (index == bins - 1 and row["probability"] == 1)]
        if subset:
            observed = sum(row["win"] for row in subset) / len(subset)
            predicted = sum(row["probability"] for row in subset) / len(subset)
            error += len(subset) / len(rows) * abs(observed - predicted)
    return error


def _metrics(rows: list[dict], *, block_days=BOOTSTRAP_BLOCK_DAYS):
    if not rows:
        return {"count": 0, "status": "insufficient"}
    probabilities = [row["probability"] for row in rows]
    wins = [float(row["win"]) for row in rows]
    returns = [row["net_return"] for row in rows]
    adverse = [row["max_adverse"] for row in rows]
    selected = [row for row in rows if row["probability"] >= 0.60]
    brier = mean((probability - win) ** 2 for probability, win in zip(probabilities, wins))
    clipped = [max(1e-8, min(1 - 1e-8, p)) for p in probabilities]
    log_loss = -mean(win * math.log(probability) + (1 - win) * math.log(1 - probability) for probability, win in zip(clipped, wins))
    daily_returns = [float(value) for value in returns]
    daily_adverse = [float(value) for value in adverse]
    return {
        "count": len(rows),
        "signal_dates": len({row["signal_date"] for row in rows}),
        "positive_count": sum(row["win"] for row in rows),
        "observed_net_win_rate": mean(wins),
        "wilson_95_independence_assumption": _probability_interval(wins),
        "observed_net_win_rate_moving_block_bootstrap_95": _moving_block_bootstrap(rows, "win", block_days=block_days),
        "mean_net_return": mean(daily_returns),
        "mean_net_return_moving_block_bootstrap_95": _moving_block_bootstrap(rows, "net_return", block_days=block_days),
        "median_net_return": median(daily_returns),
        "mean_max_adverse": mean(daily_adverse),
        "mean_max_adverse_moving_block_bootstrap_95": _moving_block_bootstrap(rows, "max_adverse", block_days=block_days),
        "worst_max_adverse": min(daily_adverse),
        "brier_score": brier,
        "log_loss": log_loss,
        "ece_10_bins": _expected_calibration_error(rows),
        "predicted_probability_mean": mean(probabilities),
        "selected_probability_ge_0_60": {
            "count": len(selected),
            "observed_net_win_rate": mean(float(row["win"]) for row in selected) if selected else None,
            "mean_net_return": mean(float(row["net_return"]) for row in selected) if selected else None,
            "mean_max_adverse": mean(float(row["max_adverse"]) for row in selected) if selected else None,
        },
    }


def _momentum_metrics(rows: list[dict]):
    if not rows:
        return {"count": 0, "status": "insufficient"}
    positive = [row for row in rows if row["momentum_positive"]]
    negative = [row for row in rows if not row["momentum_positive"]]
    correct = sum(row["win"] for row in positive) + sum(not row["win"] for row in negative)
    return {
        "count": len(rows),
        "signal_dates": len({row["signal_date"] for row in rows}),
        "directional_accuracy": correct / len(rows),
        "predicted_positive_count": len(positive),
        "positive_group": {
            "net_win_rate": mean(float(row["win"]) for row in positive) if positive else None,
            "mean_net_return": mean(row["net_return"] for row in positive) if positive else None,
            "mean_max_adverse": mean(row["max_adverse"] for row in positive) if positive else None,
        },
        "negative_group": {
            "net_win_rate": mean(float(row["win"]) for row in negative) if negative else None,
            "mean_net_return": mean(row["net_return"] for row in negative) if negative else None,
            "mean_max_adverse": mean(row["max_adverse"] for row in negative) if negative else None,
        },
    }


def walk_forward_evaluate(samples: list[ForecastSample], sessions: list[date], *, horizon: int,
                          minimum_train_dates=100, calibration_dates=30, test_block_dates=20,
                          include_artifacts=False):
    """Expanding walk-forward; all training/calibration labels must mature before test."""
    if horizon not in (3, 5):
        raise ValueError("horizon must be 3 or 5 sessions")
    ordered_sessions = sorted(set(sessions))
    index = {day: position for position, day in enumerate(ordered_sessions)}
    test_rows, base_rows, momentum_rows, ridge_rows = [], [], [], []
    fold_reports = []
    artifacts = []
    start = minimum_train_dates + 20 + calibration_dates + horizon
    while start < len(ordered_sessions) - horizon:
        calibration_start = start - calibration_dates
        end = min(start + test_block_dates, len(ordered_sessions) - horizon)
        train = [sample for sample in samples if index[sample.exit_date] < calibration_start]
        calibration = [
            sample for sample in samples
            if calibration_start <= index[sample.signal_date] < start and index[sample.exit_date] < start
        ]
        test = [sample for sample in samples if start <= index[sample.signal_date] < end and index[sample.exit_date] < len(ordered_sessions)]
        train_dates = {sample.signal_date for sample in train}
        calibration_dates_seen = {sample.signal_date for sample in calibration}
        minimum_calibration_signal_dates = max(10, min(20, calibration_dates - horizon))
        if (len(train_dates) < minimum_train_dates or len(calibration_dates_seen) < minimum_calibration_signal_dates
                or len(train) < 100 or len(calibration) < 30 or len(test) == 0):
            fold_reports.append({
                "test_from": ordered_sessions[start].isoformat(),
                "test_to": ordered_sessions[end - 1].isoformat() if end > start else None,
                "status": "insufficient",
                "train_count": len(train), "calibration_count": len(calibration), "test_count": len(test),
            })
            start += test_block_dates
            continue
        means, scales = _standardizer(train)
        logistic = _fit_logistic(train, means, scales)
        ridge_return = _fit_ridge(train, means, scales, "net_return")
        ridge_adverse = _fit_ridge(train, means, scales, "max_adverse")
        if logistic is None:
            fold_reports.append({
                "test_from": ordered_sessions[start].isoformat(),
                "test_to": ordered_sessions[end - 1].isoformat() if end > start else None,
                "status": "single_class_training",
                "train_count": len(train), "calibration_count": len(calibration), "test_count": len(test),
            })
            start += test_block_dates
            continue

        cal_logits = [_logit(logistic, sample) for sample in calibration]
        cal_labels = [1.0 if sample.net_return > 0 else 0.0 for sample in calibration]
        calibrator = _fit_calibrator(cal_logits, cal_labels)
        if include_artifacts:
            artifacts.append({
                "schema": "daily-fold-model-v1", "status": "research_only",
                "rules_version": RULES_VERSION, "cost_model_version": COST_MODEL_VERSION,
                "horizon": horizon, "feature_names": list(FEATURE_NAMES),
                "training_manifest": sample_manifest(train),
                "calibration_manifest": sample_manifest(calibration),
                "test_manifest": sample_manifest(test),
                "test_from": ordered_sessions[start].isoformat(),
                "test_to": ordered_sessions[end-1].isoformat(),
                "training_from": min(sample.signal_date for sample in train).isoformat(),
                "training_labels_end": max(sample.exit_date for sample in train).isoformat(),
                "calibration_labels_end": max(sample.exit_date for sample in calibration).isoformat(),
                "logistic": logistic, "ridge_return": ridge_return, "ridge_adverse": ridge_adverse,
                "calibrator": list(calibrator) if calibrator is not None else None,
                "training_parameters": {
                    "logistic_l2": 0.5, "ridge_l2": 1.0, "calibrator_l2": 0.05,
                    "minimum_train_dates": minimum_train_dates,
                    "calibration_dates": calibration_dates, "test_block_dates": test_block_dates,
                },
            })
        training_base_rate = mean(1.0 if sample.net_return > 0 else 0.0 for sample in train)
        training_mean_return = mean(float(sample.net_return) for sample in train)
        for sample in test:
            logit = _logit(logistic, sample)
            probability = _sigmoid(logit)
            if calibrator is not None:
                probability = _sigmoid(calibrator[0] + calibrator[1] * logit)
            common = {
                "symbol": sample.symbol,
                "signal_date": sample.signal_date,
                "win": sample.net_return > 0,
                "net_return": float(sample.net_return),
                "max_adverse": float(sample.max_adverse),
            }
            test_rows.append({**common, "probability": probability})
            base_rows.append({**common, "probability": training_base_rate})
            momentum_rows.append({**common, "momentum_positive": sample.features[1] > 0})
            if ridge_return and ridge_adverse:
                ridge_rows.append({
                    **common,
                    "predicted_net_return": ridge_return["intercept"] + _dot(ridge_return["weights"], _scaled(sample, means, scales)),
                    "predicted_max_adverse": ridge_adverse["intercept"] + _dot(ridge_adverse["weights"], _scaled(sample, means, scales)),
                    "training_mean_return": training_mean_return,
                })
        fold_reports.append({
            "test_from": ordered_sessions[start].isoformat(),
            "test_to": ordered_sessions[end - 1].isoformat(),
            "calibration_from": ordered_sessions[calibration_start].isoformat(),
            "training_labels_end_before": max(sample.exit_date for sample in train).isoformat(),
            "calibration_labels_end_before": max(sample.exit_date for sample in calibration).isoformat(),
            "status": "calibrated" if calibrator else "uncalibrated",
            "train_count": len(train),
            "train_signal_dates": len(train_dates),
            "calibration_count": len(calibration),
            "calibration_signal_dates": len(calibration_dates_seen),
            "test_count": len(test),
            "test_signal_dates": len({sample.signal_date for sample in test}),
            "calibration_parameters": [calibrator[0], calibrator[1]] if calibrator else None,
        })
        start += test_block_dates

    if not test_rows:
        return {
            "status": "insufficient_data",
            "rules_version": RULES_VERSION,
            "cost_model_version": COST_MODEL_VERSION,
            "horizon_sessions": horizon,
            "folds": fold_reports,
            "oos": None,
        }
    uncalibrated_folds = sum(1 for fold in fold_reports if fold["status"] == "uncalibrated")
    test_dates = {row["signal_date"] for row in test_rows}
    oos_metrics = _metrics(test_rows)
    base_metrics = _metrics(base_rows)
    momentum_metrics = _momentum_metrics(momentum_rows)
    ridge_mean_absolute_error = mean(abs(row["predicted_net_return"] - row["net_return"]) for row in ridge_rows) if ridge_rows else None
    baseline_mae = mean(abs(row["training_mean_return"] - row["net_return"]) for row in ridge_rows) if ridge_rows else None
    successful_folds = [fold for fold in fold_reports if fold["status"] in {"calibrated", "uncalibrated"}]
    enough_oos = len(test_dates) >= 60 and len(test_rows) >= 500 and len(successful_folds) >= 3
    calibrated = uncalibrated_folds == 0
    brier_improvement = (
        (base_metrics["brier_score"] - oos_metrics["brier_score"]) / base_metrics["brier_score"]
        if base_metrics["brier_score"] > 0 else None
    )
    return_interval = oos_metrics["mean_net_return_moving_block_bootstrap_95"]
    selected_count = oos_metrics["selected_probability_ge_0_60"]["count"]
    statistical_gate = (
        enough_oos
        and calibrated
        and brier_improvement is not None
        and brier_improvement >= 0.05
        and oos_metrics["ece_10_bins"] is not None
        and oos_metrics["ece_10_bins"] <= 0.05
        and return_interval is not None
        and return_interval[0] > 0
        and selected_count >= 300
    )
    return {
        "status": "RESEARCH_ONLY",
        **({"model_artifacts": artifacts} if include_artifacts else {}),
        "rules_version": RULES_VERSION,
        "cost_model_version": COST_MODEL_VERSION,
        "horizon_sessions": horizon,
        "signal_rule": "feature snapshot after signal_date close; hypothetical entry at next available session open; exit at close on signal_date plus horizon sessions",
        "walk_forward_rule": "expanding training; calibration window immediately before each test block; training and calibration labels must mature before the next window",
        "probability_threshold_for_selected_group": 0.60,
        "oos_signal_dates": len(test_dates),
        "oos_sample_count": len(test_rows),
        "folds": fold_reports,
        "oos": oos_metrics,
        "baselines": {
            "training_base_rate": base_metrics,
            "five_day_momentum_sign": momentum_metrics,
        },
        "ridge_return": {
            "oos_mean_absolute_error": ridge_mean_absolute_error,
            "constant_training_mean_mae": baseline_mae,
            "sample_count": len(ridge_rows),
        },
        "probability_gate": {
            "minimum_oos_dates": 60,
            "minimum_oos_rows": 500,
            "minimum_folds": 3,
            "minimum_selected_probability_ge_0_60": 300,
            "successful_folds": len(successful_folds),
            "meets_minimum_sample_gate": enough_oos,
            "all_folds_calibrated": calibrated,
            "brier_relative_improvement_vs_base_rate": brier_improvement,
            "brier_improved_at_least_5_percent": brier_improvement is not None and brier_improvement >= 0.05,
            "ece_at_most_0_05": oos_metrics["ece_10_bins"] is not None and oos_metrics["ece_10_bins"] <= 0.05,
            "mean_net_return_ci_lower_above_zero": return_interval is not None and return_interval[0] > 0,
            "high_probability_group_sample_count": selected_count,
            "meets_statistical_gate": statistical_gate,
            "point_in_time_and_execution_data_adequate": False,
            "can_publish_probability": False,
            "reason": "研究流程輸出不能直接上線；還需點時資料、來源可得性、公司行動、完整成本與外部審查。",
        },
        "limitations": [
            "此服務只做離線研究，不連接產品 API，也不保存或發布個股預測。",
            "輸入日 K 目前是未調整價，可能受除權息、減資或拆併股影響。",
            "現有歷史日 K 沒有逐列 first_seen_at/available_at/修訂版本。",
            "交易成本是標準比例估算，沒有券商折扣/最低費、法定捨入、價差或滑價。",
            "使用次日開盤價作假設進場；未模擬漲跌停排隊、委託量、成交容量或實際可成交機率，不能視為保證成交。",
            "未提供可靠的 point-in-time 市場基準，因此只與相同樣本的訓練基準率及 5 日動能方向比較。",
        ],
    }
