"""PIT coverage gate for the fixed 2330 A/B/C/D short-horizon news experiment."""
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

from market.services.daily_forecast_research import ForecastSample
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_news import ResearchNewsStore
from market.services.research_news_cash_inputs import observed_signals, realized_cash, validate_profiles
from market.services.research_news_capture import JOB, URL
from market.services.research_news_features import news_features
from market.services.research_news_controls import control_evidence
from market.services.research_news_study import (
    EVALUATION_LOCK, START, TRAIN_END, TRAIN_LOCK, evaluate, study_plan, vectors,
)
from market.services.research_price_store import _utc
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_models import check_sha, sha
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore, revision_order
from market.services.research_total_return import TAIPEI

ARMS = {
    "A": "market_and_stock_prices",
    "B": "A_plus_point_in_time_technical_institutional_and_fundamental",
    "C": "B_plus_keyword_news_counts_and_missingness",
    "D": "B_plus_structured_news_events",
}


def capture_history(news, cutoff):
    with news._connect("ro") as connection:
        records = connection.execute(
            "SELECT finished_at,result_json FROM research_job_run WHERE job_key=? "
            "AND status='committed' AND finished_at<=? ORDER BY rowid LIMIT 2001", (JOB, _utc(cutoff))
        ).fetchall()
    if len(records) > 2000:
        raise ValueError("Official news capture history exceeds research budget")
    by_date = {}
    for finished, raw in records:
        report = json.loads(raw)
        available = datetime.fromisoformat(finished)
        day = available.astimezone(TAIPEI).date().isoformat()
        if (report["source_url"] != URL or report["scope"] != "TWSE:2330"
                or report["available_at"] != finished or report["report_date"] != day
                or report["observation_scope"] != "published_official_bulletin_snapshot_only"
                or report["full_news_coverage_verified"] is not False
                or not _utc(datetime.fromisoformat(report["received_at"])) <= finished):
            raise ValueError("Official news capture metadata is inconsistent")
        check_sha(report["response_sha256"])
        by_date.setdefault(day, report)
    return by_date


def feature_evidence(news, captures, signal):
    date_key = signal.astimezone(TAIPEI).date().isoformat()
    capture = captures.get(date_key)
    if capture is None or datetime.fromisoformat(capture["available_at"]) > signal:
        return dict(status="no_same_day_verified_bulletin", features=None)
    features = {str(days): news_features(news, exchange="TWSE", symbol="2330", prediction_at=signal,
        window_days=days, include_event_details=True) for days in (1, 3, 7)}
    source_cutoff = max([capture["available_at"]] +
                        [f["source_cutoff"] for f in features.values() if f["source_cutoff"]])
    if source_cutoff > _utc(signal):
        raise ValueError("A news feature uses a future acquisition")
    evidence = dict(status="observed_bulletin_partial_scope", features=features, as_of=_utc(signal),
        source_cutoff=source_cutoff, official_response_sha256=capture["response_sha256"],
        official_scoped_events=capture["scoped_events"], all_source_coverage="unknown")
    return dict(evidence, sha256=sha(evidence))


def audit(root, *, cutoff=None, evaluate_frozen=False, cost_profiles=()):
    root = Path(root).resolve()
    cutoff = cutoff or datetime.now(timezone.utc)
    if cutoff.utcoffset() is None or cutoff > datetime.now(timezone.utc):
        raise ValueError("Use actual research time or a past cutoff")
    validate_profiles(cost_profiles)
    plan = study_plan()
    evaluate_now = evaluate_frozen and cutoff >= EVALUATION_LOCK
    if evaluate_now:
        cutoff = EVALUATION_LOCK
    news = ResearchNewsStore(root / "v3-news-observations.sqlite3")
    predictions = ResearchShadowStore(root / "v3-prospective-predictions.sqlite3")
    outcomes = ResearchShadowOutcomeStore(root / "v3-shadow-outcomes.sqlite3")
    captures = capture_history(news, cutoff) if news.path.is_file() else {}
    observed = set(observed_signals(root, cutoff))
    prediction_rows = predictions.history(as_of=cutoff, limit=1000) if predictions.path.is_file() else []
    if len(prediction_rows) == 1000:
        raise ValueError("Prediction archive bound reached; inspect a bounded cohort before evaluating")
    outcome_rows = outcomes.snapshot(as_of=cutoff, max_records=4000) if outcomes.path.is_file() else []
    latest_outcomes = {}
    for envelope in outcome_rows:
        item = envelope["record"]
        checksum = item["prediction_sha256"]
        if checksum not in latest_outcomes or revision_order(item) > revision_order(latest_outcomes[checksum]):
            latest_outcomes[checksum] = item
    by_signal = {}
    for envelope in prediction_rows:
        record = envelope["record"]
        if ((record["exchange"], record["symbol"]) != ("TWSE", "2330")
                or record.get("mode") != "prospective_shadow"):
            continue
        key = (record["horizon"], record["signal_at"])
        by_signal.setdefault(key, []).append(envelope)
    all_signals = sorted(observed | {signal for _, signal in by_signal})
    summaries = {}
    calendar = ResearchCalendarStore(root / "v3-calendar-observations.sqlite3")
    sessions = []
    if evaluate_now and calendar.path.is_file():
        sessions = calendar.sessions_as_of(exchange="TWSE", since=START, until=EVALUATION_LOCK.date(),
                                           prediction_at=TRAIN_LOCK)["sessions"]
    controls = {}
    for horizon in (3, 5):
        exclusions = Counter()
        signals = []
        news_and_label = 0
        matched = []
        for signal_text in all_signals:
            variants = by_signal.get((horizon, signal_text), ())
            signal = datetime.fromisoformat(signal_text)
            signal_day = signal.astimezone(TAIPEI).date()
            if signal_text not in controls:
                identities = [v["record"] for period in (3, 5)
                              for v in by_signal.get((period, signal_text), ())]
                controls[signal_text] = (feature_evidence(news, captures, signal),
                                         control_evidence(root, signal, identities))
            frame, control = controls[signal_text]
            candidates = [latest_outcomes.get(v["record_sha256"]) for v in variants]
            compatible = [r for r in candidates if r and r["status"] == "settled_research"
                          and r["eligible_for_target_matched_research_evaluation"] is True
                          and r.get("prediction_target_compatibility") == "matched_absolute_cash_v1"
                          and not r.get("not_original_live_prediction", False)]
            reasons = []
            if frame["features"] is None:
                reasons.append("missing_point_in_time_news_bulletin")
            label_cutoff = min(cutoff, TRAIN_LOCK) if signal_day <= TRAIN_END else cutoff
            label, missing_cash = (realized_cash(root, signal, horizon, label_cutoff, cost_profiles)
                                   if signal_text in observed else (None, ["missing_natural_daily_feature_snapshot"]))
            reasons.extend(missing_cash)
            if not reasons:
                news_and_label += 1
            reasons.extend(control["missing"])
            if not reasons and label is not None:
                entry = date.fromisoformat(label["entry_date"])
                exit_date = date.fromisoformat(label["exit_date"])
                known_at = datetime.fromisoformat(label["available_at"])
                outcome_values = tuple(Decimal(label[field]) for field in (
                    "net_total_return", "gross_total_return", "max_adverse_wealth_bound"))
                if not all(value.is_finite() for value in outcome_values) or not (
                    signal_day < entry <= exit_date <= known_at.astimezone(TAIPEI).date()
                    and known_at <= cutoff
                ):
                    raise ValueError("P4 outcome dates or amounts are inconsistent")
                matched.append(dict(
                    sample=ForecastSample("2330", signal_day, entry, exit_date, (), *outcome_values),
                    label_known_at=known_at, vectors=vectors(control, frame["features"]),
                    structured=any(f["eligible_events"] or f["event_topic_counts"] for f in frame["features"].values()),
                    evidence_sha256=sha(dict(control=control["sha256"], news=frame["sha256"], label=label))))
            exclusions.update(reasons)
            signals.append(dict(signal_at=signal_text, prediction_variants=len(variants),
                news_status=frame["status"], news_sha256=frame.get("sha256"),
                control_sha256=control.get("sha256"), ttm_margin_status=control.get("ttm_margin_status"),
                mature_target_matched=label is not None, saved_prediction_label_count=len(compatible),
                natural_feature_snapshot=signal_text in observed, missing=reasons))
        comparison = (evaluate(matched, sessions) if evaluate_now and sessions else
                      dict(status="blocked_official_split_calendar" if evaluate_now else
                           "awaiting_frozen_observation_window" if evaluate_frozen else "preflight",
                           metrics=None, fit_calls=0))
        summaries[str(horizon)] = dict(unique_signal_dates=len(signals), news_and_mature_label_dates=news_and_label,
            exclusion_counts=dict(exclusions), signals=signals,
            matched_samples=len(matched), matched_evidence_sha256=sha([r["evidence_sha256"] for r in matched]),
            **comparison)
    fits = sum(item["fit_calls"] for item in summaries.values())
    blockers = sorted({reason for item in summaries.values() for reason in item["exclusion_counts"]})
    return dict(schema="p4-news-matched-coverage-v3", status="evaluated_research" if fits else "blocked_data",
        scope="TWSE:2330",
        checked_at=_utc(cutoff), observed_official_bulletin_dates=sorted(captures),
        all_source_coverage="unknown", arms=ARMS, plan=plan, plan_sha256=sha(plan), horizons=summaries,
        cost_periods=[dict(version=p.version, valid_from=p.valid_from.isoformat(),
                           valid_through=p.valid_through.isoformat(), tick_rule=p.tick_rule_version)
                      for p in cost_profiles],
        primary_blockers=blockers or (["frozen_forward_study_not_evaluated"] if not fits else []),
        fit_calls=fits, mysql_writes=0, requests=0, research_only=True, servable=False)
