from datetime import datetime, timedelta, timezone
from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.services.research_features import ResearchFeatureStore
from market.services.research_news import ResearchNewsStore


NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    result = ResearchFeatureStore(tmp_path / "research.sqlite3")
    result.initialize()
    return result


def save(store, **changes):
    options = dict(exchange="TWSE", symbol="2330", prediction_at=NOW,
                   feature_version="fixture", input_sha256="a"*64, source_cutoff=NOW,
                   features={"score": None, "has_news": False})
    options.update(changes)
    return store.save_feature(**options)


def read(store):
    return store.load_feature(exchange="TWSE", symbol="2330", prediction_at=NOW,
                              feature_version="fixture")


def test_immutable_snapshot_retries_and_conflicts_preserve_original(store):
    assert save(store) is True
    assert save(store) is False
    original = read(store)
    with pytest.raises(ValueError, match="conflicts"):
        save(store, features={"score": "1", "has_news": True})
    with pytest.raises(ValueError, match="conflicts"):
        save(store, input_sha256="b"*64)
    assert read(store) == original
    assert original["features"]["score"] is None


def test_future_input_and_nonfinite_features_never_save(store):
    with pytest.raises(ValueError, match="newer"):
        save(store, source_cutoff=NOW+timedelta(seconds=1))
    with pytest.raises(ValueError):
        save(store, features={"score": float("nan")})
    assert read(store) is None


def test_feature_checksum_detects_changed_database_payload(store):
    save(store)
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_feature_snapshot SET feature_json='{}'")
    with pytest.raises(ValueError, match="checksum"):
        read(store)


def test_build_command_persists_empty_news_as_missing_and_retries(tmp_path):
    path = tmp_path / "research.sqlite3"
    ResearchNewsStore(path).initialize()
    before = path.read_bytes()
    output = StringIO()
    call_command("build_research_features", archive=path, exchange="TWSE", symbols=["2330"],
                 as_of=NOW, stdout=output)
    assert json.loads(output.getvalue())["inserted"] == 0
    assert path.read_bytes() == before
    for expected in (1, 0):
        output = StringIO()
        call_command("build_research_features", archive=path, exchange="TWSE", symbols=["2330"],
                     as_of=NOW, execute=True, stdout=output)
        assert json.loads(output.getvalue())["inserted"] == expected
    saved = ResearchFeatureStore(path).load_feature(
        exchange="TWSE", symbol="2330", prediction_at=NOW, feature_version="news-story-baseline-v3-linked-corrections",
    )
    assert saved["source_cutoff"] is None
    assert saved["features"]["news_score"] is None
    assert saved["features"]["has_eligible_news"] is False
