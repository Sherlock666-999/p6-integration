from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D
import json
from io import StringIO

import pytest
from django.core.management import call_command
from market.services.research_registry import ResearchRegistry

from market.services.research_limit_selection import (
    CANDIDATES, backtest_limit_selector, fit_limit_selector, select_limit_candidate,
    validate_saved_selector_report,
)


START = date(2026, 1, 2)
CUTOFF = START + timedelta(days=37)


def comparison():
    rows = []
    for index in range(47):
        outcomes = {}
        for name, profit in zip(CANDIDATES, ("0.01", "0.02", "0.005")):
            value = D(profit)
            outcomes[name] = dict(status="fillable_under_assumption", touched=True,
                conservative_fill_estimate=True, conditional_net_return=value,
                return_per_signal_cash_baseline=value, max_adverse_bound=D("-0.01"),
                optimistic_execution_return_per_signal=value, reason="isolated_fixture")
        outcomes["opening_price_reference"] = deepcopy(outcomes[CANDIDATES[0]])
        day = START + timedelta(days=index)
        rows.append(dict(symbol="TWSE:2330", signal_date=day.isoformat(),
            target_date=(day + timedelta(days=1)).isoformat(), signal_features={"zone_width_fraction": D("0.01")},
            candidates={name: {"limit_price": D("100"), "order_created_at": day.isoformat() + "T20:00:00+08:00",
                              "eligible_start_at": (day + timedelta(days=1)).isoformat() + "T09:00:00+08:00",
                              "valid_until": (day + timedelta(days=1)).isoformat() + "T13:30:00+08:00"}
                        for name in CANDIDATES}, outcomes=outcomes))
    return dict(cutoff="2026-01-01", samples=rows,
        quantile_fits={"TWSE:2330": {"last_training_label": "2025-12-31"}},
        constraints="explicit_unverified_scenario", historical_availability="unverified", cost_profile_version="fixture")


def test_selector_uses_only_mature_prior_labels_and_selects_risk_penalized_value():
    report = backtest_limit_selector(comparison(), evaluation_cutoff=CUTOFF)
    model = report["model"]
    assert model["training_signals"] == 36  # The label maturing on the cutoff is purged.
    assert model["training_labels_end"] < CUTOFF.isoformat()
    assert report["decision_counts"] == {"research_candidate": 10}
    assert {row["selected_candidate"] for row in report["decisions"]} == {"fixed_discount_0_5_percent"}
    estimate = model["groups"]["TWSE:2330|narrow_zone"]["fixed_discount_0_5_percent"]
    assert estimate["utility_mean"] == D("0.015")
    assert estimate["estimated_scenario_fill_frequency"] == 1
    assert report["servable"] is False
    assert report["out_of_sample"]["mean_net_return_per_signal"] == D("0.02")


def test_changing_later_outcomes_cannot_change_frozen_model_or_prior_choices():
    original = comparison()
    changed = deepcopy(original)
    for row in changed["samples"]:
        if row["signal_date"] >= CUTOFF.isoformat():
            for outcome in row["outcomes"].values():
                outcome["conditional_net_return"] = D("-0.5")
                outcome["return_per_signal_cash_baseline"] = D("-0.5")
                outcome["max_adverse_bound"] = D("-0.8")
    first = backtest_limit_selector(original, evaluation_cutoff=CUTOFF)
    second = backtest_limit_selector(changed, evaluation_cutoff=CUTOFF)
    assert first["model"] == second["model"]
    assert [row["selected_candidate"] for row in first["decisions"]] == [row["selected_candidate"] for row in second["decisions"]]
    assert second["out_of_sample"]["mean_net_return_per_signal"] == D("-0.5")


def test_unknown_training_outcomes_and_negative_utility_mean_wait_not_neutral_prediction():
    source = comparison()
    for row in source["samples"]:
        for candidate in CANDIDATES:
            row["outcomes"][candidate]["return_per_signal_cash_baseline"] = None
    report = backtest_limit_selector(source, evaluation_cutoff=CUTOFF)
    assert report["decision_counts"] == {"wait": 10}
    assert report["out_of_sample"]["assumed_fill_count"] == 0
    assert report["out_of_sample"]["mean_net_return_per_signal"] == 0
    assert not any(item["eligible"] for group in report["model"]["groups"].values() for item in group.values())
    negative = comparison()
    for row in negative["samples"]:
        for candidate in CANDIDATES:
            row["outcomes"][candidate]["max_adverse_bound"] = D("-0.1")
    report = backtest_limit_selector(negative, evaluation_cutoff=CUTOFF)
    assert report["decision_counts"] == {"wait": 10}


def test_model_roundtrip_integrity_fallback_and_eligibility_time():
    source = comparison()
    model = fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    model = json.loads(json.dumps(model, default=str))
    args = dict(symbol="TWSE:2330", signal_date=CUTOFF.isoformat(),
        signal_features={"zone_width_fraction": "0.02"}, candidates=source["samples"][37]["candidates"])
    decision = select_limit_candidate(model, **args)
    assert decision["condition_group"] == "TWSE:2330|all"
    assert decision["confidence"] == "待驗證"
    assert decision["actual_fill_probability"] is None
    with pytest.raises(ValueError, match="eligibility"):
        select_limit_candidate(model, **dict(args, signal_date="2026-01-01"))
    model["groups"]["TWSE:2330|all"]["fixed_discount_0_5_percent"]["utility_mean"] = "0.99"
    with pytest.raises(ValueError, match="integrity"):
        select_limit_candidate(model, **args)


def test_selected_candidate_must_keep_legal_decimal_price_and_signal_time_contract():
    source = comparison()
    model = fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    plans = deepcopy(source["samples"][37]["candidates"])
    args = dict(symbol="TWSE:2330", signal_date=CUTOFF.isoformat(),
                signal_features={"zone_width_fraction": "0.01"}, candidates=plans)
    plans["fixed_discount_0_5_percent"]["limit_price"] = 100.0
    with pytest.raises(ValueError, match="Decimal"):
        select_limit_candidate(model, **args)
    plans["fixed_discount_0_5_percent"]["limit_price"] = D("100.1")
    with pytest.raises(ValueError, match="tick"):
        select_limit_candidate(model, **args)
    plans["fixed_discount_0_5_percent"]["limit_price"] = D("100")
    plans["fixed_discount_0_5_percent"]["order_created_at"] = "2026-01-01T20:00:00+08:00"
    with pytest.raises(ValueError, match="signal date"):
        select_limit_candidate(model, **args)


def test_duplicate_symbols_candidate_leakage_and_invalid_feature_cannot_be_silently_used():
    source = comparison()
    source["samples"].append(deepcopy(source["samples"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    source = comparison()
    source["quantile_fits"]["TWSE:2330"]["last_training_label"] = "2026-01-01"
    with pytest.raises(ValueError, match="later labels"):
        fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    source = comparison()
    source["samples"][0]["signal_features"]["zone_width_fraction"] = 0.1
    with pytest.raises(ValueError, match="Decimal"):
        fit_limit_selector(source, evaluation_cutoff=CUTOFF)


def test_saved_report_recomputes_training_and_all_decisions_and_catches_later_tampering():
    source = comparison()
    source["limit_selection"] = backtest_limit_selector(source, evaluation_cutoff=CUTOFF)
    serialized = json.loads(json.dumps(source, default=str))
    result = validate_saved_selector_report(serialized, recompute=True)
    assert result["recomputed_model_verified"] and result["replayed_decisions_verified"]
    assert result["replayed_decision_count"] == 10
    serialized["limit_selection"]["decisions"][-1]["selected_candidate"] = "atr14_zone_upper"
    with pytest.raises(ValueError, match="decisions"):
        validate_saved_selector_report(serialized, recompute=True)


def test_inconsistent_fill_or_adverse_labels_cannot_inflate_training_utility():
    source = comparison()
    source["samples"][0]["outcomes"][CANDIDATES[0]]["conservative_fill_estimate"] = False
    with pytest.raises(ValueError, match="unfilled"):
        fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    source = comparison()
    source["samples"][0]["outcomes"][CANDIDATES[0]]["max_adverse_bound"] = D("0.1")
    with pytest.raises(ValueError, match="adverse"):
        fit_limit_selector(source, evaluation_cutoff=CUTOFF)


def test_complete_negative_regime_does_not_cherry_pick_positive_all_regime_fallback():
    source = comparison()
    template = source["samples"][0]
    source["samples"] = []
    for index in range(72):
        row = deepcopy(template)
        day = START + timedelta(days=index)
        row.update(signal_date=day.isoformat(), target_date=(day + timedelta(days=1)).isoformat())
        if index >= 35:
            row["signal_features"]["zone_width_fraction"] = D("0.02")
            for name in CANDIDATES:
                row["outcomes"][name].update(conditional_net_return=D("-0.01"), return_per_signal_cash_baseline=D("-0.01"))
        source["samples"].append(row)
    cutoff = START + timedelta(days=72)
    model = fit_limit_selector(source, evaluation_cutoff=cutoff)
    plans = deepcopy(template["candidates"])
    for candidate in plans.values():
        candidate.update(order_created_at=cutoff.isoformat() + "T20:00:00+08:00",
                         eligible_start_at=(cutoff + timedelta(days=1)).isoformat() + "T09:00:00+08:00",
                         valid_until=(cutoff + timedelta(days=1)).isoformat() + "T13:30:00+08:00")
    common = dict(symbol="TWSE:2330", signal_date=cutoff.isoformat(), candidates=plans)
    narrow = select_limit_candidate(model, signal_features={"zone_width_fraction": "0.01"}, **common)
    wide = select_limit_candidate(model, signal_features={"zone_width_fraction": "0.02"}, **common)
    assert narrow["decision"] == "research_candidate"
    assert wide["condition_group"] == "TWSE:2330|wide_zone"
    assert wide["decision"] == "wait"


def test_registered_limit_artifact_is_immutable_and_cannot_be_loaded_as_daily_model(tmp_path):
    source = comparison()
    artifact = fit_limit_selector(source, evaluation_cutoff=CUTOFF)
    registry = ResearchRegistry(tmp_path / "registry.sqlite3")
    registry.initialize()
    options = dict(model_id="limit", version="v1", artifact=artifact, manifest={"training": artifact["training_sha256"]})
    assert registry.register_limit_selector(**options) is True
    assert registry.register_limit_selector(**options) is False
    loaded = registry.load_limit_selector(model_id="limit", version="v1")
    assert loaded["model_sha256"] == artifact["model_sha256"]
    assert registry.status()[0]["servable"] is False
    with pytest.raises(ValueError, match="another model kind"):
        registry.load_model(model_id="limit", version="v1", horizon=1)
    with pytest.raises(ValueError, match="different evidence"):
        registry.register_limit_selector(**dict(options, manifest={"training": "different"}))


def test_registration_command_recomputes_before_local_write_and_dry_run_creates_nothing(tmp_path):
    source = comparison()
    source["data_manifest"] = {"schema": "isolated_fixture"}
    source["limit_selection"] = backtest_limit_selector(source, evaluation_cutoff=CUTOFF)
    path = tmp_path / "report.json"
    path.write_text(json.dumps(source, default=str), encoding="utf-8")
    archive = tmp_path / "registry.sqlite3"
    args = dict(report=path, archive=archive, model_id="limit", run_version="v1")
    call_command("register_limit_selector", **args, stdout=StringIO())
    assert not archive.exists()
    output = StringIO()
    call_command("register_limit_selector", **args, execute=True, stdout=output)
    assert json.loads(output.getvalue())["inserted"] is True
    output = StringIO()
    call_command("validate_limit_order_model", report=path, recompute=True, stdout=output)
    assert json.loads(output.getvalue())["replayed_decisions_verified"] is True
