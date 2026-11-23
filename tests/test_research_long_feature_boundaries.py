"""Synthetic retained archives for the long-feature session and policy boundary."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json

import pytest

from market.services.research_corporate_actions import CorporateAction
from market.services.research_features import ResearchFeatureStore
from market.services.research_long_features import FEATURE_VERSION, build_long_features
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_samples import long_sample_from_snapshot
from market.services.research_long_training import _samples
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_shadow_inputs import build_shadow_input, validate_shadow_input
from market.services.research_total_return import LABEL_VERSION, TAIPEI
from tests.test_research_long_features import fixture


LEGACY_FEATURE_VERSION = "long-pit-components-v2-diagnostics"


def price_rows(args):
    return args["prices"].as_of(exchange="TWSE", symbol="2330", timeframe="D", source="fixture-raw",
        start_at=args["prediction_at"]-timedelta(days=200), prediction_at=args["prediction_at"])


def replace_price_archive(args, tmp_path, rows):
    archive = ResearchPriceStore(tmp_path / "retained-prices.sqlite3")
    archive.initialize()
    # PriceObservation's general archive format permits arbitrary daily windows;
    # consumers must validate retained rows before dropping their timestamps.
    archive.append(rows)
    return {**args, "prices": archive}


@pytest.mark.parametrize("problem", ["partial_close", "late_open", "cross_day"])
def test_retained_daily_bar_must_cover_one_complete_session(tmp_path, problem):
    args, *_ = fixture(tmp_path)
    rows = price_rows(args)
    # An interior session keeps a next-day end available at the same signal.
    row = rows[-3]
    if problem == "partial_close":
        invalid = replace(row, bar_end_at=row.bar_start_at+timedelta(minutes=1))
    elif problem == "late_open":
        invalid = replace(row, bar_start_at=row.bar_start_at+timedelta(minutes=1))
    else:
        invalid = replace(row, bar_end_at=row.bar_end_at+timedelta(days=1),
                          first_seen_at=row.first_seen_at+timedelta(days=1),
                          available_at=row.available_at+timedelta(days=1))
    rows[-3] = invalid
    retained = replace_price_archive(args, tmp_path, rows)
    before = retained["prices"].path.read_bytes()
    with pytest.raises(ValueError, match="complete same-day daily bar"):
        build_long_features(**retained)
    assert retained["prices"].path.read_bytes() == before


@pytest.mark.parametrize("start_hour, end_time, utc_timestamps", [
    (0, time(13, 30), False), (9, time(13, 30), False),
    (0, time(13, 30), True), (9, time(15), True),
])
def test_complete_midnight_and_market_open_daily_bars_remain_compatible(tmp_path, start_hour, end_time, utc_timestamps):
    args, *_ = fixture(tmp_path)
    expected = build_long_features(**args)["model_vector"]
    rows = []
    for row in price_rows(args):
        day = row.bar_start_at.astimezone(TAIPEI).date()
        start = datetime.combine(day, time(start_hour), TAIPEI)
        end = datetime.combine(day, end_time, TAIPEI)
        if utc_timestamps:
            start, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        rows.append(replace(row, bar_start_at=start, bar_end_at=end))
    retained = replace_price_archive(args, tmp_path, rows)
    result = build_long_features(**retained)
    assert result["status"] == "ready_research_features"
    assert result["model_vector"] == expected
    shadow = build_shadow_input(retained["prices"], retained["calendars"], exchange="TWSE", symbol="2330",
                                source="fixture-raw", signal_at=args["prediction_at"])
    assert shadow["status"] == "ready"
    validate_shadow_input(shadow)


def holding_weekend(result):
    first = datetime.fromisoformat(result["provenance"]["price_window"]["expected_sessions"][0]).date()
    day = first+timedelta(days=1)
    while day.weekday() != 5:
        day += timedelta(days=1)
    return day


def append_action(args, *, day, kind, factor="1", cash="0", available=None):
    observed = available or args["prediction_at"]
    action = CorporateAction("TWSE", "2330", "fixture-actions", "additional-event", day, kind,
        Decimal(factor), Decimal(cash), observed, observed, observed, "v1")
    args["actions"].append_actions([action])
    return action


@pytest.mark.parametrize("kind, factor, cash", [
    ("unmodeled", "1", "0"), ("cash_dividend", "1", "2"), ("split", "2", "0"),
    ("cash_capital_reduction", "0.5", "1"), ("combined", "2", "1"),
])
def test_known_non_session_holder_action_blocks_long_vector(tmp_path, kind, factor, cash):
    args, *_ = fixture(tmp_path)
    prior = build_long_features(**args)
    action = append_action(args, day=holding_weekend(prior), kind=kind, factor=factor, cash=cash)
    result = build_long_features(**args)
    assert result["status"] == "blocked_data"
    assert result["model_vector"] is None
    assert result["features"]["total_return_momentum_60"] is None
    assert result["missing_reasons"] == ["rights_merger_delisting_or_unmodeled_action"]
    assert list(action.row()) in result["provenance"]["actions"]["actions"]
    assert result["input_sha256"] != prior["input_sha256"]


@pytest.mark.parametrize("on_dividend_date", [False, True])
def test_neutral_issuer_event_keeps_holder_momentum_and_evidence(tmp_path, on_dividend_date):
    args, *_ = fixture(tmp_path)
    prior = build_long_features(**args)
    day = (datetime.fromisoformat(prior["provenance"]["actions"]["actions"][0][4]).date()
           if on_dividend_date else holding_weekend(prior))
    action = append_action(args, day=day, kind="issuer_share_count_change")
    result = build_long_features(**args)
    assert result["status"] == "ready_research_features"
    assert result["model_vector"] == prior["model_vector"]
    assert list(action.row()) in result["provenance"]["actions"]["actions"]
    assert result["input_sha256"] != prior["input_sha256"]


def test_action_on_initial_close_has_no_prior_holder_entitlement(tmp_path):
    args, *_ = fixture(tmp_path)
    prior = build_long_features(**args)
    first = datetime.fromisoformat(prior["provenance"]["price_window"]["expected_sessions"][0]).date()
    append_action(args, day=first, kind="unmodeled")
    assert build_long_features(**args)["model_vector"] == prior["model_vector"]


def test_action_not_observed_by_cutoff_cannot_change_earlier_features(tmp_path):
    args, *_ = fixture(tmp_path)
    prior = build_long_features(**args)
    append_action(args, day=holding_weekend(prior), kind="unmodeled",
                  available=args["prediction_at"]+timedelta(seconds=1))
    assert build_long_features(**args) == prior


def legacy_feature(feature):
    # Model a separately retained v2 fixture with its original policy and hashes.
    legacy = deepcopy(feature)
    legacy["feature_version"] = LEGACY_FEATURE_VERSION
    legacy["provenance"]["feature_version"] = LEGACY_FEATURE_VERSION
    legacy["input_sha256"] = hashlib.sha256(json.dumps(legacy["provenance"], sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return legacy


def save_feature(store, args, feature):
    return store.save_feature(exchange="TWSE", symbol="2330", prediction_at=args["prediction_at"],
        feature_version=feature["feature_version"], input_sha256=feature["input_sha256"],
        source_cutoff=datetime.fromisoformat(feature["source_cutoff"]), features=feature)


def test_legacy_snapshot_is_rejected_at_long_sample_boundary(tmp_path):
    args, *_ = fixture(tmp_path)
    legacy = legacy_feature(build_long_features(**args))
    store = ResearchFeatureStore(tmp_path / "features.sqlite3")
    store.initialize()
    save_feature(store, args, legacy)
    snapshot = store.load_feature(exchange="TWSE", symbol="2330", prediction_at=args["prediction_at"],
                                  feature_version=LEGACY_FEATURE_VERSION)
    label = dict(status="ready_research_label", research_only=True, servable=False, label_version=LABEL_VERSION,
        exchange="TWSE", symbol="2330", signal_at=_utc(args["prediction_at"]), horizon_sessions=126,
        available_at=_utc(args["prediction_at"]+timedelta(days=200)),
        exit_date=(args["prediction_at"]+timedelta(days=190)).date().isoformat(),
        net_excess_vs_frictionless_total_return_index="0", max_adverse_wealth_bound="0",
        input_sha256="b"*64, cost_profile_version="synthetic-fixture")
    with pytest.raises(ValueError, match="complete frozen research features"):
        long_sample_from_snapshot(snapshot, label)


def test_training_ignores_legacy_rows_and_rebuild_preserves_old_snapshot(tmp_path):
    args, *_ = fixture(tmp_path)
    current = build_long_features(**args)
    legacy = legacy_feature(current)
    features = ResearchFeatureStore(tmp_path / "features.sqlite3")
    labels = ResearchLongLabelStore(tmp_path / "labels.sqlite3")
    features.initialize()
    labels.initialize()
    assert save_feature(features, args, legacy)
    identity = dict(exchange="TWSE", symbol="2330", prediction_at=args["prediction_at"],
                    feature_version=LEGACY_FEATURE_VERSION)
    before = features.load_feature(**identity)
    bounds = dict(exchange="TWSE", symbols=["2330"], horizon=126,
        training_from=args["prediction_at"]-timedelta(days=1),
        training_cutoff=args["prediction_at"]+timedelta(days=300),
        as_of=args["prediction_at"]+timedelta(days=301),
        recorded_as_of=datetime.fromisoformat(before["created_at"])+timedelta(days=1))
    groups, assembly = _samples(features, labels, **bounds)
    assert groups == {"training": [], "evaluation": []}
    assert assembly["feature_candidates"] == 0
    assert current["feature_version"] == FEATURE_VERSION != LEGACY_FEATURE_VERSION
    assert save_feature(features, args, current)
    assert not save_feature(features, args, current)
    assert features.load_feature(**identity) == before
    _, assembly = _samples(features, labels, **bounds)
    assert assembly["feature_candidates"] == 1
    with features._connect("ro") as connection:
        assert connection.execute("SELECT COUNT(*) FROM research_feature_snapshot").fetchone()[0] == 2
