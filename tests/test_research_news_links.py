from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from market.services.research_news import NewsObservation, ResearchNewsStore
from market.services.research_news_features import news_features
from market.services.research_news_links import NewsIdentity


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def event(**changes):
    return replace(NewsObservation("TWSE", "2330", "first", "story-a", "official", "v1", "a"*64, "b"*64,
        NOW-timedelta(days=1), NOW, NOW, "direct", "confirmed", "strong", 1, "fixture"), **changes)


def identity(item, at=NOW):
    return NewsIdentity(item.exchange, item.symbol, item.event_id, item.source, "original_resource", "c"*64, at)


@pytest.fixture
def store(tmp_path):
    result = ResearchNewsStore(tmp_path / "news.sqlite3")
    result.initialize()
    return result


def test_association_is_known_only_later_and_does_not_rewrite_old_observations(store):
    first = event()
    copies = [event(event_id=f"copy-{i}", source=f"media-{i}", story_id=f"story-{i}") for i in range(10)]
    store.append_news([first, *copies])
    original = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW)
    later = NOW+timedelta(hours=1)
    store.append_news([], identities=[identity(row, later) for row in (first, *copies)])
    historical = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW)
    current = news_features(store, exchange="TWSE", symbol="2330", prediction_at=later)
    assert historical == original
    assert historical["independent_events"] == 11
    assert current["independent_events"] == 1
    assert current["source_count"] == 11
    assert current["source_cutoff"] == later.isoformat(timespec="microseconds")
    assert current["input_sha256"] != historical["input_sha256"]
    raw = store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=later, resolve_stories=False)
    assert len({row["story_id"] for row in raw}) == 11
    store.append_news([], identities=[identity(row, later+timedelta(hours=1)) for row in (first, *copies)])
    assert news_features(store, exchange="TWSE", symbol="2330", prediction_at=later) == current
    with store._connect("ro") as connection:
        assert connection.execute("SELECT count(*) FROM research_news_story_link").fetchone()[0] == 10


def test_association_never_crosses_market_or_company_and_is_atomic(store):
    first, other = event(), event(symbol="2618", event_id="other")
    store.append_news([first, other], identities=[identity(first), identity(other)])
    with store._connect("ro") as connection:
        assert connection.execute("SELECT count(*) FROM research_news_story_link").fetchone()[0] == 0
    with pytest.raises(ValueError, match="endpoint"):
        store.append_news([event(event_id="new")], identities=[identity(event(event_id="missing"))])
    assert len(store.news_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW)) == 1
    with pytest.raises(ValueError, match="endpoint"):
        store.append_news([], identities=[identity(first, NOW-timedelta(seconds=1))])


def test_later_copy_cannot_revive_denied_claim_but_new_primary_confirmation_can(store):
    first = event()
    denied_at = NOW+timedelta(hours=1)
    denial = event(event_id="denial", source="correction", story_id="different",
        published_at=denied_at, first_seen_at=denied_at, available_at=denied_at,
        claim_status="denied", baseline_score=None)
    copy_at = NOW+timedelta(hours=2)
    copy = event(event_id="copy", source="media", story_id="third", first_seen_at=copy_at, available_at=copy_at)
    store.append_news([first, denial, copy], identities=[identity(first), identity(denial, denied_at), identity(copy, copy_at)])
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=copy_at)
    assert result["withdrawn_events"] == 1
    assert result["news_score"] is None
    confirmed_at = NOW+timedelta(hours=3)
    confirmed = event(event_id="confirmed", source="new-primary", story_id="fourth", published_at=confirmed_at,
        first_seen_at=confirmed_at, available_at=confirmed_at)
    store.append_news([confirmed], identities=[identity(confirmed, confirmed_at)])
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=confirmed_at)
    assert result["withdrawn_events"] == 0
    assert result["eligible_events"] == 1


def test_metadata_groups_do_not_falsely_count_as_verified_independent_events(store):
    store.append_news([event(claim_status="unknown", evidence_level="insufficient", baseline_score=None)])
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW)
    assert result["candidate_story_groups"] == 1
    assert result["unverified_identity_groups"] == 1
    assert result["independent_events"] == 0
    assert result["news_score"] is None


def test_unknown_publication_of_verified_denial_still_withdraws_known_old_claim(store):
    first = event()
    later = NOW+timedelta(hours=1)
    denial = event(event_id="unknown-publication", source="official-correction", story_id="different",
        published_at=None, first_seen_at=later, available_at=later, claim_status="denied", baseline_score=None)
    store.append_news([first, denial], identities=[identity(first), identity(denial, later)])
    assert news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW)["eligible_events"] == 1
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=later)
    assert result["unknown_publication_rows"] == 1
    assert result["withdrawn_events"] == 1
    assert result["news_score"] is None
