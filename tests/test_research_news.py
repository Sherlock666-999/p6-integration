from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from market.services.research_news import NewsObservation, ResearchNewsStore


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def event(**changes):
    return replace(NewsObservation(
        "TWSE", "2330", "event-1", "story-1", "fixture", "v1", "a"*64, "b"*64,
        NOW-timedelta(days=1), NOW, NOW, "direct", "confirmed", "strong", 1, "rules-fixture",
    ), **changes)


@pytest.fixture
def store(tmp_path):
    archive = ResearchNewsStore(tmp_path / "research.sqlite3")
    archive.initialize()
    return archive


def read(store, cutoff=NOW):
    return store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=cutoff)


def test_news_correction_replaces_old_direction_only_after_observed(store):
    later = NOW + timedelta(hours=1)
    store.append_news([
        event(), event(revision="v2", claim_status="denied", baseline_score=None,
                       first_seen_at=later, available_at=later),
        event(exchange="TPEX"), event(symbol="2603"), event(event_id="unknown", available_at=None),
    ])
    assert read(store, NOW-timedelta(seconds=1)) == []
    assert read(store)[0]["baseline_score"] == 1
    corrected, = read(store, later)
    assert corrected["claim_status"] == "denied"
    assert corrected["baseline_score"] is None


def test_news_retry_and_conflict_preserve_archive(store):
    assert store.append_news([event()]) == 1
    assert store.append_news([event(first_seen_at=NOW+timedelta(days=1),
                                    available_at=NOW+timedelta(days=1))]) == 0
    with pytest.raises(ValueError, match="conflicts"):
        store.append_news([event(event_id="new"), event(evidence_sha256="c"*64)])
    assert len(read(store)) == 1


@pytest.mark.parametrize("changes", [
    {"claim_status": "denied"}, {"baseline_score": True}, {"source_url_sha256": "bad"},
    {"available_at": NOW-timedelta(seconds=1)}, {"evidence_level": "insufficient"},
    {"first_seen_at": NOW.replace(tzinfo=None)},
])
def test_news_metadata_rejects_invalid_direction_and_time_atomically(store, changes):
    with pytest.raises(ValueError):
        store.append_news([event(event_id="valid"), event(**changes)])
    assert read(store) == []
