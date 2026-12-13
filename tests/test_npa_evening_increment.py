from datetime import datetime, timedelta, timezone
import json
from math import log
from pathlib import Path

import pytest

from market.services import core_v2_npa as study
from market.services import news_probability_adjustment as npa
from market.services import npa_evening_increment as g
from market.services import npa_historical_shadow as shadow
from market.services.probabilistic_registry import ForecastRegistry

CLOCK = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
CPI = "cpi_mom_pct"


def event(hours=1, **changes):
    at = (CLOCK - timedelta(hours=hours)).isoformat()
    item = dict(story_id="report1", metric=CPI, value=1.0, source_key="bls-cpi-research",
                first_seen_at=at, received_at=at, confirmed_at=at)
    return dict(item, **changes)


def coefficients(beta=1.0):
    return {m: beta if m == CPI else 0.0 for m in g.METRICS}


def test_dedup_freshness_and_exact_fallback():
    one = g.releases([event(12)], CLOCK)
    assert g.releases([event(12)] * 10, CLOCK) == one
    assert not g.releases([event(24), event(1)], CLOCK)
    assert not g.releases([event(0, first_seen_at=event(25)["first_seen_at"])], CLOCK)
    assert not g.releases([event(2), event(1, value=2)], CLOCK)
    assert not g.releases([event(2), event(1, claim_status="retracted")], CLOCK)
    assert not g.releases([event(), event(story_id="another")], CLOCK)
    assert not g.releases([event(corrected_at=CLOCK.isoformat())], CLOCK)
    features = g.signal(one, {CPI: 1})
    assert not features.active
    assert g.predict(.41346, features, coefficients())[0] == .41346
    assert g.predict(0.0, g.signal({}, {}), coefficients())[0] == 0.0
    assert g.signal(one, {CPI: .5}).macro[0] == pytest.approx(.5 / 2 ** .5)


def test_expired_fed_and_conflicting_sources_never_reissue_old_data():
    old = event(metric=npa.FED_METRIC, source_key=g.FED, published_at=event(26)["first_seen_at"])
    assert not g.releases([old], CLOCK)
    for bad in (event(-1), event(confirmed_at=event(-1)["received_at"]),
                event(source_key="alfred-CPIAUCSL"), event(value=float("nan")),
                event(first_seen_at=event(0)["first_seen_at"])):
        with pytest.raises(ValueError):
            g.releases([bad], CLOCK)
    with pytest.raises(ValueError):
        g.releases([event(), event(metric=npa.TSMC_REVENUE_METRIC, source_key="twse-monthly-revenue")], CLOCK)


def test_fit_centers_require_distinct_facts_and_no_free_intercept():
    rows = [{CPI: g.Release(str(i), i, 1), npa.FED_METRIC: g.Release("f" + str(i), 25, 1)}
            for i in range(6)]
    assert g.training_centers(rows[:5] * 3)[0] == {}
    centers, counts = g.training_centers(rows + rows[:2] * 10)
    assert centers == {CPI: 2.5, npa.FED_METRIC: 0.0} and counts[CPI] == 6
    with pytest.raises(ValueError):
        g.training_centers(rows + [{CPI: g.Release("1", 12, 1)}])
    x = g.signal({CPI: g.Release("new", 3.5, 1)}, centers)
    assert g.predict(.5, x, coefficients(log(2)))[0] == pytest.approx(2/3)
    with pytest.raises(ValueError):
        g.predict(.5, x, dict(coefficients(), intercept=.1))


def test_historical_split_excludes_repeated_stories_immature_labels_and_embargo(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "work"))
    from run_npa_evening_increment import Pair, split
    # Artificial session indices check the boundary without looking at live data.
    sessions = [(CLOCK + timedelta(days=i)).date().isoformat() for i in range(27)]
    pairs = [Pair(day, sessions[i + 2], .51, i % 2, CLOCK.isoformat())
             for i, day in enumerate(sessions[:-2])]
    observations = {day: {CPI: g.Release(str(i), float(i), 1)} for i, day in enumerate(sessions)}
    observations[sessions[20]] = observations[sessions[0]]
    observations[sessions[21]] = {CPI: g.Release("future", 1e6, 1)}
    train, valid, centers, independent = split(pairs, sessions, (sessions[20], sessions[24]), observations)
    assert [r.session for r in train] == sessions[:10]
    assert [r.session for r in valid] == sessions[20:23]
    assert not train[0].signal.active and independent[CPI] == 9
    assert centers[CPI] == 5 and valid[1].signal.macro[0] == 3


def test_historical_and_prospective_clocks_cannot_be_interchanged():
    private = dict(source_key="alfred-CPIAUCSL", story_id="public", research_eligible=True,
                   historical_simulated_available_at=event(4)["received_at"],
                   financial_facts=dict(metric=CPI, value=1.0))
    assert g.releases([private], CLOCK, historical=True)[CPI].decay == pytest.approx(2 ** (-4 / 24))
    with pytest.raises((KeyError, ValueError)):
        g.releases([private], CLOCK)
    with pytest.raises(ValueError):
        g.releases([private], CLOCK - timedelta(hours=5), historical=True)
    assert not g.releases([dict(private, claim_status="denied")], CLOCK, historical=True)


def example(tmp_path):
    raw = dict(symbol="2330", market="TWSE", forecast_type="opening", track="prospective",
               model_version="fixed", calibration_version="cal", as_of=CLOCK, data_cutoff=CLOCK,
               generated_at=CLOCK+timedelta(seconds=2), target_session="2026-12-08", publication_mode=None,
               data_quality_status="inputs_verified", forecast=dict(reference_buy=2200, predicted_open=2200,
               touch_probability=.65, returns={"3": {"win_probability": .51}, "5": {"win_probability": .45}}))
    registry = ForecastRegistry(study.ledger_paths(tmp_path)["core"])
    saved = registry.append(raw)
    model = dict(schema=shadow.SCHEMA, kind="G", serving=False, feature_contract=npa.STRUCTURED_FEATURE_CONTRACT,
                 increment_version=g.VERSION, core_versions={"core": ["fixed", "cal"]},
                 frozen_at=(CLOCK - timedelta(days=1)).isoformat(),
                 groups={f"evening/H{h}": dict(centers={CPI: 0}, coefficients=coefficients(beta))
                         for h, beta in ((3, .12), (5, -.04))})
    path = shadow.manifest_path(tmp_path, "G")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(model=model, sha256=npa.fingerprint(model))))
    snapshot = dict(schema="npa-evidence-v1", feature_contract=npa.STRUCTURED_FEATURE_CONTRACT,
                    market="TWSE", symbol="2330", as_of=CLOCK.isoformat(), coverage="usable",
                    events=[], macro=[event()] * 10)
    return registry, saved, snapshot


def test_capture_is_paired_prospective_immutable_and_reconciles_once(tmp_path, monkeypatch):
    registry, saved, snapshot = example(tmp_path)
    before = registry.path.read_bytes()
    monkeypatch.setattr(study, "evidence_snapshot", lambda *_: snapshot)
    for _ in range(2):
        assert study.capture_forecast(tmp_path, "core", saved, now=CLOCK+timedelta(seconds=3)) == "npa_recorded"
    assert registry.path.read_bytes() == before
    status = study.study_status(study.store_path(tmp_path))["historical_shadow"]
    assert not status["serving"] and len(status["groups"]) == 2
    assert all(row["captured"] == 1 and not row["mature"] for row in status["groups"])
    pair = status["latest"]["candidates"]["G"]
    assert pair["3"]["shadow"] > pair["3"]["core"] == .51
    assert pair["5"]["shadow"] < pair["5"]["core"] == .45
    assert pair["3"]["delta_pp"] == pytest.approx((pair["3"]["shadow"] - .51) * 100)
    settled = CLOCK + timedelta(days=10)
    for h, date, ret in (("3", "2026-12-10", .01), ("5", "2026-12-14", -.03)):
        registry.settle(saved["forecast_id"], h, dict(sources_sha256="a"*64, settled_at=settled.isoformat(),
                        entry_session="2026-12-08", exit_session=date, assumed_entry=2200, net_return=ret, win=ret > 0))
    assert study.reconcile(tmp_path, now=settled)["historical_shadow_matched"] == 0
    registry.settle(saved["forecast_id"], "opening", dict(actual_open=2200, sources_sha256="b"*64,
                                                         settled_at=settled.isoformat()))
    assert study.reconcile(tmp_path, now=settled)["historical_shadow_matched"] == 0
    calendar = study.ResearchCalendarStore(tmp_path / "v3-calendar-observations.sqlite3")
    calendar.initialize()
    calendar.append_calendar(dict(exchange="TWSE", year=2026, source_url="https://www.twse.com.tw/calendar",
                                  closed_dates=[], fetched_at=CLOCK.isoformat()), observed_at=CLOCK)
    assert study.reconcile(tmp_path, now=settled+timedelta(minutes=1))["historical_shadow_matched"] == 2
    assert study.reconcile(tmp_path, now=settled+timedelta(minutes=2))["historical_shadow_matched"] == 0
    status = study.study_status(study.store_path(tmp_path))["historical_shadow"]
    assert all(r["stories"] == r["news_days"] == r["mature"] == 1 for r in status["groups"])


def test_shadow_rejects_wrong_clock_version_instrument_and_broken_manifest(tmp_path):
    _, saved, snapshot = example(tmp_path)
    now = CLOCK + timedelta(seconds=4)
    for change in (dict(symbol="2603"), dict(track="historical_reconstructed"), dict(model_version="other")):
        assert shadow.evening_capture(tmp_path, "core", dict(saved, **change), snapshot, now) == {}
    assert shadow.evening_capture(tmp_path, "core", saved, snapshot, CLOCK + timedelta(minutes=1)) == {}
    assert shadow.evening_capture(tmp_path, "core", saved, dict(snapshot, coverage="unavailable"), now) == {}
    fallback = shadow.evening_capture(tmp_path, "core", saved, dict(snapshot, macro=[]), now)
    assert all(r["core"] == r["shadow"] and not r["stories"] for r in fallback.values())
    path = shadow.manifest_path(tmp_path, "G")
    wrapper = json.loads(path.read_bytes())
    wrapper["model"]["frozen_at"] = CLOCK.isoformat()
    wrapper["sha256"] = npa.fingerprint(wrapper["model"])
    path.write_text(json.dumps(wrapper))
    assert not shadow.evening_capture(tmp_path, "core", saved, snapshot, now)
    wrapper["model"]["frozen_at"] = event()["received_at"]
    path.write_text(json.dumps(wrapper))
    assert not shadow.evening_capture(tmp_path, "core", saved, snapshot, now)
