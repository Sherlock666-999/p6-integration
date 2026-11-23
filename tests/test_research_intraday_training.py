"""Synthetic engineering fixtures only: no real market training or 2026 scoring."""
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command

from market.services.research_intraday_inputs import FEATURE_NAMES, FEATURE_VERSION, build_intraday_input
from market.services.research_intraday_models import (
    RECIPE, fit_intraday_model, evaluate_intraday_model, predict_intraday_model,
)
from market.services.research_intraday_training import (
    PLAN_SCHEMA, ROLES, MODEL_KIND, EVALUATION_KIND, ResearchIntradayRegistry, run_intraday_training,
    validate_split_plan, _role, _embargo,
)
from market.services.research_intraday_observations import ResearchIntradayObservationStore, intraday_target
from market.services.research_intraday_dataset import build_intraday_cash_dataset
from market.services.research_intraday_labels import IntradayMinuteReceipt
from market.services.research_price_store import ResearchPriceStore, PriceObservation, _utc
from market.services.research_features import ResearchFeatureStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ResearchActionStore, ActionCoverage
from market.services.research_return_evidence import ResearchReturnEvidenceStore, SessionConstraint
from market.services.research_2330_capital import COMPOSITE_SOURCE
from market.services.research_2330_tradability import SOURCE as CONSTRAINT_SOURCE
from market.services.research_minute_cache import SOURCE as MINUTE_SOURCE
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import CostProfile
from tests.intraday_receipt_helpers import archive_packet


NOW = datetime(2025, 7, 1, 12, tzinfo=timezone.utc)


def profile():
    return CostProfile('isolated-M1-training', date(2024, 1, 1), date(2025, 12, 31),
        D('.001425'), D('10'), D('20'), D('.003'), D('0'), 'synthetic QA only')


def split_plan(horizon=3):
    return dict(schema=PLAN_SCHEMA, exchange='TWSE', symbol='2330', horizon=horizon,
        feature_version=FEATURE_VERSION, recipe=RECIPE, embargo_sessions=5,
        target_contract=intraday_target(profile()),
        training=dict(**{'from': '2025-01-02', 'until': '2025-03-06'}),
        calibration=dict(**{'from': '2025-03-17', 'until': '2025-04-09'}),
        validation=dict(**{'from': '2025-04-22', 'until': '2025-05-15'}),
        test=dict(**{'from': '2025-05-28', 'until': '2025-06-20'}))


def weekdays(start, end):
    days = []
    while start <= end:
        if start.weekday() < 5:
            days.append(start)
        start += timedelta(days=1)
    return days


def example(day, *, horizon=3, hour=10, index=0):
    signal = datetime.combine(day, time(hour, 30), TAIPEI)
    end = datetime.combine(weekdays(day, day + timedelta(days=15))[horizon - 1], time(13, 31), TAIPEI)
    target = intraday_target(profile())
    values = {name: str((index % (i + 3)) / (i + 10)) for i, name in enumerate(FEATURE_NAMES)}
    values['breakdown'] = index % 2
    positive = index % 3 != 0
    return dict(sample_key=sha(dict(exchange='TWSE', symbol='2330', signal_at=_utc(signal), horizon=horizon, target=target)),
        signal_at=_utc(signal), actual_signal_at=_utc(signal + timedelta(seconds=20)), label_end_at=_utc(end),
        label_available_at=_utc(end + timedelta(hours=2)), observed_at=_utc(end + timedelta(hours=2, minutes=1)),
        features=values, label_win=int(positive), net_total_return='.02' if positive else '-.03',
        max_adverse_wealth_bound='-.04', observation_sha256=sha(['observation', day.isoformat(), hour, index]),
        feature_sha256=sha(['feature', day.isoformat(), hour, index]), label_input_sha256=sha(['label', day.isoformat(), hour, index]))


def numerical_cohorts(horizon=3):
    bounds = validate_split_plan(split_plan(horizon), horizon)
    return {role: [example(day, horizon=horizon, hour=hour, index=index + hour)
                   for index, day in enumerate(weekdays(start, end - timedelta(days=7)))
                   for hour in (10, 11, 12)] for role, (start, end) in bounds.items()}


def test_frozen_split_rejects_daily_target_wrong_horizon_and_calibration_after_validation():
    plan = split_plan()
    for bad in (dict(plan, horizon=5), dict(plan, symbol='2317'), dict(plan, embargo_sessions=0),
                dict(plan, feature_version='daily-shadow-price-v1'),
                dict(plan, calibration=plan['validation'], validation=plan['calibration'])):
        with pytest.raises(ValueError):
            validate_split_plan(bad, 3)
    from market.services.research_absolute_labels import absolute_cash_target_contract
    with pytest.raises(ValueError):
        validate_split_plan(dict(plan, target_contract=absolute_cash_target_contract(profile())), 3)


@pytest.mark.parametrize('horizon', (3, 5))
def test_six_dimensional_model_has_training_only_scaler_and_fixed_baseline(horizon):
    rows = numerical_cohorts(horizon)
    latest_observed = max(datetime.fromisoformat(row['observed_at']) for row in rows['calibration'])
    rows['calibration'][-1]['observed_at'] = latest_observed.astimezone(timezone(timedelta(hours=14))).isoformat()
    model = fit_intraday_model(rows['training'], rows['calibration'], horizon=horizon,
        target=split_plan(horizon)['target_contract'], trained_at=NOW, training_intent='a' * 64)
    assert len(model['means']) == len(model['scales']) == len(model['feature_names']) == 6
    assert len(model['logistic']) == 7  # six coefficients plus the intercept, not seven daily features
    assert model['fit_labels_observed_until'] == _utc(latest_observed)
    assert model['means'][0] == pytest.approx(sum(float(r['features']['day_return']) for r in rows['training']) / len(rows['training']))
    changed = deepcopy(rows['calibration'])
    for row in changed:
        row['features']['day_return'] = '1000'
    second = fit_intraday_model(rows['training'], changed, horizon=horizon,
        target=split_plan(horizon)['target_contract'], trained_at=NOW, training_intent='b' * 64)
    assert model['logistic'] == second['logistic'] and model['means'] == second['means']
    report = evaluate_intraday_model(model, rows['test'], evaluation_as_of=NOW)
    assert report['raw']['brier'] >= 0 and report['calibrated']['brier'] >= 0
    assert report['frequency_baseline']['logloss'] > 0 and report['net_return']['rmse'] >= 0
    assert report['input_sha256'] == sha(rows['test']) and not report['predictive_edge_verified']
    alternate = deepcopy(rows['test'])
    alternate[0]['signal_at'] = datetime.fromisoformat(alternate[0]['signal_at']).astimezone(timezone(timedelta(hours=-12))).isoformat()
    assert evaluate_intraday_model(model, alternate, evaluation_as_of=NOW)['signal_dates'] == report['signal_dates']
    with pytest.raises(ValueError, match='last fit label'):
        evaluate_intraday_model(model, rows['training'], evaluation_as_of=NOW)
    with pytest.raises(ValueError):
        evaluate_intraday_model(model, [example(date(2025, 5, 28), horizon=5 if horizon == 3 else 3)], evaluation_as_of=NOW)
    from market.services.daily_forecast_research import FEATURE_NAMES as DAILY_FEATURES
    with pytest.raises(ValueError, match='six-feature'):
        predict_intraday_model(model, features=dict.fromkeys(DAILY_FEATURES, 0))


def test_purge_checks_actual_observation_cutoff_and_whole_day_role_membership(tmp_path):
    plan = split_plan()
    bounds = validate_split_plan(plan, 3)
    rows = numerical_cohorts()['training']
    late = example(date(2025, 3, 3))
    late['observed_at'] = _utc(datetime(2025, 3, 6, tzinfo=TAIPEI))
    rows.append(late)
    document = dict(schema='intraday-eligible-cash-examples-v1', feature_names=list(FEATURE_NAMES),
                    horizon=3, target_contract=plan['target_contract'], examples=rows)
    with patch('market.services.research_intraday_training.build_intraday_cash_dataset',
               return_value=dict(document=document, dataset_sha256=sha(document), counts={})):
        chosen, detail = _role(ResearchIntradayObservationStore(tmp_path / 'v3-intraday-cash-observations.sqlite3'),
                               plan, 'training', bounds, NOW, 1000)
    assert detail['status'] == 'ready_engineering_only'
    assert detail['counts']['exclusions']['label_or_observation_reaches_exclusive_cutoff'] == 1
    assert late not in chosen
    assert len({row['signal_at'][11:13] for row in chosen}) == 3


def test_official_holiday_embargo_cannot_be_replaced_with_weekday_count(tmp_path):
    calendar = ResearchCalendarStore(tmp_path / 'calendar.sqlite3')
    calendar.initialize()
    seen = datetime(2024, 12, 1, tzinfo=TAIPEI)
    calendar.append_calendar(dict(exchange='TWSE', year=2025,
        closed_dates=['2025-03-06', '2025-03-07', '2025-03-10'],
        source_url='https://www.twse.com.tw/synthetic-calendar', fetched_at=_utc(seen)), observed_at=seen)
    missing, evidence = _embargo(calendar, validate_split_plan(split_plan(), 3), NOW)
    assert 'training_to_calibration_fewer_than_5_official_embargo_sessions' in missing
    assert len(evidence[0]['sessions']) == 4


def test_missing_archives_default_command_is_read_only_and_specific(tmp_path):
    plan_file = tmp_path / 'plan.json'
    plan_file.write_text(json.dumps(split_plan()), encoding='utf-8')
    output = StringIO()
    call_command('run_intraday_research_training', root=tmp_path, horizon=3, split_plan=plan_file, stdout=output)
    result = json.loads(output.getvalue())
    assert result['status'] == 'blocked_data' and result['fit_calls'] == 0
    assert 'missing_official_embargo_calendar' in result['missing']
    assert result['roles']['training']['missing'] == ['missing_intraday_observation_archive']
    assert list(tmp_path.iterdir()) == [plan_file]


@pytest.mark.parametrize('horizon,reported_horizon', ((126, 126), (True, True), (3, 3.0)))
def test_independent_registry_rejects_non_m1_or_noninteger_horizon(tmp_path, horizon, reported_horizon):
    registry = ResearchIntradayRegistry(tmp_path / 'isolated-registry.sqlite3')
    registry.initialize()
    report = dict(schema='intraday-fixed-evaluation-v1', horizon=reported_horizon,
                  research_only=True, servable=False)
    with pytest.raises(ValueError):
        registry.register_intraday_evaluation(horizon=horizon, report=report, manifest={'synthetic_only': True})
    assert registry.status() == []


def test_empty_sqlite_sidecars_are_stable_but_real_wal_changes_are_detected(tmp_path):
    import sqlite3
    from market.services.research_intraday_training import _source_fingerprint
    absent = _source_fingerprint(tmp_path)
    empty = tmp_path / 'v3-cached-price-observations.sqlite3'
    empty.touch()
    assert _source_fingerprint(tmp_path) != absent  # A primary empty DB is not a missing DB.
    empty.unlink()
    path = tmp_path / 'v3-calendar-observations.sqlite3'
    connection = sqlite3.connect(path)
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('CREATE TABLE synthetic_only(n INTEGER)')
    connection.execute('INSERT INTO synthetic_only VALUES(1)')
    connection.commit()
    connection.close()
    before = _source_fingerprint(tmp_path)
    primary_bytes = path.read_bytes()
    reader = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    assert reader.execute('SELECT n FROM synthetic_only').fetchone() == (1,)
    reader.close()  # SQLite itself may leave an empty WAL and an SHM file.
    Path(str(path) + '-journal').touch()
    assert _source_fingerprint(tmp_path) == before
    writer = sqlite3.connect(path)
    try:
        writer.execute('PRAGMA wal_autocheckpoint=0')
        writer.execute('INSERT INTO synthetic_only VALUES(2)')
        writer.commit()
        assert path.read_bytes() == primary_bytes
        assert _source_fingerprint(tmp_path) != before
    finally:
        writer.close()


def seed_archive(root):
    """Materialize invented original receipts and source histories in a pytest tmp root."""
    days = weekdays(date(2024, 12, 16), date(2025, 6, 30))
    calendars = ResearchCalendarStore(root / 'v3-calendar-observations.sqlite3')
    minutes = ResearchPriceStore(root / 'v3-cached-minute-observations.sqlite3')
    features = ResearchFeatureStore(root / 'v3-intraday-feature-observations.sqlite3')
    prices = ResearchPriceStore(root / 'v3-cached-price-observations.sqlite3')
    actions = ResearchActionStore(root / 'v3-corporate-actions.sqlite3')
    constraints = ResearchReturnEvidenceStore(root / 'v3-return-evidence.sqlite3')
    for store in (calendars, minutes, features, prices, actions, constraints):
        store.initialize()
    seen = datetime(2024, 12, 1, tzinfo=TAIPEI)
    for year in (2024, 2025):
        calendars.append_calendar(dict(exchange='TWSE', year=year, closed_dates=[],
            source_url='https://www.twse.com.tw/synthetic-calendar', fetched_at=_utc(seen)), observed_at=seen)
    receipts, daily, cached, executions, coverage = {}, [], [], [], []
    for index, day in enumerate(days):
        base = 100 + index % 8
        close = base + (0.5 if index % 2 else -0.5)
        packet = []
        for offset in range(271):
            started = datetime.combine(day, time(9), TAIPEI) + timedelta(minutes=offset)
            if time(13, 25) <= started.time() < time(13, 30):
                continue
            opening = base if offset == 0 else close
            packet.append(dict(date=started.isoformat(), open=opening, high=base + 1,
                               low=base - 1, close=close, volume=1))
        known = datetime.combine(day, time(15), TAIPEI)
        body = json.dumps(dict(symbol='2330', timeframe='1', exchange='TWSE', market='TSE', type='EQUITY',
                               data=packet), separators=(',', ':')).encode()
        url = 'https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/2330?timeframe=1&sort=asc&from=' + day.isoformat() + '&to=' + day.isoformat()
        receipts[day] = IntradayMinuteReceipt(body, url, known)
        sparse = [packet[i] for i in [*range(19), 88, 148, 208]]
        for sample, received in ((sparse[:20], datetime.combine(day, time(10, 29, 5), TAIPEI)),
                                 (sparse[:21], datetime.combine(day, time(11, 29, 5), TAIPEI)),
                                 (sparse[:22], datetime.combine(day, time(12, 29, 5), TAIPEI))):
            checksum = archive_packet(root, sample, received)
            for row in sample:
                start = datetime.fromisoformat(row['date'])
                cached.append(PriceObservation('TWSE', '2330', '1m', MINUTE_SOURCE, start,
                    start + timedelta(minutes=1), received, received, checksum,
                    *[D(str(row[key])) for key in ('open', 'high', 'low', 'close')], 1000))
        daily.append(PriceObservation('TWSE', '2330', 'D', 'TWSE_MI_INDEX_ALLBUT0999',
            datetime.combine(day, time(9), TAIPEI), datetime.combine(day, time(13, 30), TAIPEI),
            known, known, 'synthetic-daily-v1', D(base), D(base + 1), D(base - 1), D(str(close)), 1000000))
        executions.append(SessionConstraint('TWSE', '2330', CONSTRAINT_SOURCE, day, 'synthetic-v1', known, known,
            'https://www.twse.com.tw/synthetic-constraints', sha(day.isoformat()), 'synthetic QA only', True, D(40), D(160)))
        coverage.append(ActionCoverage('TWSE', '2330', COMPOSITE_SOURCE, days[0], day, True,
                                      sha(['coverage', day.isoformat()]), known, known, 'synthetic-' + day.isoformat()))
    minutes.append(cached)
    prices.append(daily)
    constraints.append_evidence(executions)
    actions.append_actions(coverages=coverage)
    observations = ResearchIntradayObservationStore(root / 'v3-intraday-cash-observations.sqlite3')
    bounds = validate_split_plan(split_plan(), 3)
    signal_days = [day for day in days if any(start <= day < stop for start, stop in bounds.values())]
    for day in signal_days:
        for hour in (10, 11, 12):
            signal = datetime.combine(day, time(hour, 30), TAIPEI)
            payload = build_intraday_input(minutes, calendars, signal_at=signal, receipt_root=root)
            assert payload['status'] == 'ready_intraday_input', payload['missing_reasons']
            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return (signal + timedelta(seconds=20)).astimezone(tz)
            with patch('market.services.research_features.datetime', Clock):
                features.save_feature(exchange='TWSE', symbol='2330', prediction_at=signal, feature_version=FEATURE_VERSION,
                    input_sha256=payload['input_sha256'], source_cutoff=datetime.fromisoformat(payload['source_cutoff']), features=payload)
            for horizon in (3, 5):
                exit_day = days[days.index(day) + horizon - 1]
                computed = datetime.combine(exit_day, time(15, 1), TAIPEI)
                observed = observations.observe(signal_at=signal, horizon=horizon, profile=profile(),
                    entry_receipt=receipts[day], exit_receipt=receipts[exit_day], execute=True, clock=lambda: computed)
                assert observed['record']['status'] == 'ready_research_label', observed['record']['evaluation']['missing']
    return root


@pytest.fixture(scope='module')
def synthetic_archive(tmp_path_factory):
    return seed_archive(tmp_path_factory.mktemp('synthetic-M1-training'))


def test_original_receipts_to_fit_evaluate_and_immutable_retry_for_both_horizons(synthetic_archive):
    root = synthetic_archive
    registry = ResearchIntradayRegistry(root / 'v3-intraday-model-registry.sqlite3')
    for horizon in (3, 5):
        options = dict(horizon=horizon, plan=split_plan(horizon), clock=lambda: NOW)
        with patch('market.services.research_intraday_training.fit_intraday_model', side_effect=AssertionError('dry-run fit')):
            planned = run_intraday_training(root, **options)
            absent = run_intraday_training(root, mode='evaluate', **options)
        assert planned['training_ready'] and planned['evaluation_ready']
        assert planned['fit_calls'] == absent['fit_calls'] == 0
        assert 'no_frozen_M1_model_for_declared_training_intent' in absent['missing']
        trained = run_intraday_training(root, mode='train', **options)
        assert trained['fit_calls'] == 4 and trained['registered_models'] == 1
        assert trained['roles']['test']['status'] == 'not_read_in_training_mode'
        with patch('market.services.research_intraday_training.fit_intraday_model', side_effect=AssertionError('repeat/evaluate fit')):
            repeated = run_intraday_training(root, mode='train', **options)
            evaluated = run_intraday_training(root, mode='evaluate', **options)
            # An unrelated retained body changes the file fingerprint, never the frozen cohort.
            (root / 'v3-intraday-original-receipts' / 'isolated-unrelated.txt').write_text('synthetic unrelated bytes')
            again = run_intraday_training(root, mode='evaluate', **options)
        assert repeated['fit_calls'] == evaluated['fit_calls'] == again['fit_calls'] == 0
        assert repeated['registered_models'] == 0 and evaluated['registered_evaluations'] == 1
        assert again['registered_evaluations'] == 0 and again['evaluation'] == evaluated['evaluation']
        assert not evaluated['evaluation']['predictive_edge_verified']
        with pytest.raises(ValueError, match='not a prospective shadow'):
            registry.load_shadow_run(model_id='intraday-fixed-2330', version=trained['training_intent_sha256'],
                                     horizon=horizon, signal_at=datetime.now(timezone.utc) + timedelta(seconds=1))
    assert len(registry.status()) == 4
    assert {row['artifact_kind'] for row in registry.status()} == {MODEL_KIND, EVALUATION_KIND}


def test_training_does_not_read_unmatured_test_and_source_change_discards_candidate(synthetic_archive):
    root = synthetic_archive
    plan = split_plan()
    plan['test'] = {'from': '2026-02-02', 'until': '2026-03-02'}  # no 2026 calendar in this synthetic archive
    import market.services.research_intraday_training as module
    original = module.build_intraday_cash_dataset
    calls = []
    def bounded(*args, **kwargs):
        calls.append(kwargs['as_of'])
        assert kwargs['as_of'] < datetime(2025, 4, 10, tzinfo=TAIPEI)
        return original(*args, **kwargs)
    with patch.object(module, 'build_intraday_cash_dataset', bounded):
        done = run_intraday_training(root, horizon=3, plan=plan, mode='train', clock=lambda: NOW)
    assert len(calls) == 2 and done['registered_models'] == 1
    changed_plan = deepcopy(plan)
    changed_plan['test']['until'] = '2026-03-03'
    fit = module.fit_intraday_model
    def mutate(*args, **kwargs):
        model = fit(*args, **kwargs)
        (root / 'v3-intraday-original-receipts' / 'isolated-source-change.txt').write_text('source changed during fit')
        return model
    before = ResearchIntradayRegistry(root / 'v3-intraday-model-registry.sqlite3').status()
    with patch.object(module, 'fit_intraday_model', mutate), pytest.raises(ValueError, match='candidate discarded'):
        run_intraday_training(root, horizon=3, plan=changed_plan, mode='train', clock=lambda: NOW)
    assert ResearchIntradayRegistry(root / 'v3-intraday-model-registry.sqlite3').status() == before


def test_late_withdrawal_preserves_frozen_fit_but_wins_at_new_data_cutoff(synthetic_archive):
    root = synthetic_archive
    options = dict(horizon=3, plan=split_plan(), mode='train', clock=lambda: NOW)
    original = run_intraday_training(root, **options)
    store = ResearchIntradayObservationStore(root / 'v3-intraday-cash-observations.sqlite3')
    first = store.snapshot(as_of=NOW, horizon=3)[0]['record']
    withdrawn_at = NOW + timedelta(days=1)
    actions = ResearchActionStore(root / 'v3-corporate-actions.sqlite3')
    label = first['evaluation']['label']
    actions.append_actions(coverages=[ActionCoverage('TWSE', '2330', COMPOSITE_SOURCE,
        date.fromisoformat(label['entry_date']), date.fromisoformat(label['exit_date']), False,
        'f' * 64, withdrawn_at, withdrawn_at, 'synthetic-post-cutoff-withdrawal')])
    receipts = {}
    for name in ('entry', 'exit'):
        source = first['receipts'][name]
        receipts[name] = IntradayMinuteReceipt((root / source['body_file']).read_bytes(),
            source['source_url'], datetime.fromisoformat(source['received_at']))
    changed = store.observe(signal_at=datetime.fromisoformat(first['signal_at']), horizon=3,
        profile=profile(), entry_receipt=receipts['entry'], exit_receipt=receipts['exit'],
        execute=True, clock=lambda: withdrawn_at)
    assert changed['record']['change_kind'] == 'ready_label_withdrawal'
    assert changed['record']['previous_observation_key'] == first['observation_key']
    with patch('market.services.research_intraday_training.fit_intraday_model', side_effect=AssertionError('late withdrawal refit')):
        repeated = run_intraday_training(root, **dict(options, clock=lambda: withdrawn_at + timedelta(seconds=1)))
    assert repeated['fit_calls'] == repeated['registered_models'] == 0
    assert repeated['training_intent_sha256'] == original['training_intent_sha256']
    current = build_intraday_cash_dataset(store, as_of=withdrawn_at + timedelta(seconds=1), horizon=3)
    assert first['sample_key'] not in {row['sample_key'] for row in current['document']['examples']}
    assert any(row['sample_key'] == first['sample_key'] and row['reason'] == 'latest_intraday_observation_not_ready'
               for row in current['excluded'])
    assert current['missing'] == ['explicit_frozen_split_plan_required_use_run_intraday_research_training']
