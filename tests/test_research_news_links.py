from dataclasses import replace
from decimal import Decimal
from io import StringIO
import json
from datetime import datetime, timedelta, timezone

import pytest
from django.core.management import call_command

from market.management.commands.research_news_features import Command

from market.services.research_news import NewsObservation, ResearchNewsStore
from market.services.research_news_features import EXPIRED_CORRECTION_VERSION, FEATURE_VERSION, news_features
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


def test_material_correction_can_refresh_an_expired_story_only_when_observed(store):
    old_at = NOW-timedelta(days=9)
    denied_at = NOW-timedelta(days=4)
    published = NOW-timedelta(hours=2)
    old = event(published_at=old_at, first_seen_at=old_at, available_at=old_at, baseline_score=-2)
    denial = event(event_id="denial", source="primary-denial", story_id="denial",
        published_at=denied_at, first_seen_at=denied_at, available_at=denied_at,
        claim_status="denied", baseline_score=None)
    fix = event(event_id="fix", source="primary-correction", story_id="corrected",
        published_at=published, first_seen_at=NOW, available_at=NOW,
        claim_status="corrected", evidence_sha256="d"*64, baseline_score=2)
    observations = [(old, old_at), (denial, denied_at), (fix, NOW)]
    store.append_news([item for item, _ in observations],
        identities=[identity(item, at) for item, at in observations])
    historical = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW-timedelta(seconds=1),
        feature_version=EXPIRED_CORRECTION_VERSION)
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW, feature_version=EXPIRED_CORRECTION_VERSION)
    legacy = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW)
    assert legacy["news_score"] is None and "restored_expired_events" not in legacy
    assert historical["news_score"] is None and historical["restored_expired_events"] == 0
    assert result["restored_expired_events"] == 1
    assert result["independent_events"] == result["eligible_events"] == result["positive_events"] == 1
    assert result["news_score"] == "1"
    assert result["source_cutoff"] == NOW.isoformat(timespec="microseconds")
    ended = news_features(store, exchange="TWSE", symbol="2330", prediction_at=published+timedelta(days=7, seconds=1), feature_version=EXPIRED_CORRECTION_VERSION)
    assert ended["news_score"] is None


@pytest.mark.parametrize("claim,level,digest,verify_withdrawal", [
    ("confirmed", "strong", "d"*64, True),
    ("corrected", "medium", "d"*64, True),
    ("corrected", "strong", "b"*64, True),
    ("corrected", "strong", "d"*64, False),
])
def test_expired_story_without_clear_material_correction_remains_expired(store, claim, level, digest, verify_withdrawal):
    old_at = NOW-timedelta(days=9)
    denied_at = NOW-timedelta(days=4)
    old = event(published_at=old_at, first_seen_at=old_at, available_at=old_at)
    denial = event(event_id="denial", source="primary-denial", story_id="denial",
        published_at=denied_at, first_seen_at=denied_at, available_at=denied_at,
        claim_status="denied", baseline_score=None,
        evidence_level="strong" if verify_withdrawal else "weak")
    fix = event(event_id="fix", source="purported-correction", story_id="correction",
        published_at=NOW, claim_status=claim, evidence_level=level, evidence_sha256=digest, baseline_score=-2)
    observations = [(old, old_at), (denial, denied_at), (fix, NOW)]
    store.append_news([item for item, _ in observations],
        identities=[identity(item, at) for item, at in observations])
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW, feature_version=EXPIRED_CORRECTION_VERSION)
    assert result["eligible_events"] == 0 and result["news_score"] is None



def test_experimental_window_decays_from_correction_not_later_import(store):
    old_at = NOW-timedelta(days=9)
    denied_at = NOW-timedelta(days=4)
    published = NOW-timedelta(days=1)
    old = event(published_at=old_at, first_seen_at=old_at, available_at=old_at)
    denied = event(event_id="deny", story_id="deny", source="primary-denial",
        first_seen_at=denied_at, available_at=denied_at, published_at=denied_at,
        claim_status="retracted", baseline_score=None)
    correction = event(event_id="fix", story_id="fix", source="primary-correction", published_at=published,
        claim_status="corrected", evidence_sha256="d"*64, baseline_score=2)
    today = event(event_id="independent", story_id="independent", published_at=NOW, baseline_score=-2)
    link = [(old, old_at), (denied, denied_at), (correction, NOW)]
    store.append_news([old, denied, correction, today], identities=[identity(item, at) for item, at in link])
    result = news_features(store, exchange="TWSE", symbol="2330", prediction_at=NOW,
        feature_version=EXPIRED_CORRECTION_VERSION)
    assert result["independent_events"] == 2 and result["restored_expired_events"] == 1
    assert abs(Decimal(result["news_score"]) + Decimal(1)/Decimal(3)) < Decimal("1e-27")



def test_readonly_command_opts_in_without_writing_to_archive(store):
    original = store.path.read_bytes()
    args = ("--archive", str(store.path), "--exchange", "TWSE", "--symbols", "2330", "--as-of", NOW.isoformat())
    default_out, experiment_out = StringIO(), StringIO()
    call_command(Command(), *args, stdout=default_out)
    call_command(Command(), *args, "--include-expired-corrections", stdout=experiment_out)
    saved, = json.loads(default_out.getvalue())["features"]
    trial, = json.loads(experiment_out.getvalue())["features"]
    assert saved["feature_version"] == FEATURE_VERSION and "restored_expired_events" not in saved
    assert trial["feature_version"] == EXPIRED_CORRECTION_VERSION and trial["restored_expired_events"] == 0
    assert trial["news_score"] is None and trial["status"] == "research_only"
    assert store.path.read_bytes() == original

def test_structured_details_and_expired_corrections_keep_distinct_versions(store):
    base = dict(exchange="TWSE", symbol="2330", prediction_at=NOW)
    structured = news_features(store, include_event_details=True, **base)
    combined = news_features(store, include_event_details=True, feature_version=EXPIRED_CORRECTION_VERSION, **base)
    assert structured["feature_version"] == "news-story-v4-official-structured"
    assert "restored_expired_events" not in structured
    assert combined["feature_version"] == "news-story-v4-official-structured-expired-corrections"
    assert combined["restored_expired_events"] == 0
    assert combined["event_topic_counts"] == {}
