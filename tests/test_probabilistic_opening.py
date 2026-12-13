import json
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from django.test import Client, override_settings

from market.services.probabilistic_core import opening_forecast
from market.services.probabilistic_opening import (
    TW, VERSION, capture_comparison, compare_folds, estimate, features, prior_session, read_comparison,
)
from market.services.probabilistic_registry import ForecastRegistry, digest


def parent(day, target):
    def stamp(h):
        return datetime.combine(day, time(h), TW)

    snapshot = {"daily": [["TWSE", "2330", "D", "TWSEOfficialDailyOpenData",
                           *[stamp(h).isoformat() for h in (9, 14, 15, 15)],
                           "private-revision", "101", "105", "99", "100", 12000]]}
    return dict(symbol="2330", market="TWSE", forecast_type="opening", track="prospective",
                target_session=target.isoformat(), data_cutoff=stamp(20), as_of=stamp(20),
                generated_at=stamp(20), model_version="frozen", input_snapshot=snapshot,
                input_snapshot_hash=digest(snapshot), forecast={"reference": 100, "predicted_open": 100})


def test_estimate_uses_prior_ohlc_and_allows_real_zero():
    x, y = features([101, 105, 99, 100]), features([99, 105, 99, 104])
    rows = [dict(gap=0, x=x, returns={}) for _ in range(60)]
    rows += [dict(gap=-.02, x=y, returns={}) for _ in range(20)]
    original = opening_forecast(Decimal("100"), rows)
    assert original["predicted_open"] == 100
    assert original["opening_direction"]["flat"] == .75
    assert estimate(rows, x, 100)["predicted_open"] == 100
    assert estimate(rows, y, 100)["predicted_open"] == 98
    with pytest.raises(ValueError):
        estimate(rows[:79], y, 100)


def test_purge_does_not_learn_from_test_or_embargo():
    rows = [dict(date=f"{i:03}", pos=i, x=(0, 0, 0), gap=.01 if i < 80 else -.09)
            for i in range(91)]
    result, = compare_folds(rows, [dict(start="090", end="090", fold=1)])
    assert (result["train"], result["test"]) == (80, 1)
    assert result["metrics"]["conditional"]["mae"] == pytest.approx(.10)


@pytest.mark.parametrize("idx,value", [(1, "2603"), (3, "unknown"), (7, "2026-12-10T21:00:00+08:00"),
                                       (9, "107"), (8, "")])
def test_invalid_daily_proof_rejected(idx, value, tmp_path):
    day = datetime(2026, 12, 10).date()
    record = parent(day, day + timedelta(days=1))
    record["input_snapshot"]["daily"][0][idx] = value
    record["input_snapshot_hash"] = digest(record["input_snapshot"])
    row = ForecastRegistry(tmp_path/"test.db").append(record)
    with pytest.raises(ValueError):
        prior_session(row)


def test_separate_research_ledger_no_backfill_or_cross_instrument(tmp_path):
    now = datetime.now(timezone.utc)
    day = now.astimezone(TW).date()
    yesterday = day - timedelta(days=1)
    registry = ForecastRegistry(tmp_path/"forecasts.sqlite3")
    old = registry.append(parent(yesterday - timedelta(days=1), yesterday))
    latest = registry.append(parent(yesterday, day + timedelta(days=1)))
    model = dict(version=VERSION, created_at=now.isoformat(), base_sha256="frozen",
                 last_label_date=(day - timedelta(days=2)).isoformat(),
                 rows=[dict(x=[0, 0, 0], gap=.01, date=(day - timedelta(days=i+2)).isoformat())
                       for i in range(80)],
                 folds=[dict(test=2, metrics={"conditional": {"mae": .02}, "v1": {"mae": .01}})])
    path = tmp_path/f"2330-{VERSION}.json"
    path.write_text(json.dumps(dict(sha256=digest(model), model=model)))
    assert capture_comparison(tmp_path, old) is None
    result = capture_comparison(tmp_path, latest)
    assert capture_comparison(tmp_path, latest)["forecast_id"] == result["forecast_id"]
    assert read_comparison(tmp_path, latest, now - timedelta(seconds=1)) is None
    assert read_comparison(tmp_path, old, datetime.now(timezone.utc)) is None
    assert len(registry.list("2330", "TWSE")) == 2
    with override_settings(PROBABILISTIC_CORE_ROOT=tmp_path):
        client = Client()
        response = client.get("/api/v4/forecasts/2330/?view=summary", secure=True)
        assert b"private-revision" not in response.content
        payload = response.json()
        assert payload["forecasts"]["opening"]["forecast"]["predicted_open"] == 100
        context = payload["opening_context"]
        assert context["comparison"]["forecast"]["predicted_open"] == 101
        assert context["comparison"]["servable"] is False
        assert context["daily"]["previous"]["close"] == "100"
        assert client.get("/api/v4/forecasts/2603/?view=summary", secure=True).json()["opening_context"] == {}
    model["rows"][0]["gap"] = .05
    path.write_text(json.dumps(dict(sha256="changed", model=model)))
    with pytest.raises(ValueError):
        capture_comparison(tmp_path, latest)
