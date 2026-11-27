"""Research-only story counts and decayed legacy-rule direction features."""

from datetime import datetime, timedelta
from decimal import Decimal, localcontext
import hashlib
import json

from market.services.research_price_store import _utc


FEATURE_VERSION = "news-story-baseline-v3-linked-corrections"


def news_features(store, *, exchange, symbol, prediction_at, window_days=7,
                  half_life_hours=Decimal("24"), include_event_details=False):
    _utc(prediction_at)
    if type(window_days) is not int or not 1 <= window_days <= 30:
        raise ValueError("News window must be 1..30 days")
    if (not isinstance(half_life_hours, Decimal) or not half_life_hours.is_finite()
            or not Decimal("1") <= half_life_hours <= Decimal("8760")):
        raise ValueError("News half-life must be a Decimal between 1 and 8760 hours")
    rows = store.news_as_of(exchange=exchange, symbol=symbol, prediction_at=prediction_at)
    groups = {}
    unknown_publication = 0
    for row in rows:
        if row["published_at"] is None:
            unknown_publication += 1
        groups.setdefault(row["story_id"], []).append(row)
    result = {
        "feature_version": FEATURE_VERSION, "status": "research_only",
        "exchange": exchange, "symbol": symbol, "as_of": _utc(prediction_at),
        "window_days": window_days, "half_life_hours": str(half_life_hours),
        "independent_events": 0, "eligible_events": 0,
        "candidate_story_groups": 0, "unverified_identity_groups": 0,
        "positive_events": 0, "negative_events": 0, "neutral_events": 0,
        "conflicted_events": 0, "withdrawn_events": 0, "unconfirmed_events": 0,
        "indirect_events": 0, "background_events": 0,
        "unknown_publication_rows": unknown_publication,
        "source_count": 0, "news_score": None, "has_eligible_news": False,
        "surprise": None,
        "analysis_versions": sorted({row["analysis_version"] for row in rows}),
        "source_cutoff": max((max(row["available_at"], row.get("association_available_at", row["available_at"])) for row in rows), default=None),
        "input_sha256": hashlib.sha256(json.dumps(
            rows, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
    }
    sources = set()
    weighted = Decimal(0)
    total_weight = Decimal(0)
    directional_totals = {"positive": Decimal(0), "negative": Decimal(0)}
    topic_counts = {}
    with localcontext() as context:
        context.prec = 34
        for events in groups.values():
            published_times = [datetime.fromisoformat(row["published_at"]) for row in events if row["published_at"] is not None]
            if not published_times:
                continue
            published = min(published_times)
            if not prediction_at - timedelta(days=window_days) <= published <= prediction_at:
                continue
            result["candidate_story_groups"] += 1
            sources.update(row["source"] for row in events)
            if any(row["relation"] == "industry" for row in events):
                result["indirect_events"] += 1
            if all(row["relation"] in {"background", "insufficient"} for row in events):
                result["background_events"] += 1
            if all(row["evidence_level"] == "insufficient" for row in events):
                result["unverified_identity_groups"] += 1
                result["unconfirmed_events"] += 1
                continue
            result["independent_events"] += 1
            verified = [row for row in events if row["relation"] == "direct"
                        and row["evidence_level"] in {"strong", "medium"}]
            candidates = [row for row in verified if row["baseline_score"] is not None and row["published_at"] is not None]
            withdrawals = [row for row in verified
                           if row["claim_status"] in {"denied", "retracted"}]
            if withdrawals:
                latest_withdrawal = max(withdrawals, key=lambda row: (row["published_at"] or row["available_at"], row["available_at"]))
                # A newly acquired copy of an old claim must not revive a denied
                # story. Require a later, strong primary factual confirmation.
                clearances = [row for row in candidates if row["evidence_level"] == "strong"
                    and row["claim_status"] in {"confirmed", "corrected"}
                    and row["published_at"] > (latest_withdrawal["published_at"] or latest_withdrawal["available_at"])
                    and row["available_at"] >= latest_withdrawal["available_at"]]
                if not clearances:
                    result["withdrawn_events"] += 1
                    continue
                candidates = clearances
            if not candidates:
                result["unconfirmed_events"] += 1
                if include_event_details and verified:
                    _count_topics(verified, topic_counts)
                continue
            signs = {1 if row["baseline_score"] > 0 else -1 if row["baseline_score"] < 0 else 0
                     for row in candidates}
            if 1 in signs and -1 in signs:
                result["conflicted_events"] += 1
                continue
            # Pick a single strongest observation. More reposts add no weight.
            selected = max(candidates, key=lambda row: (
                row["evidence_level"] == "strong", row["available_at"], row["source"],
            ))
            score = Decimal(selected["baseline_score"]) / Decimal(2)
            age = prediction_at - published
            hours = (Decimal(age.days * 86400 + age.seconds)
                     + Decimal(age.microseconds) / Decimal(1000000)) / Decimal(3600)
            weight = (-Decimal(2).ln() * hours / half_life_hours).exp()
            weighted += score * weight
            total_weight += weight
            result["eligible_events"] += 1
            key = "positive_events" if score > 0 else "negative_events" if score < 0 else "neutral_events"
            result[key] += 1
            if include_event_details:
                _count_topics([selected], topic_counts)
                if score != 0:
                    directional_totals["positive" if score > 0 else "negative"] += abs(score)*weight
        if total_weight:
            result["news_score"] = str(weighted / total_weight)
            result["has_eligible_news"] = True
    result["source_count"] = len(sources)
    if include_event_details:
        result["feature_version"] = "news-story-v4-official-structured"
        result["positive_weighted_score"] = str(directional_totals["positive"])
        result["negative_weighted_score"] = str(directional_totals["negative"])
        result["event_topic_counts"] = dict(sorted(topic_counts.items()))
    return result


def _count_topics(rows, counts):
    for topic in {topic for row in rows for topic in row.get("event_topics", ())}:
        counts[topic] = counts.get(topic, 0) + 1
