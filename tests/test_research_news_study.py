"""Synthetic tests for the frozen P4 split and PIT control contracts."""
from datetime import datetime, timedelta
from dataclasses import replace
from decimal import Decimal
import json
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from market.services.daily_forecast_research import ForecastSample
from market.services.research_features import ResearchFeatureStore
from market.services.research_fundamentals import FundamentalRelease, ResearchFundamentalStore
from market.services.research_news_study import (
    D_FIELDS, FEATURES, START, TEST_END, TEST_START, TRAIN_END, TRAIN_LOCK, evaluate, vectors,
)
from market.services.research_p4_institutional import (
    CLASSES, METRICS, SOURCE, capture_prior_flow, net_shares,
)
from market.services.research_news_cash_inputs import P4_TERMS, observed_signals, validate_profiles
from market.services.research_shadow_inputs import FEATURE_VERSION
from market.services.trading_costs import CostProfile, FORWARD_TWSE_TICK_VERSION
from market.services.research_total_return import TAIPEI


def test_at_cutoff_only_exact_tej_institutional_period_and_known_revisions(tmp_path):
    store = ResearchFundamentalStore(tmp_path / "institutional.sqlite3")
    store.initialize()
    signal = datetime(2026, 11, 23, 20, tzinfo=TAIPEI)
    prior = signal.date() - timedelta(days=3)
    rows = [
        FundamentalRelease("TWSE", "2330", "TEJ", day, "flow", "thousand_shares_reported",
                           "instant", Decimal(value), None, seen, seen, revision)
        for day, seen, value, revision in (
            (prior, signal-timedelta(days=1), "-1", "first"),
            (prior, signal+timedelta(seconds=1), "15", "late"),
            (prior-timedelta(days=1), signal-timedelta(days=1), "99", "other"),
        )
    ]
    store.append_releases(rows)
    result = store.releases_as_of(exchange="TWSE", symbol="2330", source="TEJ",
                                  prediction_at=signal, period_end=prior.isoformat())
    assert [r.value for r in result] == [Decimal("-1")]


def test_model_independent_cohort_excludes_late_or_precreated_snapshots(tmp_path, monkeypatch):
    store = ResearchFeatureStore(tmp_path/"v3-daily-feature-observations.sqlite3")
    store.initialize()
    start = datetime(2026, 11, 25, 20, tzinfo=TAIPEI)
    for offset, delay in enumerate((55, 301, -1)):
        signal = start+timedelta(days=offset)
        class Clock(datetime):
            @classmethod
            def now(cls, tz):
                return (signal+timedelta(seconds=delay)).astimezone(tz)
        monkeypatch.setattr("market.services.research_features.datetime", Clock)
        store.save_feature(exchange="TWSE", symbol="2330", prediction_at=signal,
                           feature_version=FEATURE_VERSION, input_sha256="a"*64,
                           source_cutoff=signal, features={})
    from market.services.research_price_store import _utc
    assert observed_signals(tmp_path, start+timedelta(days=5)) == [_utc(start)]
    assert observed_signals(tmp_path, start+timedelta(seconds=54)) == []


def test_cost_periods_are_frozen_and_cannot_extend_an_unreviewed_tick_window():
    profile = CostProfile(version="reviewed", valid_from=START, valid_through=START,
                          source_reference="test evidence", tick_rule_version=FORWARD_TWSE_TICK_VERSION,
                          **P4_TERMS)
    validate_profiles([profile])
    with pytest.raises(ValueError, match="assumptions are frozen"):
        validate_profiles([replace(profile, minimum_fee=Decimal("5"))])
    with pytest.raises(ValueError, match="tick-rule window"):
        validate_profiles([replace(profile, valid_through=TRAIN_END)])
    with pytest.raises(ValueError, match="disjoint"):
        validate_profiles([profile, profile])


def test_finmind_prior_report_validated_and_archived_once(tmp_path):
    store = ResearchFundamentalStore(tmp_path / "institutional.sqlite3")
    received = datetime(2026, 11, 27, 19, 55, tzinfo=TAIPEI)
    session = received.date()-timedelta(days=1)
    rows = [dict(stock_id="2330", date=session.isoformat(), name=name, buy=3, sell=10)
            for name in sorted(CLASSES)]
    fetch = Mock(return_value=json.dumps(dict(status=200, data=rows)).encode())
    first = capture_prior_flow(store, session=session, fetch=fetch, clock=lambda: received)
    assert first["inserted"] == 3 and first["requests"] == 1
    assert "data_id=2330" in fetch.call_args.args[0]
    assert not store.releases_as_of(exchange="TWSE", symbol="2330", source=SOURCE,
                                   prediction_at=received-timedelta(seconds=1))
    stored = store.releases_as_of(exchange="TWSE", symbol="2330", source=SOURCE, prediction_at=received)
    assert {r.metric: r.value for r in stored} == dict(zip(METRICS, (-7, -7, -14)))
    assert {r.revision for r in stored} == {first["response_sha256"]}
    assert store.runs()[0]["status"] == "committed"
    repeat = capture_prior_flow(store, session=session, fetch=fetch, clock=lambda: received)
    assert repeat["inserted"] == repeat["requests"] == 0
    assert repeat["previous_status"] == "committed"
    fetch.assert_called_once()
    rows[0]["stock_id"] = "2603"
    with pytest.raises(ValueError, match="identity"):
        net_shares(json.dumps(dict(status=200, data=rows)).encode(), session)
    with pytest.raises(ValueError, match="incomplete"):
        net_shares(json.dumps(dict(status=200, data=rows[1:])).encode(), session)


@pytest.mark.parametrize(("code", "status"), [(403, "blocked_permission"), (429, "cooldown")])
def test_finmind_denies_or_defers_after_source_status(tmp_path, code, status):
    store = ResearchFundamentalStore(tmp_path / "institutional.sqlite3")
    now = datetime(2026, 11, 26, 19, 55, tzinfo=TAIPEI)
    fetch = Mock(side_effect=HTTPError("https://example.test", code, "test", {"Retry-After": "180000"}, None))
    first = capture_prior_flow(store, session=now.date()-timedelta(days=1), fetch=fetch, clock=lambda: now)
    assert first["http_status"] == code
    second = capture_prior_flow(store, session=now.date(), fetch=fetch,
                                clock=lambda: now+timedelta(days=1))
    assert second["status"] == status and second["requests"] == 0
    fetch.assert_called_once()


def test_news_arms_extend_identical_controls_and_keep_unknown_direction():
    window = {field: 0 for field in D_FIELDS}
    window.update(news_score=None, independent_events=1, unconfirmed_events=1,
                  event_topic_counts={"合約與訂單": 1})
    a, b = (0.01, 0.02), tuple(range(len(FEATURES["B"])))
    output = vectors({"a": a, "b":b}, dict.fromkeys(("1", "3", "7"), window))
    assert output["A"] == a and output["B"] == b
    assert output["C"][len(b):] == (0, 1, 1) * 3
    assert output["D"][FEATURES["D"].index("1d_合約與訂單")] == 1
    assert output["D"][FEATURES["D"].index("1d_eligible_events")] == 0
    assert all(len(output[arm]) == len(names) for arm, names in FEATURES.items())


def test_frozen_ablation_uses_same_dates_and_purges_late_training_labels():
    sessions = [START + timedelta(days=i) for i in range((TEST_END-START).days+1)
                if (START + timedelta(days=i)).weekday() < 5]
    train = [day for day in sessions if START <= day < TRAIN_END-timedelta(days=7)][:101]
    test = [day for day in sessions if day >= TEST_START][:30]
    records = []
    for index, day in enumerate(train+test):
        label_date = day + timedelta(days=4)
        net = Decimal("0.01") if index % 2 else Decimal("-0.02")
        sample = ForecastSample("2330", day, day+timedelta(days=1), label_date,
                                (), net, net, Decimal("-0.03"))
        known_at = datetime.combine(label_date, TRAIN_LOCK.time(), TAIPEI)
        if index == 0:
            known_at = TRAIN_LOCK
        inputs = {arm: tuple(float((index+j) % 11) for j in range(len(names)))
                  for arm, names in FEATURES.items()}
        records.append(dict(sample=sample, vectors=inputs, label_known_at=known_at, structured=True))
    blocked = evaluate(records[1:-1], sessions)
    assert blocked["fit_calls"] == 0 and blocked["metrics"] is None
    result = evaluate(records, sessions)
    assert result["status"] == "evaluated_frozen_research" and result["fit_calls"] == 12
    assert result["split"]["train"] == 100
    assert result["split"]["test"] == 30
    assert [arm["n"] for arm in result["metrics"].values()] == [30]*4
    assert set(result["paired"]) == {"D-B", "D-C"}
    assert all(set(pair) == {"brier", "logloss", "policy_net_return"}
               for pair in result["paired"].values())
