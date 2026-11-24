"""Synthetic historical-bootstrap contracts; no real API, MySQL or credentials."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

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


@pytest.mark.parametrize('horizon', (3, 5))
@pytest.mark.parametrize('use_backfill', (False, True))
def test_actual_isolated_sqlite_fit_reuse_and_registry_isolation(tmp_path, horizon, use_backfill):
    from market.services.research_calendar import ResearchCalendarStore
    from market.services.research_corporate_actions import ResearchActionStore, ActionCoverage
    from market.services.research_2330_capital import COMPOSITE_SOURCE
    from market.services.research_minute_cache import SOURCE
    from market.services.research_price_store import ResearchPriceStore, PriceObservation, _utc
    from market.services.research_registry import ResearchRegistry
    from market.services.research_historical_minute_bootstrap import KIND, MODEL_ID

    since = date(2026,8,21)
    days = []
    d = since
    while len(days) < 61:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    until = days[-1]
    seen = datetime(2026,11,23,3,tzinfo=timezone.utc)
    cutoff = datetime(2026,11,24,3,30,tzinfo=timezone.utc)
    now = datetime(2026,11,25,tzinfo=timezone.utc)
    calendar = ResearchCalendarStore(tmp_path / 'v3-calendar-observations.sqlite3')
    actions = ResearchActionStore(tmp_path / 'v3-corporate-actions.sqlite3')
    minutes = ResearchPriceStore(tmp_path / 'v3-cached-minute-observations.sqlite3')
    for store in (calendar, actions, minutes):
        store.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',
        fetched_at=_utc(seen)), observed_at=seen)
    actions.append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,
        since,until,True,'a'*64,seen,seen,'synthetic-only')])
    rows = []
    for index, day in enumerate(days):
        price = Decimal(1000 + (index % 7) * 50)
        for offset in [*range(265),270]:
            start = datetime.combine(day,time(9),TAIPEI) + timedelta(minutes=offset)
            rows.append(PriceObservation('TWSE','2330','1m',SOURCE,start,
                start+timedelta(minutes=1),seen,seen,'synthetic-only',
                price,price,price,price,(10+index%3)*1000))
    if use_backfill:
        from dataclasses import replace
        from market.services.research_historical_minute_backfill import ARCHIVE,SOURCE as BACKFILL_SOURCE
        backfill=ResearchPriceStore(tmp_path/ARCHIVE)
        backfill.initialize()
        # Whole sessions split between old and newly acquired archives.
        legacy_rows=[row for row in rows if row.bar_start_at.astimezone(TAIPEI).date()>=days[30]]
        historical_rows=[replace(row,source=BACKFILL_SOURCE) for row in rows
                         if row.bar_start_at.astimezone(TAIPEI).date()<days[30]]
        assert minutes.append(legacy_rows)==len(legacy_rows)
        assert backfill.append(historical_rows)==len(historical_rows)
    else:
        assert minutes.append(rows) == len(rows)
    kwargs = dict(since=since,until=until,as_of=cutoff,horizon=horizon,clock=lambda:now,
                  use_historical_backfill=use_backfill)
    before = {p.name:p.read_bytes() for p in tmp_path.glob('*.sqlite3')}
    preview = run_historical_bootstrap(tmp_path, **kwargs)
    assert preview['status'] == 'ready_historical_research_only', preview
    assert preview['fit_calls'] == 0 and not (tmp_path / REGISTRY).exists()
    result = run_historical_bootstrap(tmp_path, execute=True,
                                      local_research_use_confirmed=True, **kwargs)
    assert result['status'] == 'historical_model_registered'
    assert result['fit_calls'] == 2 and result['registered_models'] == 1
    assert result['model']['historical_pit_certified'] is False
    assert result['model']['servable'] is False
    assert result['model']['holdout']['rows'] >= 15
    repeat = run_historical_bootstrap(tmp_path, execute=True,
                                      local_research_use_confirmed=True, **kwargs)
    assert repeat['status'] == 'existing_historical_model' and repeat['fit_calls'] == 0
    registry = ResearchRegistry(tmp_path / REGISTRY)
    assert len(registry.status()) == 1 and registry.status()[0]['artifact_kind'] == KIND
    with pytest.raises(ValueError):
        registry.load_shadow_run(model_id=MODEL_ID,version=result['version'],horizon=horizon,
                                 signal_at=datetime(2100,1,1,tzinfo=timezone.utc))
    assert all((tmp_path / name).read_bytes() == raw for name,raw in before.items())
    assert not (tmp_path / 'v3-intraday-model-registry.sqlite3').exists()
