from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

import pytest
from market.services.news_probability_adjustment import (
    Pair, Signal, candidate_probability, evaluate, matched_pair, news_signal, research_preview,
)

NOW = datetime(2026, 12, 7, 2, 30, tzinfo=timezone.utc)


def record():
    return dict(market="TWSE", symbol="2330", forecast_type="intraday", track="prospective",
                model_version="frozen", calibration_version="v1", forecast_id="f1", target_session="2026-12-07",
                data_quality_status="inputs_verified", data_cutoff=NOW.isoformat(), generated_at=NOW.isoformat(),
                forecast={"reference_buy": 2260, "touch_probability": .7, "returns": {"3": {"win_probability": .55}}})


def evidence():
    event = dict(market="TWSE", symbol="2330", source_key="official", event_id="1", story_id="story",
                 received_at=NOW.isoformat(), available_at=NOW.isoformat(), confirmed_at=NOW.isoformat(),
                 published_at=(NOW-timedelta(minutes=10)).isoformat(), research_eligible=True,
                 identity_verified=True, novel_information=True, evidence_strength="strong", relation="direct",
                 materiality="high", claim_status="reported", direction_score=.5)
    return dict(schema="npa-evidence-v1", coverage="usable", market="TWSE", symbol="2330", as_of=NOW.isoformat(), events=[event])


def test_missing_claim_status_cannot_add_weight():
    snap=evidence()
    del snap["events"][0]["claim_status"]
    assert not news_signal(record(),snap).active


def test_duplicate_retraction_and_mixed_direction():
    snap = evidence()
    one = news_signal(record(), snap)
    snap["events"].append(dict(snap["events"][0], source_key="copy"))
    assert news_signal(record(), snap).positive == one.positive > 0
    snap["events"][1]["direction_score"] = -.5
    assert not news_signal(record(), snap).active
    snap["events"][1]["claim_status"] = "retracted"
    assert not news_signal(record(), snap).active


@pytest.mark.parametrize("field,value", [("symbol", "2303"), ("confirmed_at", (NOW+timedelta(seconds=1)).isoformat()),
                                          ("confirmed_at", None)])
def test_fail_closed_without_mutating_price(field, value):
    r = record()
    original = deepcopy(r)
    snap = evidence()
    snap["events"][0][field] = value
    out = research_preview(r, snap, 3)
    assert out["win_probability"] == .55 and out["candidate_win_probability"] is None
    assert out["status"] == "news_unavailable" and r == original


@pytest.mark.parametrize("p", [0., .55, 1.])
def test_no_news_exact_identity(p):
    assert candidate_probability(p, Signal(0, 0, (), "x"), (1, 2, -2)) == p
    assert 0 < candidate_probability(p, Signal(.2, .1, ("a",), "x"), (0, 1, -1)) < 1


def test_strict_entry_and_mature_label():
    r = record()
    later = NOW + timedelta(days=3)
    r["settlements"] = {"touch": {"strict_penetration": True}, "3": dict(entry_session=r["target_session"],
        exit_session="2026-12-09", settled_at=later.isoformat(), sources_sha256="proof", net_return=.01,
        assumed_entry=2260, win=True)}
    assert matched_pair(r, evidence(), 3, as_of=later).outcome == 1
    with pytest.raises(ValueError):
        matched_pair(r, evidence(), 3, as_of=NOW)
    r["settlements"]["touch"]["strict_penetration"] = False
    with pytest.raises(ValueError):
        matched_pair(r, evidence(), 3, as_of=later)


def test_evaluation_readiness_and_synthetic_signal():
    assert evaluate([], validation_start=NOW.date(), as_of=NOW)["coefficients"] is None
    rows = []
    start = date(2026, 1, 1)
    for i in range(120):
        day = start + timedelta(days=i)
        cutoff = datetime.combine(day, NOW.time(), tzinfo=timezone.utc)
        signal = Signal(float(i % 2), float(not i % 2), (str(i),), str(i))
        rows.append(Pair(("TWSE", "2330", "intraday", "scheduled", "3", "frozen", "v1"), str(i), cutoff,
                         day, day+timedelta(days=2), cutoff+timedelta(days=3), .5, signal, i % 2))
    result = evaluate(rows, validation_start=start+timedelta(days=85), as_of=NOW)
    assert result["status"] == "research_only"
    assert result["active_news_validation"]["news"]["brier"] < result["active_news_validation"]["calibration"]["brier"]
    assert result["counts"]["train_days"] < 85
    with pytest.raises(ValueError):
        evaluate(rows+[rows[0]], validation_start=start+timedelta(days=85), as_of=NOW)


def test_candidate_preview_keeps_baseline_and_checks_scope_and_clock():
    r, snap = record(), evidence()
    original = deepcopy(r)
    report = dict(version="npa-v1", status="research_only", scope=("TWSE", "2330", "intraday", "scheduled", "3", "frozen", "v1"),
                  coefficients=[0, 1, -1], as_of=(NOW-timedelta(days=1)).isoformat())
    result = research_preview(r, snap, 3, report=report)
    assert result["status"] == "research_only" and result["candidate_win_probability"] > .55
    assert result["win_probability"] == .55 and r == original
    assert research_preview(r, snap, 3, report=dict(report, as_of=NOW.isoformat()))["candidate_win_probability"] is None
    assert research_preview(r, snap, 3, report=dict(report, scope=["TWSE", "2303"]))["candidate_win_probability"] is None
    snap["events"][0]["direction_score"] = None
    assert research_preview(r, snap, 3, report=report)["win_probability"] == .55
    assert research_preview(r, snap, 3, report=report)["candidate_win_probability"] is None
