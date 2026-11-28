"""Release audit never treats an invalid legacy report as qualification."""
import json
from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import call_command

from market.services.research_governance import ResearchGovernance
from market.services.research_registry import ResearchRegistry
from market.services.research_release import audit_release


IDENTITY = {"model_id": "release-fixture", "version": "v1", "horizon": 3}


def report_fixture():
    return {
        "oos_sample_count": 500,
        "oos_signal_dates": 60,
        "folds": [{"status": "calibrated"} for _ in range(3)],
        "baselines": {"training_base_rate": {"count": 500, "brier_score": 0.25}},
        "oos": {
            "count": 500,
            "brier_score": 0.2,
            "ece_10_bins": 0.04,
            "mean_net_return_moving_block_bootstrap_95": [0.01, 0.02],
            "selected_probability_ge_0_60": {"count": 300},
        },
    }


def audit_report(report):
    return audit_release({
        **IDENTITY, "artifact_kind": "evaluation_report", "report": report,
        "artifact_sha256": "a" * 64, "manifest_sha256": "b" * 64,
        "created_at": "2026-11-01T00:00:00+00:00",
    })


@pytest.mark.parametrize("path,value", [
    ((), []),
    (("oos",), None),
    (("baselines",), []),
    (("baselines", "training_base_rate"), None),
    (("folds",), None),
    (("folds",), ["unrecognized record"]),
    (("folds",), [{"status": []}]),
    (("oos", "selected_probability_ge_0_60"), []),
])
def test_invalid_report_shape_fails_closed_without_hiding_the_candidate(path, value):
    report = report_fixture()
    if not path:
        report = value
    else:
        node = report
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    audited = audit_report(report)
    assert audited["reported_statistical_gate_passed"] is False
    assert "invalid_evaluation_report_shape" in audited["blockers"]
    assert audited["servable"] is False


def test_well_formed_metrics_can_pass_only_the_research_gate():
    result = audit_report(report_fixture())
    assert result["reported_statistical_gate_passed"] is True
    assert result["blockers"] == [
        "historical_pit_and_execution_not_certified",
        "sealed_final_holdout_not_certified",
        "production_runtime_and_review_not_approved",
    ]
    assert result["site_recommendation_enabled"] is False
    assert result["servable"] is False


@pytest.mark.parametrize("target", ["oos", "baseline"])
def test_comparable_counts_do_not_accept_json_decimal_counts(target):
    report = report_fixture()
    metrics = report["oos"] if target == "oos" else report["baselines"]["training_base_rate"]
    metrics["count"] = 500.0
    result = audit_report(report)
    assert result["checks"]["comparable_baseline_count"] is False
    assert result["reported_statistical_gate_passed"] is False


def test_readonly_registry_audit_and_rollback_survive_incomplete_legacy_evidence(tmp_path):
    registry = ResearchRegistry(tmp_path / "registry.sqlite3")
    registry.initialize()
    registry.register_report(**IDENTITY, report={"folds": None}, manifest={"data": "fixture"})
    registry.register_report(**{**IDENTITY, "version": "v2"}, report=report_fixture(),
                             manifest={"data": "fixture"})
    ledger = ResearchGovernance(tmp_path / "lifecycle.sqlite3")
    before_registry = registry.path.read_bytes()
    out = StringIO()
    call_command("audit_release_candidates", registry=registry.path, stdout=out)
    data = json.loads(out.getvalue())
    assert data["published_models"] == 0
    assert data["production_predictions_enabled"] is False
    assert [(row["version"], row["reported_statistical_gate_passed"]) for row in data["candidates"]] == [
        ("v1", False), ("v2", True),
    ]
    assert not ledger.path.exists()

    for revision, action in enumerate(("register", "review", "rollback")):
        options = {
            "model_id": IDENTITY["model_id"], "model_version": IDENTITY["version"],
            "horizon": IDENTITY["horizon"], "registry": registry.path,
            "ledger": ledger.path, "action": action, "expected_revision": revision,
        }
        if action == "rollback":
            before_ledger = ledger.path.read_bytes()
            out = StringIO()
            call_command("research_model_lifecycle", stdout=out, **options)
            plan = json.loads(out.getvalue())
            assert plan["dry_run"] is True and plan["allowed"] is True
            assert ledger.path.read_bytes() == before_ledger
        call_command("research_model_lifecycle", stdout=StringIO(), execute=True,
                     request_id=uuid4().hex, **options)
    history = ledger.history()
    assert [event["state"] for event in history] == ["candidate", "rejected", "disabled"]
    assert all(event["servable"] is False for event in history)
    assert registry.path.read_bytes() == before_registry
