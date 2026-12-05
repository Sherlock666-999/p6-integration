"""Research-only v3 T+1 candidate-price learner.

The incumbent v2 artifact and runtime remain untouched. This challenger
separates fill probability from conditional return and drawdown, and lets the
model score the effective legal discount for each existing candidate price.
"""
from __future__ import annotations

from math import isfinite, log1p

import numpy as np
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

from market.services import research_2330_adaptive_price as v2

SCHEMA = "2330-adaptive-price-policy-v3"
MODEL_FAMILIES = ("ridge_v3", "logistic_regression", "lightgbm", "xgboost")
BASE_FEATURE_NAMES = (
    "daily_return_1d",
    "daily_return_5d",
    "daily_return_20d",
    "daily_volatility_20d",
    "daily_sma20_gap",
    "daily_volume_log_ratio",
    "daily_volume_missing",
    "market_return_1d",
    "market_return_5d",
    "market_return_20d",
    "market_volatility_20d",
    "market_sma20_gap",
    "market_drawdown_20d",
    "stock_drawdown_20d",
    "relative_strength_1d",
    "relative_strength_5d",
    "relative_strength_20d",
    "stock_market_volatility_ratio",
    "stock_momentum_acceleration",
    "market_momentum_acceleration",
    "stock_open_gap",
    "opening_minute_range",
    "opening_minute_return",
    "opening_gap_volatility_ratio",
    "opening_range_volatility_ratio",
    "opening_volume_log_ratio_20d",
    "opening_volume_history_missing",
    "prior_market_stress",
    "prior_stock_stress",
    "opening_shock",
)
ACTION_FEATURE_NAMES = ("candidate_discount_bps", "candidate_discount_to_volatility")
FEATURE_NAMES = BASE_FEATURE_NAMES + ACTION_FEATURE_NAMES

RISK_PENALTY = 0.5
MIN_PREDICTED_FILL_PROBABILITY = 0.05
PRICE_BINS = (25.0, 75.0, 150.0)
PAYOFF_SHRINKAGE = 25.0

CONFIGS = {
    "ridge_v3": {"alpha": 20.0},
    "logistic_regression": {"C": 0.1, "max_iter": 500, "class_weight": None},
    "lightgbm": {
        "n_estimators": 100,
        "learning_rate": 0.03,
        "max_depth": 3,
        "num_leaves": 7,
        "min_child_samples": 40,
        "reg_lambda": 10.0,
        "verbosity": -1,
        "random_state": 42,
        "n_jobs": 1,
    },
    "xgboost": {
        "n_estimators": 100,
        "max_depth": 2,
        "learning_rate": 0.03,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "min_child_weight": 20.0,
        "reg_lambda": 10.0,
        "tree_method": "hist",
        "eval_metric": "logloss",
        "random_state": 42,
        "n_jobs": 1,
        "verbosity": 0,
    },
}


class _ConstantHead:
    def __init__(self, value):
        self.value = float(value)

    def predict(self, matrix):
        return np.full(len(matrix), self.value, dtype=float)

    def predict_proba(self, matrix):
        value = min(1.0, max(0.0, self.value))
        return np.column_stack((np.full(len(matrix), 1.0 - value), np.full(len(matrix), value)))


def make_base_features(features, *, opening_volume_ratio, opening_volume_history_missing):
    """Build the close-known plus T+1 09:00-observable feature vector."""
    daily_vol = float(features["daily_volatility_20d"])
    market_vol = float(features["market_volatility_20d"])
    if not isfinite(daily_vol) or daily_vol < 0 or not isfinite(market_vol) or market_vol < 0:
        raise ValueError("Invalid realized volatility")
    volume_ratio = max(0.0, float(features["daily_volume_ratio"]))
    market_return_1d = float(features["market_return_1d"])
    market_return_5d = float(features["market_return_5d"])
    market_return_20d = float(features["market_return_20d"])
    stock_return_1d = float(features["daily_return_1d"])
    stock_return_5d = float(features["daily_return_5d"])
    stock_return_20d = float(features["daily_return_20d"])
    open_gap = float(features["stock_open_gap"])
    opening_range = float(features["opening_minute_range"])
    output = {
        "daily_return_1d": stock_return_1d,
        "daily_return_5d": stock_return_5d,
        "daily_return_20d": stock_return_20d,
        "daily_volatility_20d": daily_vol,
        "daily_sma20_gap": float(features["daily_sma20_gap"]),
        "daily_volume_log_ratio": log1p(min(volume_ratio, 100.0)),
        "daily_volume_missing": float(features["daily_volume_missing"]),
        "market_return_1d": market_return_1d,
        "market_return_5d": market_return_5d,
        "market_return_20d": market_return_20d,
        "market_volatility_20d": market_vol,
        "market_sma20_gap": float(features["market_sma20_gap"]),
        "market_drawdown_20d": float(features["market_drawdown_20d"]),
        "stock_drawdown_20d": float(features["stock_drawdown_20d"]),
        "relative_strength_1d": stock_return_1d - market_return_1d,
        "relative_strength_5d": stock_return_5d - market_return_5d,
        "relative_strength_20d": stock_return_20d - market_return_20d,
        "stock_market_volatility_ratio": daily_vol / max(market_vol, 1e-5),
        "stock_momentum_acceleration": stock_return_5d - stock_return_20d / 4.0,
        "market_momentum_acceleration": market_return_5d - market_return_20d / 4.0,
        "stock_open_gap": open_gap,
        "opening_minute_range": opening_range,
        "opening_minute_return": float(features["opening_minute_return"]),
        "opening_gap_volatility_ratio": open_gap / max(daily_vol, 1e-5),
        "opening_range_volatility_ratio": opening_range / max(daily_vol, 1e-5),
        "opening_volume_log_ratio_20d": log1p(min(max(0.0, float(opening_volume_ratio)), 100.0)),
        "opening_volume_history_missing": float(bool(opening_volume_history_missing)),
        "prior_market_stress": float(bool(features["prior_market_stress"])),
        "prior_stock_stress": float(bool(features["prior_stock_stress"])),
        "opening_shock": float(bool(features["opening_shock"])),
    }
    if tuple(output) != BASE_FEATURE_NAMES:
        raise ValueError("T+1 feature contract changed")
    if any(not isfinite(value) for value in output.values()):
        raise ValueError("Nonfinite T+1 feature")
    return output


def candidate_features(base_features, reference, limit):
    reference = float(reference)
    limit = float(limit)
    if not isfinite(reference) or not isfinite(limit) or reference <= 0 or limit <= 0 or limit > reference:
        raise ValueError("Invalid legal T+1 candidate limit")
    discount = (reference - limit) / reference * 10000.0
    volatility_bps = max(1.0, float(base_features["daily_volatility_20d"]) * 10000.0)
    result = dict(base_features)
    result["candidate_discount_bps"] = discount
    result["candidate_discount_to_volatility"] = discount / volatility_bps
    if tuple(result) != FEATURE_NAMES or any(not isfinite(float(value)) for value in result.values()):
        raise ValueError("Candidate price feature contract changed")
    return np.asarray([result[name] for name in FEATURE_NAMES], dtype=np.float64), result


def _price_bin(discount_bps):
    for index, edge in enumerate(PRICE_BINS):
        if float(discount_bps) < edge:
            return index
    return len(PRICE_BINS)


def _constant_probability(labels):
    values = np.asarray(labels, dtype=float)
    return (float(values.sum()) + 0.5) / (len(values) + 1.0)


def _fit_classifier(family, matrix, labels, alpha):
    labels = np.asarray(labels, dtype=int)
    probability = _constant_probability(labels)
    if len(labels) < 2 or len(np.unique(labels)) < 2:
        return _ConstantHead(probability)
    if family == "ridge_v3":
        return Ridge(alpha=alpha).fit(matrix, labels.astype(float))
    if family == "logistic_regression":
        return LogisticRegression(**CONFIGS[family]).fit(matrix, labels)
    if family == "lightgbm":
        return LGBMClassifier(**CONFIGS[family]).fit(matrix, labels)
    if family == "xgboost":
        return XGBClassifier(**CONFIGS[family]).fit(matrix, labels)
    raise ValueError("Unknown model family")


def _fit_regressor(family, matrix, labels, alpha, fallback):
    labels = np.asarray(labels, dtype=float)
    if len(labels) < 30:
        return _ConstantHead(fallback)
    if family == "ridge_v3":
        return Ridge(alpha=alpha).fit(matrix, labels)
    if family == "lightgbm":
        return LGBMRegressor(**CONFIGS[family]).fit(matrix, labels)
    if family == "xgboost":
        return XGBRegressor(**CONFIGS[family]).fit(matrix, labels)
    raise ValueError("This family uses the logistic payoff table")


def fit_bundle(family, matrix, filled, wins, nets, risks, discounts):
    """Fit fill, conditional win, return and adverse-risk heads on training only."""
    if family not in MODEL_FAMILIES:
        raise ValueError("Unregistered model family")
    matrix = np.asarray(matrix, dtype=np.float64)
    filled = np.asarray(filled, dtype=int)
    wins = np.asarray(wins, dtype=int)
    nets = np.asarray(nets, dtype=float)
    risks = np.asarray(risks, dtype=float)
    discounts = np.asarray(discounts, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != len(FEATURE_NAMES) or len(matrix) != len(filled):
        raise ValueError("Invalid training matrix")
    if not len(matrix) or len(nets) != int(filled.sum()) or len(wins) != len(nets) or len(risks) != len(nets):
        raise ValueError("Training labels are not aligned")
    if family in ("ridge_v3", "logistic_regression"):
        scaler = StandardScaler().fit(matrix)
        matrix_fit = scaler.transform(matrix)
    else:
        scaler = None
        matrix_fit = matrix
    alpha = CONFIGS["ridge_v3"]["alpha"]
    fill_head = _fit_classifier(family, matrix_fit, filled, alpha)
    filled_matrix = matrix_fit[filled == 1]
    win_head = _fit_classifier(family, filled_matrix, wins, alpha)
    bundle = {"family": family, "scaler": scaler, "fill_head": fill_head, "win_head": win_head}
    if family == "logistic_regression":
        global_gain = float(np.mean(nets[nets > 0])) if np.any(nets > 0) else 0.0
        global_loss = float(np.mean(nets[nets <= 0])) if np.any(nets <= 0) else 0.0
        global_risk = float(np.mean(risks)) if len(risks) else 0.0
        tables = {}
        for price_bin in range(len(PRICE_BINS) + 1):
            mask = np.asarray([_price_bin(value) == price_bin for value in discounts[filled == 1]])
            bin_nets = nets[mask]
            bin_risks = risks[mask]
            gain_values = bin_nets[bin_nets > 0]
            loss_values = bin_nets[bin_nets <= 0]
            gain = float(np.mean(gain_values)) if len(gain_values) else global_gain
            loss = float(np.mean(loss_values)) if len(loss_values) else global_loss
            risk = float(np.mean(bin_risks)) if len(bin_risks) else global_risk
            weight = len(bin_nets) / (len(bin_nets) + PAYOFF_SHRINKAGE)
            tables[price_bin] = {
                "mean_win_net": weight * gain + (1.0 - weight) * global_gain,
                "mean_loss_net": weight * loss + (1.0 - weight) * global_loss,
                "mean_risk": weight * risk + (1.0 - weight) * global_risk,
                "filled_rows": int(len(bin_nets)),
            }
        bundle["payoff_by_price_bin"] = tables
    else:
        net_fallback = float(np.mean(nets)) if len(nets) else 0.0
        risk_fallback = float(np.mean(risks)) if len(risks) else 0.0
        bundle["net_head"] = _fit_regressor(family, filled_matrix, nets, alpha, net_fallback)
        bundle["risk_head"] = _fit_regressor(family, filled_matrix, risks, alpha, risk_fallback)
    return bundle


def predict_bundle(bundle, matrix, discounts):
    matrix = np.asarray(matrix, dtype=np.float64)
    discounts = np.asarray(discounts, dtype=float)
    family = bundle["family"]
    model_matrix = bundle["scaler"].transform(matrix) if bundle["scaler"] is not None else matrix

    def probability(head, values):
        if hasattr(head, "predict_proba"):
            raw = head.predict_proba(values)[:, -1]
        else:
            raw = head.predict(values)
        return np.clip(np.asarray(raw, dtype=float), 0.0, 1.0)

    p_fill = probability(bundle["fill_head"], model_matrix)
    p_win = probability(bundle["win_head"], model_matrix)
    if family == "logistic_regression":
        net_conditional = np.asarray([
            p_win[index] * bundle["payoff_by_price_bin"][_price_bin(discount)]["mean_win_net"]
            + (1.0 - p_win[index]) * bundle["payoff_by_price_bin"][_price_bin(discount)]["mean_loss_net"]
            for index, discount in enumerate(discounts)
        ], dtype=float)
        risk_conditional = np.asarray([
            bundle["payoff_by_price_bin"][_price_bin(discount)]["mean_risk"] for discount in discounts
        ], dtype=float)
    else:
        net_conditional = np.asarray(bundle["net_head"].predict(model_matrix), dtype=float)
        risk_conditional = np.asarray(bundle["risk_head"].predict(model_matrix), dtype=float)
    net_conditional = np.clip(net_conditional, -0.50, 0.50)
    risk_conditional = np.clip(risk_conditional, 0.0, 0.50)
    expected_net = p_fill * net_conditional
    expected_risk = p_fill * risk_conditional
    utility = expected_net - RISK_PENALTY * expected_risk
    return {
        "p_fill": p_fill,
        "p_win_given_fill": p_win,
        "net_given_fill": net_conditional,
        "risk_given_fill": risk_conditional,
        "expected_net_per_signal": expected_net,
        "expected_risk_per_signal": expected_risk,
        "utility_per_signal": utility,
    }


def selection_gate(prediction):
    return bool(
        prediction["p_fill"] >= MIN_PREDICTED_FILL_PROBABILITY
        and prediction["p_win_given_fill"] > 0.50
        and prediction["net_given_fill"] > 0.0
        and prediction["expected_net_per_signal"] > 0.0
        and prediction["utility_per_signal"] > 0.0
    )


def environment_versions():
    import lightgbm
    import sklearn
    import xgboost

    return {
        "numpy": np.__version__,
        "scikit_learn": sklearn.__version__,
        "lightgbm": lightgbm.__version__,
        "xgboost": xgboost.__version__,
    }
