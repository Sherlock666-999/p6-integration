"""Synthetic historical-bootstrap contracts; no real API, MySQL or credentials."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from market.services.intraday_entry_model import MinuteBar
from market.services.research_historical_minute_bootstrap import (
    CLOCKS, EMBARGO, REGISTRY, _sample, _features, _fit_and_evaluate,
    run_historical_bootstrap, split_roles,
)
from market.services.research_intraday_inputs import FEATURE_NAMES
from market.services.research_total_return import TAIPEI


def test_chronological_split_purges_full_holding_period_and_embargo():
    sessions = [date(2026, 8, 1) + timedelta(days=i) for i in range(61)]
    for horizon in (3, 5):
        roles = split_roles(sessions, horizon)
        assert min(roles['training']) == 10
        assert max(roles['training']) + horizon - 1 < min(roles['holdout']) - EMBARGO
        assert max(roles['holdout']) + horizon - 1 < len(sessions)
        assert len(roles['training']) >= 20
        assert len(roles['holdout']) >= 7


def groups_fixture():
    sessions = [date(2026, 8, 1) + timedelta(days=i) for i in range(15)]
    groups = {}
    for d in sessions:
        start = datetime.combine(d, time(9), TAIPEI)
        groups[d] = [MinuteBar(start + timedelta(minutes=i), Decimal(1000), Decimal(1000),
            Decimal(1000), Decimal(1000), 10) for i in range(265)]
        groups[d].append(MinuteBar(datetime.combine(d,time(13,30),TAIPEI),
            Decimal(1000),Decimal(1000),Decimal(1000),Decimal(1000),10))
    return sessions, groups


def test_features_ignore_post_signal_and_later_sessions():
    sessions, groups = groups_fixture()
    signal = datetime.combine(sessions[10], CLOCKS[0], TAIPEI)
    original = _features(groups, sessions, 10, signal)
    assert original is not None
    groups[sessions[10]][90] = MinuteBar(signal, Decimal(1200), Decimal(1200),
                                        Decimal(1200), Decimal(1200), 999)
    groups[sessions[11]] = []
    assert _features(groups, sessions, 10, signal) == original


def test_price_only_proxy_cost_and_holder_action_exclusion():
    sessions, groups = groups_fixture()
    row, reason = _sample(groups, sessions, 10, CLOCKS[0], 5, set())
    assert reason is None and row['label_win'] == 0
    assert Decimal(row['net_proxy_return']) < 0
    assert datetime.fromisoformat(row['entry_at']).astimezone(TAIPEI).time() == time(10,31)
    assert _sample(groups, sessions, 10, CLOCKS[0], 5, {sessions[12]}) == (None, 'holder_action_window')
    groups[sessions[14]].pop()
    assert _sample(groups, sessions, 10, CLOCKS[0], 5, set()) == (None, 'missing_entry_or_closing_auction')


def test_model_uses_training_scaler_not_holdout_values():
    def example(index):
        return dict(features={name: index if name != 'breakdown' else index % 2 for name in FEATURE_NAMES},
                    label_win=index % 2, net_proxy_return=str(.02 if index % 2 else -.01))
    training = [example(i) for i in range(20)]
    first = _fit_and_evaluate(training, [example(i) for i in range(20,30)])
    second = _fit_and_evaluate(training, [example(i) for i in range(100,110)])
    for key in ('means','scales','logistic','ridge_return','training_positive_rate'):
        assert first[key] == second[key]


def test_missing_sources_and_unapproved_execution_do_not_create_registry(tmp_path):
    kwargs = dict(since=date(2026,8,21), until=date(2026,11,20),
                  as_of=datetime(2026,11,24,tzinfo=timezone.utc), horizon=3,
                  clock=lambda: datetime(2026,11,25,tzinfo=timezone.utc))
    result = run_historical_bootstrap(tmp_path, **kwargs)
    assert result['status'] == 'blocked_data' and result['fit_calls'] == 0
    assert result['historical_pit_certified'] is False and result['servable'] is False
    with pytest.raises(ValueError):
        run_historical_bootstrap(tmp_path, execute=True, **kwargs)
    assert not (tmp_path / REGISTRY).exists()
