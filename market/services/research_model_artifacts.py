"""Validate and evaluate locally generated JSON fold artifacts in research mode."""

from datetime import date
import math

from market.services.daily_forecast_research import FEATURE_NAMES, _sigmoid


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Artifact numbers must be finite")
    return value


def _model_value(model, inputs):
    dimension = len(FEATURE_NAMES)
    for key in ("weights", "means", "scales"):
        if not isinstance(model.get(key), list) or len(model[key]) != dimension:
            raise ValueError("Artifact model dimensions do not match feature schema")
        for value in model[key]:
            _number(value)
    if any(scale <= 0 for scale in model["scales"]):
        raise ValueError("Artifact scales must be positive")
    value = _number(model["intercept"]) + sum(
        weight * ((inputs[index]-model["means"][index])/model["scales"][index])
        for index, weight in enumerate(model["weights"])
    )
    return _number(value)


def predict_fold_artifact(artifact, *, features, signal_date):
    if artifact.get("schema") != "daily-fold-model-v1" or artifact.get("status") != "research_only":
        raise ValueError("Unsupported research artifact schema or status")
    if artifact.get("feature_names") != list(FEATURE_NAMES) or set(features) != set(FEATURE_NAMES):
        raise ValueError("Artifact feature schema mismatch")
    if type(artifact.get("horizon")) is not int or artifact["horizon"] not in {3, 5}:
        raise ValueError("Unsupported artifact horizon")
    start = date.fromisoformat(artifact["test_from"])
    end = date.fromisoformat(artifact["test_to"])
    if type(signal_date) is not date or not start <= signal_date <= end:
        raise ValueError("Signal date falls outside the frozen fold")
    if (date.fromisoformat(artifact["training_labels_end"]) >= start
            or date.fromisoformat(artifact["calibration_labels_end"]) >= start):
        raise ValueError("Artifact labels overlap the prediction window")
    inputs = [_number(features[name]) for name in FEATURE_NAMES]
    logit = _model_value(artifact["logistic"], inputs)
    calibrator = artifact["calibrator"]
    if calibrator is not None:
        if not isinstance(calibrator, list) or len(calibrator) != 2:
            raise ValueError("Invalid artifact calibrator")
        logit = _number(calibrator[0]) + _number(calibrator[1])*logit
    result = {
        "status": "research_only", "horizon": artifact["horizon"],
        "probability": _sigmoid(_number(logit)), "servable": False,
        "expected_net_return": None, "predicted_max_adverse": None,
    }
    for name, key in (("ridge_return", "expected_net_return"),
                      ("ridge_adverse", "predicted_max_adverse")):
        if artifact.get(name) is not None:
            result[key] = _model_value(artifact[name], inputs)
    return result
