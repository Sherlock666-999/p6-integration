from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO
import json
from django.core.management import call_command

import pytest

from market.services.research_fundamentals import FundamentalRelease, ResearchFundamentalStore


SEEN = datetime(2026, 11, 19, 12, tzinfo=timezone.utc)


def release(**changes):
    return replace(FundamentalRelease(
        "TWSE", "0050", "fixture", date(2026, 9, 30), "eps", "TWD/share",
        "year_to_date", Decimal("2.5"), SEEN-timedelta(days=1), SEEN, SEEN, "v1",
    ), **changes)


@pytest.fixture
def store(tmp_path):
    result = ResearchFundamentalStore(tmp_path / "research.sqlite3")
    result.initialize()
    return result


def read(store, cutoff=SEEN):
    return store.releases_as_of(exchange="TWSE", symbol="0050", source="fixture",
                                prediction_at=cutoff)


def test_financial_versions_respect_observation_and_do_not_mix_period_basis(store):
    later = SEEN + timedelta(days=1)
    store.append_releases([
        release(),
        release(value=Decimal("1.25"), period_basis="single_period"),
        release(value=Decimal("-0.5"), revision="v2",
                first_seen_at=later, available_at=later),
        release(exchange="TPEX"), release(source="other"),
        release(metric="unknown", value=None, available_at=None),
    ])
    assert read(store, SEEN-timedelta(seconds=1)) == []
    first = {row.period_basis: row.value for row in read(store)}
    assert first == {"single_period": Decimal("1.25"), "year_to_date": Decimal("2.5")}
    revised = {row.period_basis: row.value for row in read(store, later)}
    assert revised["year_to_date"] == Decimal("-0.5")


def test_repeated_release_preserves_first_seen_and_conflict_rolls_back(store):
    assert store.append_releases([release()]) == 1
    assert store.append_releases([release(first_seen_at=SEEN+timedelta(days=2),
                                           available_at=SEEN+timedelta(days=2))]) == 0
    assert read(store)[0].first_seen_at == SEEN
    with pytest.raises(ValueError, match="conflicts"):
        store.append_releases([release(metric="revenue"), release(value=Decimal("3"))])
    assert len(read(store)) == 1


def test_missing_value_remains_null_and_zero_is_preserved(store):
    store.append_releases([release(value=None), release(metric="zero", value=Decimal("0"))])
    assert {row.metric: row.value for row in read(store)} == {"eps": None, "zero": Decimal("0")}


def test_coverage_command_counts_versions_and_periods_without_writing(store):
    store.append_releases([release(), release(metric="unknown", available_at=None)])
    before = store.path.read_bytes()
    output = StringIO()
    call_command("audit_research_fundamentals", archive=store.path, stdout=output)
    row, = json.loads(output.getvalue())["series"]
    assert row["revisions"] == 2
    assert row["periods"] == 1
    assert row["unknown_availability"] == 1
    assert store.path.read_bytes() == before


@pytest.mark.parametrize("changes", [
    {"value": 2.5}, {"value": Decimal("NaN")}, {"period_basis": "unspecified"},
    {"available_at": SEEN-timedelta(seconds=1)}, {"first_seen_at": SEEN.replace(tzinfo=None)},
])
def test_invalid_financial_input_is_atomic(store, changes):
    with pytest.raises(ValueError):
        store.append_releases([release(metric="valid"), release(**changes)])
    assert read(store) == []
