from datetime import date
from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_registry import ResearchRegistry
from market.services.research_predictions import ResearchPredictionStore


@pytest.fixture
def setup(tmp_path):
    registry = ResearchRegistry(tmp_path / "registry.sqlite3")
    registry.initialize()
    artifact = {
        "schema": "daily-fold-model-v1", "status": "research_only", "horizon": 3,
        "feature_names": list(FEATURE_NAMES), "test_from": "2026-01-01", "test_to": "2026-01-30",
        "training_labels_end": "2025-11-30", "calibration_labels_end": "2025-12-31",
        "logistic": {"intercept": 0, "weights": [0]*7, "means": [0]*7, "scales": [1]*7},
        "calibrator": [0, 1], "ridge_return": None, "ridge_adverse": None,
        **{key: {"count": 100, "input_sha256": "a"*64}
           for key in ("training_manifest", "calibration_manifest", "test_manifest")},
    }
    registry.register_model(model_id="fixture", version="v1", horizon=3,
                            artifact=artifact, manifest={"data": "fixture"})
    store = ResearchPredictionStore(tmp_path / "predictions.sqlite3")
    store.initialize()
    request = dict(exchange="TWSE", symbol="2330", model_id="fixture", version="v1",
                   horizon=3, signal_date=date(2026, 1, 2), features=dict.fromkeys(FEATURE_NAMES, 0))
    return registry, store, request


def test_replay_is_immutable_and_keeps_historical_availability_limitation(setup):
    registry, store, request = setup
    inserted, record = store.save_replay(registry, **request)
    assert inserted is True
    assert record["mode"] == "historical_replay"
    assert record["input_availability_status"] == "historical_availability_unverified"
    assert record["output"]["probability"] == "0.5"
    assert record["servable"] is False
    assert store.save_replay(registry, **request)[0] is False
    changed = {**request, "features": {**request["features"], FEATURE_NAMES[0]: 1}}
    with pytest.raises(ValueError, match="different input"):
        store.save_replay(registry, **changed)
    assert len(store.replays()) == 1


def test_replay_checksum_detects_changed_database_record(setup):
    registry, store, request = setup
    store.save_replay(registry, **request)
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_prediction_record SET record_json='{}'")
    with pytest.raises(ValueError, match="checksum"):
        store.replays()


def test_replay_command_uses_registered_model_and_explicit_features(setup, tmp_path):
    registry, store, request = setup
    features = tmp_path / "features.json"
    features.write_text(json.dumps(request["features"]), encoding="utf-8")
    output = StringIO()
    call_command(
        "replay_research_prediction", registry=registry.path, archive=store.path,
        exchange="TWSE", symbol="2330", model_id="fixture", run_version="v1", horizon=3,
        signal_date=request["signal_date"], features=features, execute=True, stdout=output,
    )
    assert json.loads(output.getvalue())["inserted"] is True
    assert store.replays()[0]["record"]["mode"] == "historical_replay"


def test_history_filters_company_market_and_actual_recording_time(setup):
    from datetime import datetime,timedelta,timezone
    registry,store,request=setup
    store.save_replay(registry,**request)
    now=datetime.now(timezone.utc)+timedelta(seconds=1)
    query=dict(exchange="TWSE",symbol="2330",horizon=3,prediction_at=now)
    assert len(store.history(**query))==1
    assert store.history(**dict(query,exchange="TPEX"))==[]
    assert store.history(**dict(query,symbol="2882"))==[]
    assert store.history(**dict(query,prediction_at=datetime(2026,1,3,tzinfo=timezone.utc)))==[]
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_prediction_record SET record_json='{}'")
    with pytest.raises(ValueError,match="integrity"):
        store.history(**query)
