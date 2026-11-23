"""Synthetic archives: date corrections retain the knowledge that excludes an event."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from market.services.research_2330_capital import CASH_SOURCE, COMPOSITE_SOURCE, Composite2330Actions
from market.services.research_corporate_actions import ResearchActionStore
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_samples import long_sample_from_snapshot
from market.services.research_price_store import _utc
from market.services.research_total_return import LABEL_VERSION, build_total_return_label
from tests.test_research_long_returns import inputs
from tests.test_research_long_training import archive, run, NOW


def scope(data, source="fixture"):
    return dict(exchange="TWSE", symbol="2330", source=source,
                starts_on=data["sessions"][1], ends_on=data["sessions"][data["horizon_sessions"]])


def label_query(label):
    return {key: label[key] for key in ("exchange", "symbol", "horizon_sessions", "label_version")}


@pytest.mark.parametrize("horizon", [126, 252])
@pytest.mark.parametrize("later_action", [False, True])
@pytest.mark.parametrize("destination", ["after_exit", "entry_date", "before_entry"])
def test_moved_ex_date_cannot_rewrite_history_or_leave_stale_current_target(
        tmp_path, horizon, later_action, destination):
    data, actions, action, coverage = inputs(tmp_path, horizon=horizon, cash="4")
    first_cutoff = data["label_as_of"]
    if later_action:
        seen = coverage.available_at + timedelta(hours=1)
        actions.append_actions([replace(action, first_seen_at=seen, available_at=seen, revision="v2")])
    first_state = actions.actions_as_of(**scope(data), prediction_at=first_cutoff)
    original = build_total_return_label(**dict(data, action_state=first_state))
    labels = ResearchLongLabelStore(tmp_path / "labels.sqlite3")
    labels.initialize()
    assert labels.append_label(original, computed_at=first_cutoff)
    correction_seen = first_cutoff + timedelta(days=1)
    moved_day = data["sessions"][{"after_exit": horizon + 1, "entry_date": 1, "before_entry": 0}[destination]]
    actions.append_actions([replace(action, effective_date=moved_day, first_seen_at=correction_seen,
                                    available_at=correction_seen, revision="v3-moved")])
    new_state = actions.actions_as_of(**scope(data), prediction_at=correction_seen)
    corrected = build_total_return_label(**dict(data, action_state=new_state, label_as_of=correction_seen))
    assert corrected["net_total_return"] == "-0.04"
    assert labels.append_label(corrected, computed_at=correction_seen)
    assert labels.labels_as_of(**label_query(original), prediction_at=first_cutoff) == [original]
    assert labels.labels_as_of(**label_query(original), prediction_at=correction_seen) == [corrected]
    assert corrected["available_at"] == _utc(correction_seen)
    assert actions.actions_as_of(**scope(data), prediction_at=first_cutoff) == first_state
    assert actions.actions_as_of(**scope(data), prediction_at=correction_seen-timedelta(microseconds=1)) == first_state
    assert not labels.append_label(corrected, computed_at=correction_seen+timedelta(hours=1))


def test_action_moves_out_and_back_preserve_each_cutoff_and_full_revision_evidence(tmp_path):
    data, actions, action, _ = inputs(tmp_path, cash="4")
    first_at = data["label_as_of"]
    moved_at, restored_at = first_at+timedelta(days=1), first_at+timedelta(days=2)
    original = build_total_return_label(**data)
    moved = replace(action, effective_date=data["sessions"][150], first_seen_at=moved_at,
                    available_at=moved_at, revision="v2-out")
    actions.append_actions([moved])
    state = actions.actions_as_of(**scope(data), prediction_at=moved_at)
    proof = state["action_revision_inputs"][0]
    assert proof["exchange"] == action.exchange and proof["symbol"] == action.symbol
    assert proof["source"] == action.source and proof["event_id"] == action.event_id
    assert proof["revision"] == moved.revision and proof["available_at"] == _utc(moved_at)
    assert proof["first_seen_at"] == _utc(moved_at)
    assert proof["kind"] == "cash_dividend" and proof["cash_per_old_share"] == "4"
    assert proof["previous_revisions"][0]["revision"] == action.revision
    assert proof["previous_revisions"][0]["effective_date"] == action.effective_date.isoformat()
    corrected = build_total_return_label(**dict(data, action_state=state, label_as_of=moved_at))
    restored = replace(action, first_seen_at=restored_at, available_at=restored_at, revision="v3-restored")
    actions.append_actions([restored])
    restored_state = actions.actions_as_of(**scope(data), prediction_at=restored_at)
    final = build_total_return_label(**dict(data, action_state=restored_state, label_as_of=restored_at))
    assert final["net_total_return"] == original["net_total_return"] == "0"
    assert final["input_sha256"] != original["input_sha256"]
    labels = ResearchLongLabelStore(tmp_path / "labels.sqlite3")
    labels.initialize()
    for label, at in ((original, first_at), (corrected, moved_at), (final, restored_at)):
        assert labels.append_label(label, computed_at=at)
    for label, at in ((original, first_at), (corrected, moved_at), (final, restored_at)):
        assert labels.labels_as_of(**label_query(original), prediction_at=at) == [label]
    assert actions.actions_as_of(**scope(data), prediction_at=moved_at) == state
    assert actions.append_actions([restored]) == {"actions": 0, "coverages": 0}


def test_unrelated_dates_and_foreign_event_identities_do_not_change_label_evidence(tmp_path):
    data, actions, action, _ = inputs(tmp_path, cash="4")
    original = build_total_return_label(**data)
    at = data["label_as_of"]+timedelta(days=1)
    outside = replace(action, event_id="outside", effective_date=data["sessions"][150],
                      first_seen_at=at, available_at=at, revision="outside-1")
    actions.append_actions([outside,
        replace(action, exchange="TPEX", first_seen_at=at, available_at=at, revision="foreign-market"),
        replace(action, symbol="other-fixture", first_seen_at=at, available_at=at, revision="foreign-symbol"),
        replace(action, source="other-fixture", first_seen_at=at, available_at=at, revision="foreign-source")])
    later = at+timedelta(hours=1)
    actions.append_actions([replace(outside, effective_date=data["sessions"][151], first_seen_at=later,
                                    available_at=later, revision="outside-2")])
    state = actions.actions_as_of(**scope(data), prediction_at=later)
    assert "action_revision_inputs" not in state
    assert build_total_return_label(**dict(data, action_state=state, label_as_of=later)) == original


@pytest.mark.parametrize("problem", ["future", "exchange", "symbol", "source", "prior_source"])
def test_revision_evidence_cannot_cross_a_source_identity_or_cutoff(tmp_path, problem):
    data, actions, action, _ = inputs(tmp_path, cash="4")
    at = data["label_as_of"]+timedelta(days=1)
    actions.append_actions([replace(action, effective_date=data["sessions"][150],
                                    first_seen_at=at, available_at=at, revision="v2")])
    state = deepcopy(actions.actions_as_of(**scope(data), prediction_at=at))
    proof = state["action_revision_inputs"][0]
    if problem == "future":
        proof["first_seen_at"] = proof["available_at"] = _utc(at+timedelta(seconds=1))
        result = build_total_return_label(**dict(data, action_state=state, label_as_of=at))
        assert result["status"] == "blocked_data" and "not_available_at_cutoff" in result["missing_reason"]
    else:
        if problem == "prior_source":
            proof["previous_revisions"][0]["source"] = "other-fixture"
        else:
            proof[problem] = {"exchange": "TPEX", "symbol": "other-fixture", "source": "other-fixture"}[problem]
        with pytest.raises(ValueError, match="identity|source"):
            build_total_return_label(**dict(data, action_state=state, label_as_of=at))


def test_composite_view_retains_moved_revision_source_and_label_cutoff(tmp_path):
    data, _, action, coverage = inputs(tmp_path, cash="4")
    actions = Composite2330Actions(tmp_path / "composite.sqlite3")
    actions.initialize()
    original_action = replace(action, source=CASH_SOURCE)
    actions.append_actions([original_action], [replace(coverage, source=COMPOSITE_SOURCE)])
    first_at = data["label_as_of"]
    original_state = actions.actions_as_of(**scope(data, COMPOSITE_SOURCE), prediction_at=first_at)
    original = build_total_return_label(**dict(data, action_state=original_state))
    later = first_at+timedelta(days=1)
    actions.append_actions([replace(original_action, effective_date=data["sessions"][150],
                                    first_seen_at=later, available_at=later, revision="moved")])
    state = actions.actions_as_of(**scope(data, COMPOSITE_SOURCE), prediction_at=later)
    proof = state["action_revision_inputs"][0]
    assert state["coverage_status"] == "complete"
    assert proof["source"] == COMPOSITE_SOURCE and proof["original_source"] == CASH_SOURCE
    assert proof["previous_revisions"][0]["original_source"] == CASH_SOURCE
    result = build_total_return_label(**dict(data, action_state=state, label_as_of=later))
    assert result["net_total_return"] == "-0.04" and result["available_at"] == _utc(later)
    assert result["input_sha256"] != original["input_sha256"]
    assert actions.actions_as_of(**scope(data, COMPOSITE_SOURCE), prediction_at=first_at) == original_state
    # The logical composite still requires its explicit coverage review.
    without_coverage = Composite2330Actions(tmp_path / "unreviewed.sqlite3")
    without_coverage.initialize()
    without_coverage.append_actions([original_action])
    assert without_coverage.actions_as_of(**scope(data, COMPOSITE_SOURCE), prediction_at=later)["coverage_status"] == "missing"


def test_legacy_long_labels_remain_immutable_but_cannot_train_current_contract(archive, tmp_path):
    assert LABEL_VERSION == "long-total-return-raw-cash-v2-revision-aware"
    features, current, registry, jobs = archive
    legacy = ResearchLongLabelStore(tmp_path / "legacy.sqlite3")
    legacy.initialize()
    for horizon in (126, 252):
        for label in current.labels_as_of(exchange="TWSE", symbol="2330", horizon_sessions=horizon,
                                          label_version=LABEL_VERSION, prediction_at=NOW):
            legacy.append_label(dict(label, label_version="long-total-return-raw-cash-v1"), computed_at=NOW)
    before = legacy.path.read_bytes()
    blocked = run((features, legacy, registry, jobs), mode="train")
    assert blocked["fit_calls"] == blocked["registered_reports"] == 0
    assert blocked["status"] == "blocked_data"
    first = legacy.labels_as_of(exchange="TWSE", symbol="2330", horizon_sessions=126,
        label_version="long-total-return-raw-cash-v1", prediction_at=NOW)[0]
    from market.services.research_long_features import FEATURE_VERSION
    snapshot = features.load_feature(exchange="TWSE", symbol="2330",
        prediction_at=datetime.fromisoformat(first["signal_at"]), feature_version=FEATURE_VERSION)
    with pytest.raises(ValueError, match="label"):
        long_sample_from_snapshot(snapshot, first)
    trained = run(archive, mode="train")
    assert trained["fit_calls"] == 4 and trained["registered_reports"] == 2
    assert legacy.path.read_bytes() == before


def test_historical_reconstruction_keeps_source_availability_distinct_from_computation(tmp_path):
    data, _, _, _ = inputs(tmp_path, cash="4")
    label = build_total_return_label(**data)
    labels = ResearchLongLabelStore(tmp_path / "labels.sqlite3")
    labels.initialize()
    assert labels.append_label(label, computed_at=data["label_as_of"]+timedelta(days=10))
    assert labels.labels_as_of(**label_query(label), prediction_at=data["label_as_of"]) == [label]


def test_long_feature_cutoff_includes_the_revision_that_excludes_a_dividend(tmp_path):
    from tests.test_research_long_features import fixture
    from market.services.research_long_features import build_long_features
    args, _, _, _ = fixture(tmp_path)
    before = build_long_features(**args)
    actions = args["actions"]
    old = actions.actions_as_of(exchange="TWSE", symbol="2330", source="fixture-actions",
        starts_on=args["prediction_at"].date()-timedelta(days=150),
        ends_on=args["prediction_at"].date(), prediction_at=args["prediction_at"])["actions"][0]
    later = args["prediction_at"]+timedelta(hours=1)
    actions.append_actions([replace(old, effective_date=old.effective_date-timedelta(days=180),
                                    first_seen_at=later, available_at=later, revision="moved-before-window")])
    corrected = build_long_features(**dict(args, prediction_at=later))
    assert before["model_vector"][0] == "0"
    assert corrected["model_vector"][0] == "-0.04"
    assert corrected["source_cutoff"] == _utc(later)
    assert corrected["provenance"]["actions"]["action_revision_inputs"][0]["revision"] == "moved-before-window"
    assert build_long_features(**args) == before


@pytest.mark.parametrize("horizon", [3, 5])
def test_short_and_absolute_targets_keep_their_versions_and_retain_new_revision_inputs(tmp_path, horizon):
    from market.services.research_short_labels import build_short_return_label
    from market.services.research_absolute_labels import build_absolute_net_return_label
    from market.services.research_cash_training import decode_cash_inputs
    from market.services.research_shadow_outcomes import _json_value
    data, actions, action, _ = inputs(tmp_path, horizon=horizon, cash="4", ex_index=2)
    later = data["label_as_of"]+timedelta(days=1)
    actions.append_actions([replace(action, effective_date=data["sessions"][horizon+1],
                                    first_seen_at=later, available_at=later, revision="moved-out")])
    options = {key: value for key, value in data.items() if key != "label_as_of"}
    options["action_state"] = actions.actions_as_of(**scope(data), prediction_at=later)
    decoded = decode_cash_inputs(_json_value(options))
    assert decoded["action_state"]["action_revision_inputs"] == options["action_state"]["action_revision_inputs"]
    full = build_short_return_label(**decoded, label_as_of=later)
    absolute = build_absolute_net_return_label(**{key: value for key, value in decoded.items()
        if key != "benchmark_bars"}, label_as_of=later)
    assert full["net_total_return"] == absolute["net_total_return"] == "-0.04"
    assert full["available_at"] == absolute["available_at"] == _utc(later)
    assert full["label_version"] == "short-total-return-raw-cash-v2"
    assert absolute["label_version"] == "short-absolute-net-return-raw-cash-v1"


@pytest.mark.parametrize("neutral_first", [False, True])
def test_same_day_dividend_and_neutral_issuer_event_are_order_independent(tmp_path, neutral_first):
    from decimal import Decimal
    data, actions, cash, _ = inputs(tmp_path, cash="4")
    original = build_total_return_label(**data)
    neutral = replace(cash, event_id="issuer-neutral", kind="issuer_share_count_change",
                      cash_per_old_share=Decimal("0"))
    actions.append_actions([neutral])
    state = actions.actions_as_of(**scope(data), prediction_at=data["label_as_of"])
    assert {item.kind for item in state["actions"]} == {"cash_dividend", "issuer_share_count_change"}
    state["actions"].sort(key=lambda item: (item.kind == "issuer_share_count_change") != neutral_first)
    result = build_total_return_label(**dict(data, action_state=state))
    assert result["status"] == "ready_research_label"
    for field in ("net_total_return", "gross_total_return", "max_adverse_wealth_bound",
                  "cash_entitlements", "initial_shares", "final_shares"):
        assert result[field] == original[field]
    reversed_state = dict(state, actions=list(reversed(state["actions"])))
    assert build_total_return_label(**dict(data, action_state=reversed_state)) == result


@pytest.mark.parametrize("neutral_first", [False, True])
def test_same_day_multiple_holder_actions_stay_blocked_with_a_neutral_issuer_event(tmp_path, neutral_first):
    from decimal import Decimal
    data, actions, cash, _ = inputs(tmp_path, cash="4")
    actions.append_actions([
        replace(cash, event_id="second-holder-event"),
        replace(cash, event_id="issuer-neutral", kind="issuer_share_count_change", cash_per_old_share=Decimal("0")),
    ])
    state = actions.actions_as_of(**scope(data), prediction_at=data["label_as_of"])
    state["actions"].sort(key=lambda item: (item.kind == "issuer_share_count_change") != neutral_first)
    result = build_total_return_label(**dict(data, action_state=state))
    assert result["status"] == "blocked_data"
    assert result["missing_reason"] == "same_day_actions_require_explicit_composite_accounting"
