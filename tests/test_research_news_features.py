from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from market.services.research_news import NewsObservation, ResearchNewsStore
from market.services.research_news_features import news_features


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def event(**changes):
    return replace(NewsObservation(
        "TWSE", "2330", "event-1", "story-1", "fixture", "v1", "a"*64, "b"*64,
        NOW-timedelta(hours=24), NOW, NOW, "direct", "confirmed", "strong", 2, "fixture",
    ), **changes)


@pytest.fixture
def store(tmp_path):
    archive = ResearchNewsStore(tmp_path / "research.sqlite3")
    archive.initialize()
    return archive


def features(store, cutoff=NOW):
    return news_features(store, exchange="TWSE", symbol="2330", prediction_at=cutoff)


def test_reposts_do_not_increase_event_count_or_score(store):
    store.append_news([event()])
    first = features(store)
    store.append_news([event(source=f"media-{i}") for i in range(10)])
    repeated = features(store)
    assert first["independent_events"] == repeated["independent_events"] == 1
    assert first["news_score"] == repeated["news_score"] == "1"
    assert repeated["eligible_events"] == 1
    assert repeated["source_count"] == 11


def test_denial_removes_prior_direction_at_its_available_time(store):
    later = NOW+timedelta(hours=1)
    store.append_news([event(), event(source="correction", claim_status="denied",
        baseline_score=None, first_seen_at=later, available_at=later)])
    assert features(store)["positive_events"] == 1
    result = features(store, later)
    assert result["withdrawn_events"] == 1
    assert result["news_score"] is None
    assert result["has_eligible_news"] is False


def test_conflicting_verified_sources_remain_conflicted(store):
    store.append_news([event(), event(source="contrary", baseline_score=-2)])
    result = features(store)
    assert result["conflicted_events"] == 1
    assert result["eligible_events"] == 0
    assert result["news_score"] is None


def test_no_news_expiry_and_unknown_publication_preserve_missing_state(store):
    assert features(store)["news_score"] is None
    store.append_news([
        event(published_at=NOW-timedelta(days=8)),
        event(event_id="unknown", story_id="unknown", published_at=None),
    ])
    result = features(store)
    assert result["independent_events"] == 0
    assert result["unknown_publication_rows"] == 1
    assert result["news_score"] is None
    assert result["surprise"] is None


def test_decayed_score_uses_one_weight_per_story(store):
    store.append_news([
        event(), event(event_id="negative", story_id="negative", baseline_score=-2,
                       published_at=NOW),
    ])
    result = features(store)
    assert result["positive_events"] == result["negative_events"] == 1
    assert abs(Decimal(result["news_score"]) + Decimal(1)/Decimal(3)) < Decimal("1e-27")
    assert result["eligible_events"] == 2


def test_verified_zero_score_has_eligible_news_and_neutral_count(store):
    store.append_news([event(baseline_score=0)])
    result = features(store)
    assert result["has_eligible_news"] is True
    assert result["neutral_events"] == 1
    assert Decimal(result["news_score"]) == 0
    assert result["analysis_versions"] == ["fixture"]


@pytest.mark.parametrize("half_life", [0, Decimal("0"), Decimal("NaN"), Decimal("10000")])
def test_invalid_decay_parameters_fail(store, half_life):
    with pytest.raises(ValueError):
        news_features(store, exchange="TWSE", symbol="2330",
                      prediction_at=NOW, half_life_hours=half_life)
