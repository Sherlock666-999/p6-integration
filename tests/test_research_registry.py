from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.services.research_registry import ResearchRegistry
from market.services.research_model_artifacts import predict_fold_artifact
from market.services.daily_forecast_research import FEATURE_NAMES
from datetime import date


@pytest.fixture
def registry(tmp_path):
    result = ResearchRegistry(tmp_path / "registry.sqlite3")
    result.initialize()
    return result


def register(registry, **changes):
    options = dict(model_id="fixture", version="v1", horizon=3,
                   report={"oos": {"samples": 0}}, manifest={"data": "fixture"})
    options.update(changes)
    return registry.register_report(**options)


def test_registry_is_immutable_and_reports_are_never_servable(registry):
    assert register(registry) is True
    assert register(registry) is False
    with pytest.raises(ValueError, match="different evidence"):
        register(registry, report={"oos": {"samples": 1}})
    run, = registry.status()
    assert run["status"] == "research_only"
    assert run["artifact_kind"] == "evaluation_report"
    assert run["servable"] is False


def test_tampered_report_or_manifest_fails_integrity_check(registry):
    register(registry)
    with registry._connect("rw") as connection:
        connection.execute("UPDATE research_model_run SET manifest_json='{}'")
    with pytest.raises(ValueError, match="integrity"):
        registry.status()


def test_status_command_discloses_no_serving_model(registry):
    register(registry)
    output = StringIO()
    call_command("model_registry_status", archive=registry.path, stdout=output)
    result = json.loads(output.getvalue())
    assert result["production_predictions_enabled"] is False
    assert result["runs"][0]["servable"] is False
    assert "report" not in result["runs"][0]


def test_register_command_parses_real_arguments_and_preserves_report_kind(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "reports": {str(h): {"horizon_sessions": h, "cost_model_version": "fixture"} for h in (3, 5)},
        "source_names": ["fixture"], "series_adjusted": False,
        "data_quality_by_horizon": {"3": {}, "5": {}},
    }), encoding="utf-8")
    archive = tmp_path / "registry.sqlite3"
    output = StringIO()
    call_command("register_research_report", "--archive", str(archive), "--report", str(report),
                 "--run-version", "fixture-v1", "--execute", stdout=output)
    assert json.loads(output.getvalue())["inserted"] == 2
    assert {run["artifact_kind"] for run in ResearchRegistry(archive).status()} == {"evaluation_report"}


@pytest.mark.parametrize("changes", [
    {"horizon": True}, {"horizon": 2}, {"manifest": {}},
    {"report": {"brier": float("inf")}},
])
def test_registry_invalid_inputs_cannot_create_run(registry, changes):
    with pytest.raises(ValueError):
        register(registry, **changes)
    assert registry.status() == []


def fold():
    return {
        "schema": "daily-fold-model-v1", "status": "research_only",
        "horizon": 3, "feature_names": list(FEATURE_NAMES),
        "test_from": "2026-11-01", "test_to": "2026-11-30",
        "training_labels_end": "2026-10-01", "calibration_labels_end": "2026-10-31",
        "logistic": {"intercept": 0, "weights": [0]*7, "means": [0]*7, "scales": [1]*7},
        "ridge_return": None, "ridge_adverse": None, "calibrator": [0, 1],
        **{key: {"count": 100, "input_sha256": "a"*64}
           for key in ("training_manifest", "calibration_manifest", "test_manifest")},
    }


def test_registered_model_reloads_parameters_and_remains_research_only(registry):
    options = dict(model_id="fixture-model", version="v1", horizon=3,
                   artifact=fold(), manifest={"data": "fixture"})
    assert registry.register_model(**options) is True
    assert registry.register_model(**options) is False
    loaded = registry.load_model(model_id="fixture-model", version="v1", horizon=3)
    result = predict_fold_artifact(loaded, features=dict.fromkeys(FEATURE_NAMES, 0),
                                  signal_date=date(2026, 11, 2))
    assert result["probability"] == 0.5
    assert registry.status()[0]["servable"] is False
    assert registry.status()[0]["artifact_kind"] == "fold_model_json"


def test_evaluation_cannot_be_loaded_as_a_model_and_missing_manifests_are_rejected(registry):
    register(registry)
    with pytest.raises(ValueError, match="evaluation report"):
        registry.load_model(model_id="fixture", version="v1", horizon=3)
    artifact = fold()
    del artifact["training_manifest"]
    with pytest.raises(ValueError, match="sample manifests"):
        registry.register_model(model_id="model", version="v1", horizon=3,
                                artifact=artifact, manifest={"data": "fixture"})
    assert len(registry.status()) == 1


def test_fold_registration_command_saves_only_valid_models(tmp_path):
    report = tmp_path / "export.json"
    report.write_text(json.dumps({
        "data_manifest": {"schema": "fixture"},
        "reports": {"3": {"model_artifacts": [fold()]}},
    }), encoding="utf-8")
    path = tmp_path / "registry.sqlite3"
    output = StringIO()
    call_command("register_fold_models", archive=path, report=report,
                 run_version="fixture", execute=True, stdout=output)
    assert json.loads(output.getvalue())["inserted"] == 1
    assert ResearchRegistry(path).status()[0]["artifact_kind"] == "fold_model_json"


def test_fold_dryrun_validates_manifests_before_creating_registry(tmp_path):
    from django.core.management.base import CommandError
    artifact = fold()
    del artifact["test_manifest"]
    report = tmp_path / "export.json"
    report.write_text(json.dumps({
        "data_manifest": {"schema": "fixture"},
        "reports": {"3": {"model_artifacts": [artifact]}},
    }), encoding="utf-8")
    archive = tmp_path / "absent.sqlite3"
    with pytest.raises(CommandError, match="Invalid fold"):
        call_command("register_fold_models", archive=archive, report=report,
                     run_version="fixture", dry_run=True, stdout=StringIO())
    assert not archive.exists()
