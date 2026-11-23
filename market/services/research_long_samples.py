"""Join verified immutable PIT features and matured research labels at the ML boundary."""

from datetime import date, datetime, time
from decimal import Decimal
import hashlib
import json

from market.services.research_long_features import FEATURE_VERSION
from market.services.research_long_horizon import FEATURE_NAMES, LongSample
from market.services.research_total_return import LABEL_VERSION, TAIPEI


def long_sample_from_snapshot(snapshot, label):
    """Accept FeatureStore.load_feature and a complete LabelStore payload, not live data."""
    feature = snapshot["features"]
    digest = hashlib.sha256(json.dumps(feature, sort_keys=True, separators=(",", ":"),
                                      allow_nan=False).encode()).hexdigest()
    if (digest != snapshot["feature_sha256"] or feature["input_sha256"] != snapshot["input_sha256"]
            or feature["source_cutoff"] != snapshot["source_cutoff"]):
        raise ValueError("long feature snapshot checksum or manifest mismatch")
    provenance=feature.get('provenance')
    if (not isinstance(provenance,dict) or hashlib.sha256(json.dumps(provenance,sort_keys=True,
            separators=(',',':'),allow_nan=False).encode()).hexdigest()!=feature['input_sha256']):
        raise ValueError('long feature provenance manifest checksum mismatch')
    if (feature.get("status") != "ready_research_features" or feature.get("servable") is not False
            or feature.get("research_only") is not True or feature.get("feature_version") != FEATURE_VERSION
            or feature.get("feature_names") != list(FEATURE_NAMES)):
        raise ValueError("long sample requires complete frozen research features")
    if (label.get("status") != "ready_research_label" or label.get("servable") is not False
            or label.get("research_only") is not True or label.get("label_version") != LABEL_VERSION):
        raise ValueError("long sample requires a complete current-policy research label")
    if (feature["exchange"] != label["exchange"] or feature["symbol"] != label["symbol"]
            or datetime.fromisoformat(feature["as_of"]) != datetime.fromisoformat(label["signal_at"])):
        raise ValueError("long feature and label stock or decision time differ")
    vector = feature["model_vector"]
    if (not isinstance(vector, list) or len(vector) != len(FEATURE_NAMES)
            or any(not isinstance(value, str) or not Decimal(value).is_finite() for value in vector[:3])
            or any(type(value) is not int or value not in {0, 1} for value in vector[3:])):
        raise ValueError("long snapshot requires Decimal text values and integer masks")
    for key in ("net_excess_vs_frictionless_total_return_index", "max_adverse_wealth_bound"):
        if not isinstance(label.get(key), str) or not Decimal(label[key]).is_finite():
            raise ValueError("long label targets require finite Decimal text")
    result = LongSample(feature["exchange"], feature["symbol"], feature["sector_group"],
        label["horizon_sessions"], datetime.fromisoformat(feature["as_of"]),
        datetime.fromisoformat(feature["source_cutoff"]), datetime.fromisoformat(label["available_at"]),
        datetime.combine(date.fromisoformat(label["exit_date"]), time(13, 30), TAIPEI),
        tuple(float(value) for value in vector),
        Decimal(label["net_excess_vs_frictionless_total_return_index"]),
        Decimal(label["max_adverse_wealth_bound"]), snapshot["feature_sha256"], label["input_sha256"],
        label["cost_profile_version"], label["label_version"])
    result.validate()
    return result
