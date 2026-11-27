"""PIT coverage gate for the fixed 2330 A/B/C/D short-horizon news experiment."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from market.services.research_news import ResearchNewsStore
from market.services.research_news_capture import JOB, URL
from market.services.research_news_features import news_features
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


def audit(root, *, cutoff=None):
    root = Path(root).resolve()
    cutoff = cutoff or datetime.now(timezone.utc)
    if cutoff > datetime.now(timezone.utc):
        raise ValueError("Use actual research time or a past cutoff")
    news = ResearchNewsStore(root / "v3-news-observations.sqlite3")
    predictions = ResearchShadowStore(root / "v3-prospective-predictions.sqlite3")
    outcomes = ResearchShadowOutcomeStore(root / "v3-shadow-outcomes.sqlite3")
    captures = capture_history(news, cutoff) if news.path.is_file() else {}
    prediction_rows = predictions.history(as_of=cutoff, limit=1000) if predictions.path.is_file() else []
    if len(prediction_rows) == 1000:
        raise ValueError("Prediction archive bound reached; inspect a bounded cohort before evaluating")
    outcome_rows = outcomes.snapshot(as_of=cutoff) if outcomes.path.is_file() else []
    latest_outcomes = {}
    for envelope in outcome_rows:
        item = envelope["record"]
        checksum = item["prediction_sha256"]
        if checksum not in latest_outcomes or revision_order(item) > revision_order(latest_outcomes[checksum]):
            latest_outcomes[checksum] = item
    by_signal = {}
    for envelope in prediction_rows:
        record = envelope["record"]
        if (record["exchange"], record["symbol"]) != ("TWSE", "2330"):
            continue
        key = (record["horizon"], record["signal_at"])
        by_signal.setdefault(key, []).append(envelope)
    summaries = {}
    for horizon in (3, 5):
        exclusions = Counter()
        signals = []
        news_and_label = 0
        for (h, signal_text), variants in sorted(by_signal.items()):
            if h != horizon:
                continue
            signal = datetime.fromisoformat(signal_text)
            frame = feature_evidence(news, captures, signal)
            candidates = [latest_outcomes.get(v["record_sha256"]) for v in variants]
            compatible = [r for r in candidates if r and r["status"] == "settled_research"
                          and r["eligible_for_target_matched_research_evaluation"] is True
                          and r.get("prediction_target_compatibility") == "matched_absolute_cash_v1"
                          and not r.get("not_original_live_prediction", False)]
            reasons = []
            if frame["features"] is None:
                reasons.append("missing_point_in_time_news_bulletin")
            if not compatible:
                reasons.append("no_mature_target_matched_cash_label")
            else:
                labels = {sha(r["label"]) for r in compatible}
                if len(labels) != 1:
                    reasons.append("conflicting_cash_label_for_same_signal")
            if not reasons:
                news_and_label += 1
            # No existing short-daily PIT adapter emits a full A/B control
            # snapshot. Do not treat a partial price-only input as both arms.
            reasons.append("point_in_time_full_non_news_control_not_connected")
            exclusions.update(reasons)
            signals.append(dict(signal_at=signal_text, prediction_variants=len(variants),
                news_status=frame["status"], news_sha256=frame.get("sha256"),
                mature_target_matched=bool(compatible), missing=reasons))
        summaries[str(horizon)] = dict(unique_signal_dates=len(signals), news_and_mature_label_dates=news_and_label,
            exclusion_counts=dict(exclusions), signals=signals,
            matched_samples=0, fit_calls=0, metrics=None)
    return dict(schema="p4-news-matched-coverage-v1", status="blocked_data", scope="TWSE:2330",
        checked_at=_utc(cutoff), observed_official_bulletin_dates=sorted(captures),
        all_source_coverage="unknown", arms=ARMS, horizons=summaries,
        primary_blockers=["no_qualified_matched_cohort", "point_in_time_full_non_news_control_not_connected"],
        fit_calls=0, mysql_writes=0, requests=0, research_only=True, servable=False)
