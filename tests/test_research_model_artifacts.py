from datetime import date

import pytest

from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_model_artifacts import predict_fold_artifact


def artifact():
    model = {"intercept": 0, "weights": [1]+[0]*6, "means": [2]+[0]*6, "scales": [2]+[1]*6}
    return {
        "schema": "daily-fold-model-v1", "status": "research_only", "horizon": 3,
        "feature_names": list(FEATURE_NAMES), "test_from": "2026-11-01", "test_to": "2026-11-30",
        "training_labels_end": "2026-10-01", "calibration_labels_end": "2026-10-31",
        "logistic": model, "ridge_return": model, "ridge_adverse": None, "calibrator": [0, 1],
    }


def test_known_standardization_and_linear_models_are_reproduced():
    inputs = {name: 0 for name in FEATURE_NAMES}
    inputs[FEATURE_NAMES[0]] = 2
    result = predict_fold_artifact(artifact(), features=inputs, signal_date=date(2026, 11, 2))
    assert result["probability"] == 0.5
    assert result["expected_net_return"] == 0
    assert result["predicted_max_adverse"] is None
    assert result["servable"] is False


@pytest.mark.parametrize("change", ["future_labels", "zero_scale", "nan_weight", "feature_order"])
def test_corrupt_or_leaking_artifacts_are_rejected(change):
    model = artifact()
    if change == "future_labels":
        model["calibration_labels_end"] = "2026-11-01"
    elif change == "zero_scale":
        model["logistic"]["scales"][0] = 0
    elif change == "nan_weight":
        model["logistic"]["weights"][0] = float("nan")
    else:
        model["feature_names"] = list(reversed(FEATURE_NAMES))
    with pytest.raises(ValueError):
        predict_fold_artifact(model, features=dict.fromkeys(FEATURE_NAMES, 0),
                              signal_date=date(2026, 11, 2))
