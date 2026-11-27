"""Re-evaluate reported P2 research gates; summary metrics never authorize production."""

from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json


POLICY_VERSION = "v3-reported-gates-v2"
POLICY = {"minimum_oos_dates": 60, "minimum_oos_rows": 500, "minimum_folds": 3,
          "minimum_selected_rows": 300, "brier_improvement": "0.05", "maximum_ece": "0.05"}
POLICY_SHA256 = hashlib.sha256(json.dumps(POLICY, sort_keys=True).encode()).hexdigest()


def number(value):
    if type(value) not in (str, int, float):
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        return None
    return result if result.is_finite() and (not result or abs(result.adjusted())<=100) else None


def _evaluation_sections(report):
    """Missing sections provide no evidence; invalid shapes are incompatible."""
    if not isinstance(report, dict):
        return None
    oos = report.get("oos", {})
    baselines = report.get("baselines", {})
    folds = report.get("folds", [])
    if (not isinstance(oos, dict) or not isinstance(baselines, dict)
            or not isinstance(folds, list)
            or any(not isinstance(row, dict) or not isinstance(row.get("status", ""), str)
                   for row in folds)):
        return None
    baseline = baselines.get("training_base_rate", {})
    selected = oos.get("selected_probability_ge_0_60", {})
    if not isinstance(baseline, dict) or not isinstance(selected, dict):
        return None
    return oos, baseline, folds, selected


def audit_release(run):
    """This artifact format has no sealed-holdout/PIT/production review contract.

    Recompute the existing research threshold from metrics instead of trusting its
    boolean flags. A pass is only a reported-statistics pass, never publish approval.
    Skip incompatible report shapes, without breaking reviews of other candidates
    or preventing operators from disabling the incompatible candidate.
    """
    checks = {}
    is_evaluation = run["artifact_kind"] == "evaluation_report" and run["horizon"] in {3, 5}
    report = run["report"]
    sections = _evaluation_sections(report) if is_evaluation else None
    if sections is not None:
        oos, baseline, fold_rows, selected_metrics = sections
        count, dates = report.get("oos_sample_count"), report.get("oos_signal_dates")
        folds = [row for row in fold_rows if row.get("status") in {"calibrated", "uncalibrated"}]
        checks["sample_size"] = type(count) is int and count>=500 and type(dates) is int and dates>=60 and len(folds)>=3
        checks["all_folds_calibrated"] = bool(folds) and all(row["status"] == "calibrated" for row in folds)
        comparable_counts = (count, oos.get("count"), baseline.get("count"))
        checks["comparable_baseline_count"] = (
            all(type(value) is int for value in comparable_counts)
            and comparable_counts[0] == comparable_counts[1] == comparable_counts[2])
        observed, base = number(oos.get("brier_score")), number(baseline.get("brier_score"))
        with localcontext() as context:
            context.prec=34
            checks["brier_improvement"] = (observed is not None and base is not None and 0<=observed<=1 and 0<base<=1
                                             and (base-observed)/base>=Decimal("0.05"))
        ece = number(oos.get("ece_10_bins"))
        checks["calibration_ece"] = ece is not None and 0<=ece<=Decimal("0.05")
        interval = oos.get("mean_net_return_moving_block_bootstrap_95")
        lower, upper = (list(map(number,interval)) if isinstance(interval,list) and len(interval)==2 else [None,None])
        checks["positive_dependent_return_interval"] = lower is not None and upper is not None and 0<lower<=upper
        selected = selected_metrics.get("count")
        checks["selected_sample_size"] = type(selected) is int and type(count) is int and 300<=selected<=count
    reported_pass = bool(checks) and all(checks.values())
    blockers = [key for key, value in checks.items() if not value]
    if not checks:
        blockers.append("invalid_evaluation_report_shape" if is_evaluation
                        else "no_linked_complete_evaluation_for_this_artifact")
    blockers.extend(["historical_pit_and_execution_not_certified", "sealed_final_holdout_not_certified",
                     "production_runtime_and_review_not_approved"])
    if run["artifact_kind"] == "fold_model_json":
        blockers.append("frozen_historical_fold_is_not_a_live_model")
    return {key: run[key] for key in ("model_id", "version", "horizon", "artifact_kind", "artifact_sha256", "manifest_sha256", "created_at")} | {
        "policy_version": POLICY_VERSION, "policy_sha256": POLICY_SHA256, "checks": checks,
        "reported_statistical_gate_passed": reported_pass, "blockers": blockers,
        "validation_status": "research_only", "predictive_edge_verified": False,
        "site_recommendation_enabled": False, "servable": False}
