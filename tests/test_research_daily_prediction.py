"""Isolated synthetic controller tests, never historical strategy performance."""
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
from tests.test_research_cash_training import cash_datasets, dataset
from tests.test_research_shadow import inputs

from market.services.research_daily_prediction import run_daily_prediction, cash_preflight
from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_shadow_inputs import TAIPEI
from market.services.research_target_contracts import cash_target_contract
from market.services.trading_costs import CostProfile

SIGNAL = datetime(2026, 11, 23, 20, tzinfo=TAIPEI)


@pytest.fixture
def stores(tmp_path):
    result = [Mock(path=tmp_path / (str(i) + '.sqlite3')) for i in range(7)]
    result.append(ResearchPriceStore(tmp_path / 'jobs.sqlite3'))
    # Real source fixtures are tested elsewhere; these mocks isolate orchestration.
    for store in result[:3]: store.path.touch()
    result[1].sessions_as_of.return_value = dict(status='available', sessions=[SIGNAL.date()])
    result[2].universe_as_of.return_value = [dict(symbol='2330', active=True, currency='TWD', lot_size=1000)]
    result[3].save_feature.return_value = True
    return result


def run(stores, when=SIGNAL, **kwargs):
    return run_daily_prediction(*stores, exchange='TWSE', clock=lambda: when, **kwargs)


def test_early_preflight_creates_nothing(stores):
    assert run(stores, SIGNAL - timedelta(seconds=1), execute=True)['status'] == 'waiting'
    assert not stores[-1].path.exists()
    stores[1].sessions_as_of.assert_not_called()


def test_explicit_2330_parallel_families_share_job_without_early_inference(stores):
    models=[dict(model_id=family,version='isolated-v1',horizon=h)
        for family in ('2330-raw-logistic-runtime-v1','2330-C1-logistic-runtime-v1') for h in (3,5)]
    result=run(stores,SIGNAL-timedelta(seconds=1),models=models,symbols=['2330'],execute=True)
    assert result['status']=='waiting' and result['predictions_inserted']==0
    assert not stores[-1].path.exists()
    stores[4].status.assert_not_called()
    with pytest.raises(ValueError):run(stores,models=models,symbols=['2881'])
    with pytest.raises(ValueError):run(stores,models=models+[models[0]],symbols=['2330'])
    with pytest.raises(ValueError):run(stores,models=[models[0],dict(models[0],version='different')],symbols=['2330'])


@pytest.mark.parametrize('closed', [False, True])
def test_late_job_never_reconstructs_missed_predictions(stores, closed):
    if closed: stores[1].sessions_as_of.return_value['sessions'] = []
    result = run(stores, SIGNAL + timedelta(minutes=6), execute=True)
    assert result['status'] == ('closed' if closed else 'missed')
    assert result['features_inserted'] == result['predictions_inserted'] == 0
    again = run(stores, SIGNAL + timedelta(minutes=8), execute=True)
    assert again['reused'] is True
    assert len(stores[-1].runs()) == 1
    stores[3].initialize.assert_not_called()
    stores[6].save.assert_not_called()


def test_missing_calendar_is_explicit_and_dryrun_does_not_create_ledger(stores):
    stores[1].sessions_as_of.return_value['status'] = 'missing'
    result = run(stores)
    assert result['missing'] == ['official_calendar_unavailable_at_signal']
    assert not stores[-1].path.exists()


def test_ready_inputs_saved_once_without_inventing_model(stores, monkeypatch):
    payload = dict(status='ready', missing_reasons=[], input_sha256='a' * 64,
                   source_cutoff=_utc(SIGNAL - timedelta(hours=6)))
    builder = Mock(return_value=payload)
    monkeypatch.setattr('market.services.research_daily_prediction.build_shadow_input', builder)
    first = run(stores, execute=True)
    second = run(stores, execute=True)
    assert first['ready'] == first['features_inserted'] == 1
    assert first['predictions_inserted'] == second['features_inserted'] == 0
    assert second['reused'] is True
    assert first['missing'] == ['no_explicit_shadow_model']
    builder.assert_called_once()
    assert builder.call_args.kwargs['source'] == 'TWSEOfficialDailyOpenData'
    stores[6].save.assert_not_called()


def test_overlapping_job_is_busy_and_does_not_build_inputs(stores):
    # Capture exact key using a completed audit, then turn its lease into live contention.
    run(stores, SIGNAL + timedelta(minutes=6), execute=True)
    job = stores[-1].runs()[0]
    with stores[-1]._connect('rw') as connection:
        connection.execute('UPDATE research_job_run SET status=?', ('interrupted',))
    assert stores[-1].claim_job(job['job_key'], now=SIGNAL, seconds=360)
    assert run(stores, execute=True)['status'] == 'busy'
    stores[2].universe_as_of.assert_not_called()


def test_bad_one_stock_does_not_discard_other_stock(stores, monkeypatch):
    stores[2].universe_as_of.return_value *= 2
    stores[2].universe_as_of.return_value[1] = dict(symbol='2881', active=True, currency='TWD', lot_size=1000)
    monkeypatch.setattr('market.services.research_daily_prediction.build_shadow_input',
                        Mock(side_effect=[ValueError('bad source'), dict(status='blocked_data', missing_reasons=['missing_prices'])]))
    result = run(stores, execute=True)
    assert len(result['results']) == 2
    assert result['results'][0]['missing'] == ['invalid_or_unavailable_retained_input']
    assert result['results'][1]['missing'] == ['missing_prices']
    assert result['ready'] == 0


def test_2330_missing_warmup_reports_exact_dates_and_never_fits(stores,monkeypatch):
    missing=['2026-11-20']
    builder=Mock(return_value=dict(status='blocked_data',
        missing_reasons=['observed_available_daily_price_window_incomplete'],
        provenance=dict(missing_price_dates=missing)))
    monkeypatch.setattr('market.services.research_daily_prediction.build_shadow_input',builder)
    result=run(stores,symbols=['2330'],execute=True)
    assert result['status']=='blocked_data' and result['predictions_inserted']==0
    assert result['results'][0]['missing_price_dates']==missing
    assert run(stores,symbols=['2330'],execute=True)['results'][0]['missing_price_dates']==missing
    builder.assert_called_once()
    stores[3].save_feature.assert_not_called()


def test_exact_cash_model_requires_future_calendar_and_cost_dates(stores):
    profile = CostProfile('test', SIGNAL.date(), SIGNAL.date() + timedelta(days=2),
        Decimal('.001425'), Decimal('10'), Decimal('20'), Decimal('.003'), Decimal('0'), 'synthetic')
    artifact = dict(target_contract=cash_target_contract(profile))
    assert cash_preflight({}, stores[1], exchange='TWSE', signal_at=SIGNAL, horizon=3) == ['exact_cash_target_required']
    stores[1].sessions_as_of.return_value = dict(status='missing', sessions=[])
    assert cash_preflight(artifact, stores[1], exchange='TWSE', signal_at=SIGNAL, horizon=3) == ['holding_calendar_missing_year']
    stores[1].sessions_as_of.return_value = dict(status='available',
        sessions=[SIGNAL.date() + timedelta(days=i) for i in range(4)], sources=[dict(available_at=_utc(SIGNAL))])
    assert cash_preflight(artifact, stores[1], exchange='TWSE', signal_at=SIGNAL, horizon=3) == ['holding_dates_outside_verified_cost_window']


@pytest.mark.parametrize('models', [[dict(model_id='x', version='v', horizon=True)],
    [dict(model_id='x', version='v', horizon=3)] * 2])
def test_invalid_model_selection_has_no_side_effects(stores, models):
    with pytest.raises(ValueError): run(stores, models=models, execute=True)
    assert not stores[-1].path.exists()


def test_aliasing_output_and_source_archives_rejected(stores):
    stores[3].path = stores[0].path
    with pytest.raises(ValueError): run(stores, execute=True)


def test_explicit_fugle_model_free_source_is_scoped_and_idempotent(stores,monkeypatch):
    builder=Mock(return_value=dict(status='ready',missing_reasons=[],input_sha256='a'*64,
                                  source_cutoff=_utc(SIGNAL-timedelta(hours=6))))
    monkeypatch.setattr('market.services.research_daily_prediction.build_shadow_input',builder)
    result=run(stores,execute=True,price_source='FugleHistoricalProvider',symbols=['2330'])
    assert result['price_source']=='FugleHistoricalProvider' and result['symbols']==['2330']
    assert result['features_inserted']==1 and result['predictions_inserted']==0
    assert builder.call_args.kwargs['source']=='FugleHistoricalProvider'
    assert run(stores,execute=True,price_source='FugleHistoricalProvider',symbols=['2330'])['reused']
    assert builder.call_count==1
    # Default official scope retains its own job identity; no hidden fallback.
    run(stores,execute=True)
    assert builder.call_args.kwargs['source']=='TWSEOfficialDailyOpenData'
    assert len(stores[-1].runs())==2


@pytest.mark.parametrize('options',[
    dict(price_source='TPEXOfficialDailyOpenData'),dict(price_source=[]),
    dict(price_source='FugleHistoricalProvider'),
    dict(price_source='FugleHistoricalProvider',symbols=['2330'],models=[dict(model_id='x',version='v',horizon=3)]),
    dict(symbols=['2330','2330']),dict(symbols=[True])])
def test_invalid_or_unqualified_source_scope_fails_before_any_side_effect(stores,options):
    with pytest.raises(ValueError): run(stores,execute=True,**options)
    stores[1].sessions_as_of.assert_not_called()
    assert not stores[-1].path.exists()


def test_missing_selected_company_does_not_fall_back_to_another_stock(stores):
    result=run(stores,execute=True,price_source='FugleHistoricalProvider',symbols=['6488'])
    assert result['missing']==['requested_company_unavailable_at_signal']
    assert result['ready']==0 and result['features_inserted']==0


def test_fugle_observation_writes_validated_snapshot_with_synthetic_archives(inputs,tmp_path,monkeypatch):
    from dataclasses import replace
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_shadow_inputs import validate_shadow_input,FEATURE_VERSION
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None): return SIGNAL.astimezone(tz) if tz else SIGNAL.replace(tzinfo=None)
    monkeypatch.setattr('market.services.research_features.datetime',Clock)
    prices,calendars,rows=inputs
    prices.append([replace(row,source='FugleHistoricalProvider') for row in rows])
    company=Mock(path=tmp_path/'company.sqlite3');company.path.touch()
    company.universe_as_of.return_value=[dict(symbol='2330',active=True,currency='TWD',lot_size=1000)]
    features=ResearchFeatureStore(tmp_path/'fugle-features.sqlite3')
    others=[Mock(path=tmp_path/(name+'.sqlite3')) for name in ('registry','governance','predictions')]
    jobs=ResearchPriceStore(tmp_path/'fugle-jobs.sqlite3')
    result=run_daily_prediction(prices,calendars,company,features,*others,jobs,exchange='TWSE',
        price_source='FugleHistoricalProvider',symbols=['2330'],execute=True,clock=lambda:SIGNAL)
    assert result['features_inserted']==1 and result['predictions_inserted']==0
    saved=features.load_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=FEATURE_VERSION)
    validate_shadow_input(saved['features'])
    assert saved['features']['provenance']['source']=='FugleHistoricalProvider'
    assert all(row[3]=='FugleHistoricalProvider' for row in saved['features']['provenance']['price_rows'])
    assert not any(store.path.exists() for store in others)


def test_real_archives_capture_pit_features_without_model_or_mysql(tmp_path, monkeypatch):
    from dataclasses import replace
    from datetime import time
    from io import StringIO
    import json
    from django.core.management import call_command
    from market.services.research_calendar import ResearchCalendarStore
    from market.services.research_companies import ResearchCompanyStore, CompanyObservation
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_registry import ResearchRegistry
    from market.services.research_governance import ResearchGovernance
    from market.services.research_shadow import ResearchShadowStore
    from market.services.research_price_store import PriceObservation
    from market.services.research_shadow_inputs import validate_shadow_input, FEATURE_VERSION

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None): return SIGNAL.astimezone(tz) if tz else SIGNAL.replace(tzinfo=None)
    monkeypatch.setattr('market.services.research_features.datetime', Clock)
    # This fixture calendar is explicitly synthetic. No network or live DB is used.
    prices = ResearchPriceStore(tmp_path / 'prices.sqlite3'); prices.initialize()
    calendars = ResearchCalendarStore(tmp_path / 'calendar.sqlite3'); calendars.initialize()
    first = SIGNAL - timedelta(days=80)
    calendars.append_calendar(dict(exchange='TWSE', year=2026, closed_dates=[],
        source_url='https://www.twse.com.tw/fixture-calendar', fetched_at=_utc(first)), observed_at=first)
    companies = ResearchCompanyStore(tmp_path / 'companies.sqlite3'); companies.initialize()
    company = CompanyObservation('TWSE', '2330', 'Synthetic', (), '24', True, 'TWD', 1000,
        'synthetic', first.date(), first, first, 'v1')
    companies.append_companies([company])
    days = [SIGNAL.date() - timedelta(days=i) for i in range(60)]
    days = sorted(day for day in days if day.weekday() < 5)[-21:]
    rows = [PriceObservation('TWSE', '2330', 'D', 'TWSEOfficialDailyOpenData',
        datetime.combine(day, time(0), TAIPEI), datetime.combine(day, time(13, 30), TAIPEI),
        datetime.combine(day, time(14), TAIPEI), datetime.combine(day, time(14), TAIPEI), 'v1',
        Decimal(100 + i), Decimal(102 + i), Decimal(99 + i), Decimal(101 + i), 1000 + i)
        for i, day in enumerate(days)]
    prices.append(rows)
    # A later correction must not replace the signal-time price evidence.
    prices.append([replace(rows[-1], revision='late', high=Decimal(1000), close=Decimal(999),
                           first_seen_at=SIGNAL + timedelta(seconds=1), available_at=SIGNAL + timedelta(seconds=1))])
    features = ResearchFeatureStore(tmp_path / 'features.sqlite3')
    registry = ResearchRegistry(tmp_path / 'registry.sqlite3')
    governance = ResearchGovernance(tmp_path / 'governance.sqlite3')
    predictions = ResearchShadowStore(tmp_path / 'predictions.sqlite3')
    jobs = ResearchPriceStore(tmp_path / 'jobs.sqlite3')
    args = (prices, calendars, companies, features, registry, governance, predictions, jobs)
    dry = run_daily_prediction(*args, exchange='TWSE', clock=lambda: SIGNAL)
    assert dry['ready'] == 1 and not features.path.exists() and not jobs.path.exists()
    result = run_daily_prediction(*args, exchange='TWSE', execute=True, clock=lambda: SIGNAL)
    assert result['features_inserted'] == 1 and result['predictions_inserted'] == 0
    saved = features.load_feature(exchange='TWSE', symbol='2330', prediction_at=SIGNAL, feature_version=FEATURE_VERSION)
    validate_shadow_input(saved['features'])
    assert saved['features']['features']['return_1d'] < .02
    assert not registry.path.exists() and not governance.path.exists() and not predictions.path.exists()
    output = StringIO()
    # CLI uses actual clock and cannot accept a backdated signal or caller clock.
    call_command('run_daily_research_prediction', **dict(zip(
        ('prices','calendars','companies','features','registry','governance','predictions','jobs'),
        (store.path for store in args))), exchange='TWSE', stdout=output)
    assert json.loads(output.getvalue())['production_predictions_enabled'] is False


@pytest.mark.parametrize('activated', [True, False])
def test_controller_runs_only_registered_activated_exact_cash_model(inputs, dataset, tmp_path, monkeypatch, activated):
    from dataclasses import replace
    from uuid import uuid4
    from market.services.research_companies import ResearchCompanyStore, CompanyObservation
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_registry import ResearchRegistry
    from market.services.research_governance import ResearchGovernance
    from market.services.research_shadow import ResearchShadowStore
    from market.services.research_shadow_models import train_shadow_model

    class Clock(datetime):
        current = SIGNAL - timedelta(minutes=30)
        @classmethod
        def now(cls, tz=None): return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)
    for name in ('research_registry', 'research_features', 'research_governance', 'research_shadow'):
        monkeypatch.setattr('market.services.' + name + '.datetime', Clock)
    model = train_shadow_model(*dataset, horizon=3, trained_at=SIGNAL - timedelta(hours=1),
                               valid_from=SIGNAL, expires_at=SIGNAL + timedelta(days=7))
    registry = ResearchRegistry(tmp_path / 'registry.sqlite3'); registry.initialize()
    identity = dict(model_id='synthetic-cash', version='v1', horizon=3)
    registry.register_shadow_model(**identity, artifact=model, manifest={'scope': 'isolated_synthetic'})
    governance = ResearchGovernance(tmp_path / 'governance.sqlite3'); governance.initialize()
    for revision, action in enumerate(('register', 'shadow') if activated else ('register',)):
        governance.transition(registry, identity=identity, action=action, expected_revision=revision, request_id=uuid4().hex)
    companies = ResearchCompanyStore(tmp_path / 'companies.sqlite3'); companies.initialize()
    first = SIGNAL - timedelta(days=70)
    companies.append_companies([CompanyObservation('TWSE', '2330', 'Synthetic', (), '24', True,
        'TWD', 1000, 'synthetic', first.date(), first, first, 'v1')])
    prices, calendars, rows = inputs
    prices.append([replace(row, source='TWSEOfficialDailyOpenData') for row in rows])
    features = ResearchFeatureStore(tmp_path / 'daily-features.sqlite3')
    predictions = ResearchShadowStore(tmp_path / 'predictions.sqlite3')
    jobs = ResearchPriceStore(tmp_path / 'jobs.sqlite3')
    Clock.current = SIGNAL + timedelta(seconds=5)
    arguments = (prices, calendars, companies, features, registry, governance, predictions, jobs)
    result = run_daily_prediction(*arguments, exchange='TWSE', models=[identity], execute=True, clock=lambda: Clock.current)
    assert result['features_inserted'] == 1
    assert result['predictions_inserted'] == int(activated)
    if not activated:
        assert not predictions.path.exists()
        assert result['results'][0]['missing'] == ['shadow_activation_or_inference_blocked']
        return
    records = predictions.history(as_of=Clock.current)
    assert len(records) == 1 and records[0]['record']['servable'] is False
    assert records[0]['record']['target_contract'] == model['target_contract']
    assert result['requests'] == result['mysql_writes'] == 0
    Clock.current += timedelta(hours=1)
    monkeypatch.setattr('market.services.research_shadow.predict_shadow_model',
                        Mock(side_effect=AssertionError('unexpected second inference')))
    again = run_daily_prediction(*arguments, exchange='TWSE', models=[identity], execute=True, clock=lambda: Clock.current)
    assert again['reused'] is True and again['predictions_inserted'] == 0
