"""Isolated end-to-end evaluator fixtures; no real performance is manufactured."""
from datetime import datetime, timedelta
from io import StringIO
import json
import hashlib

import pytest
from django.core.management import call_command

from tests.test_research_settlement_inputs import archive_set, SIGNAL, ASOF, SOURCE, constraint
from tests.test_research_cash_training import cash_datasets
from market.services.research_result_evaluation import evaluate_results
from market.services.research_features import ResearchFeatureStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_shadow_inputs import build_shadow_input, FEATURE_VERSION
from market.services.research_price_store import _utc


@pytest.fixture
def system(archive_set,tmp_path,monkeypatch):
    stores,args=archive_set
    class ClockType(type):
        def __instancecheck__(cls, value): return isinstance(value, datetime)
    class Clock(datetime, metaclass=ClockType):
        current=SIGNAL+timedelta(seconds=5)
        @classmethod
        def now(cls,tz=None):return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)
    for name in ('research_features','research_observed_labels','research_shadow_outcomes'):
        monkeypatch.setattr('market.services.'+name+'.datetime',Clock)
    features=ResearchFeatureStore(tmp_path/'features.sqlite3');features.initialize()
    payload=build_shadow_input(stores[0],stores[1],exchange='TWSE',symbol='2330',source=SOURCE,signal_at=SIGNAL)
    features.save_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=FEATURE_VERSION,
        input_sha256=payload['input_sha256'],source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload)
    predictions=ResearchShadowStore(tmp_path/'predictions.sqlite3')
    labels=ResearchObservedLabelStore(tmp_path/'labels.sqlite3')
    outcomes=ResearchShadowOutcomeStore(tmp_path/'outcomes.sqlite3')
    Clock.current=ASOF
    options={key:args[key] for key in ('exchange','action_source','constraint_source','benchmark_exchange',
                                     'benchmark_symbol','benchmark_source','profile')}
    return (*stores,features,predictions,labels,outcomes),options,Clock


def test_dryrun_and_repeated_realized_evaluation_do_not_duplicate_labels(system):
    stores,args,clock=system
    dry=evaluate_results(*stores,**args,clock=lambda:clock.current)
    assert dry['feature_signals']==1 and dry['labels_inserted']==0
    assert dry['states']=={'observed:ready_research_label':1,'observed:pending_maturity':1}
    assert not stores[6].path.exists() and not stores[7].path.exists()
    first=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    second=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert first['labels_inserted']==2 and second['labels_inserted']==0
    assert first['outcomes_inserted']==0 and first['production_predictions_enabled'] is False
    assert first['requests']==first['mysql_writes']==0


def test_constraint_withdrawal_retains_history_and_withdraws_ready_label(system):
    from dataclasses import replace
    stores,args,clock=system
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    clock.current+=timedelta(hours=1)
    stores[3].append_evidence([replace(constraint(),revision='withdrawn',first_seen_at=clock.current,
        available_at=clock.current,tradable=None,limit_down=None,limit_up=None)])
    changed=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert changed['labels_inserted']==1
    assert changed['states']['observed:blocked_data']==1
    history=stores[6].snapshot(as_of=clock.current,horizon=3)
    assert len(history)==2
    assert history[0]['record']['status']=='blocked_data' and history[0]['record']['label_win'] is None
    assert history[1]['record']['status']=='ready_research_label'


def test_calendar_withdrawal_removes_saved_samples_and_recovery_is_append_only(system):
    from market.services.research_initial_dataset import build_initial_cash_dataset
    stores,args,clock=system
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    first=stores[6].snapshot(as_of=clock.current,horizon=3)[0]
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==1
    clock.current+=timedelta(hours=1)
    def revise(closed):
        stores[1].append_calendar(dict(exchange='TWSE',year=2026,closed_dates=closed,
            source_url='https://www.twse.com.tw/isolated-calendar',fetched_at=_utc(clock.current)),observed_at=clock.current)
    revise([SIGNAL.date().isoformat()])
    dry=evaluate_results(*stores,**args,clock=lambda:clock.current)
    assert dry['labels_inserted']==0 and stores[6].snapshot(as_of=clock.current,horizon=3)==[first]
    changed=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert changed['labels_inserted']==2
    latest=stores[6].snapshot(as_of=clock.current,horizon=3)[0]['record']
    assert latest['status']=='blocked_data' and latest['missing_reason']=='signal_not_scheduled'
    assert latest['label'] is None and latest['label_win'] is None
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==0
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['labels_inserted']==0
    clock.current+=timedelta(hours=1);revise([])
    restored=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    history=stores[6].snapshot(as_of=clock.current,horizon=3)
    assert restored['labels_inserted']==2 and history[0]['record']['status']=='ready_research_label'
    assert history[-1]==first and len(history)==3
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==1


def test_unreadable_settlement_source_withdraws_then_restores_same_evidence(system,monkeypatch):
    from market.services.research_initial_dataset import build_initial_cash_dataset
    from market.services import research_result_evaluation as module
    stores,args,clock=system
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    original=module.build_realized_inputs
    def unreadable(*args,**kwargs):raise OSError('isolated unavailable source')
    clock.current+=timedelta(hours=1)
    monkeypatch.setattr(module,'build_realized_inputs',unreadable)
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['labels_inserted']==2
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==0
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['labels_inserted']==0
    clock.current+=timedelta(hours=1);monkeypatch.setattr(module,'build_realized_inputs',original)
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['labels_inserted']==2
    history=stores[6].snapshot(as_of=clock.current,horizon=3)
    assert len(history)==3 and history[0]['record']['status']=='ready_research_label'
    assert history[0]['record']['evidence_key']==history[-1]['record']['evidence_key']
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==1


def test_equal_cutoff_and_clock_use_append_order_for_withdrawal_and_restoration(system,monkeypatch):
    from market.services.research_initial_dataset import build_initial_cash_dataset
    from market.services import research_result_evaluation as module
    stores,args,clock=system
    original=module.build_realized_inputs
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    def unavailable(*args,**kwargs):raise OSError('isolated temporary outage')
    monkeypatch.setattr(module,'build_realized_inputs',unavailable)
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==0
    monkeypatch.setattr(module,'build_realized_inputs',original)
    evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    history=stores[6].snapshot(as_of=clock.current,horizon=3)
    assert len({(item['record']['as_of'],item['record']['computed_at']) for item in history})==1
    assert [item['record']['revision'] for item in history]==[3,2,1]
    assert build_initial_cash_dataset(stores[4],stores[6],horizon=3,as_of=clock.current)['counts']['unique_samples']==1


def test_calendar_failure_withdraws_existing_prediction_result_without_a_false_return(system):
    from market.services.research_target_contracts import cash_target_contract
    stores,args,clock=system
    # A synthetic retained prediction exercises settlement, not model approval.
    predicted=_utc(SIGNAL+timedelta(seconds=10))
    record=dict(exchange='TWSE',symbol='2330',model_id='isolated',model_version='v1',horizon=3,
        signal_at=_utc(SIGNAL),prediction_at=predicted,mode='prospective_shadow',
        validation_status='research_only',servable=False,target_contract=cash_target_contract(args['profile']))
    raw=json.dumps(record,sort_keys=True,separators=(',',':'));checksum=hashlib.sha256(raw.encode()).hexdigest()
    stores[5].initialize()
    with stores[5]._connect('rw') as connection:
        connection.execute('''INSERT INTO research_shadow_prediction
            (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)''',('TWSE','2330','isolated','v1',3,_utc(SIGNAL),raw,checksum,predicted))
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['outcomes_inserted']==1
    first=stores[7].history(as_of=clock.current)[0]
    assert first['record']['status']=='settled_research'
    clock.current+=timedelta(hours=1)
    # Renaming the test-only calendar simulates a missing source archive.
    parked=stores[1].path.with_suffix('.unavailable')
    stores[1].path.rename(parked)
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['outcomes_inserted']==1
    latest=stores[7].history(as_of=clock.current)[0]['record']
    assert latest['status']=='blocked_data' and latest['label']['missing_reason']=='missing_calendar_archive'
    assert latest['label']['net_total_return'] is None and latest['label_win'] is None
    assert latest['eligible_for_target_matched_research_evaluation'] is False
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['outcomes_inserted']==0
    clock.current+=timedelta(hours=1);parked.rename(stores[1].path)
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['outcomes_inserted']==1
    history=stores[7].history(as_of=clock.current)
    assert len(history)==3 and history[-1]==first
    assert history[0]['record']['status']=='settled_research'
    assert history[0]['record']['eligible_for_target_matched_research_evaluation'] is True
    assert evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)['outcomes_inserted']==0


def test_missing_cost_configuration_never_assumes_a_fee_profile(system):
    stores,args,clock=system
    result=evaluate_results(*stores,**dict(args,profile=None),execute=True,clock=lambda:clock.current)
    assert result['missing']=={'observed_cost_profile_not_configured':2}
    assert result['labels_inserted']==0 and not stores[6].path.exists()


def test_evaluator_uses_explicit_fugle_path_without_official_fallback(system):
    stores,args,clock=system
    result=evaluate_results(*stores,**args,price_source='FugleHistoricalProvider',clock=lambda:clock.current)
    assert result['price_source']=='FugleHistoricalProvider'
    assert result['states']['observed:blocked_data']==1
    assert any(key.startswith('missing_price_dates:') for key in result['missing'])
    assert result['labels_inserted']==0 and not stores[6].path.exists()


def test_cohort_overflow_is_explicit_not_truncated(system):
    stores,args,clock=system
    # A second saved market/code identity need not be decoded before count validation.
    with stores[4]._connect('rw') as connection:
        connection.execute('''INSERT INTO research_feature_snapshot
            (exchange,symbol,prediction_at,feature_version,input_sha256,source_cutoff,feature_json,feature_sha256,created_at)
            SELECT exchange,'2881',prediction_at,feature_version,input_sha256,source_cutoff,feature_json,feature_sha256,created_at
            FROM research_feature_snapshot''')
    with pytest.raises(ValueError,match='budget'):
        evaluate_results(*stores,**args,max_records=1,execute=True,clock=lambda:clock.current)
    assert not stores[6].path.exists()


def test_empty_real_command_has_no_archive_side_effect(tmp_path):
    paths={key:tmp_path/(key+'.sqlite3') for key in
        ('prices','calendars','actions','evidence','features','predictions','labels','outcomes')}
    output=StringIO()
    call_command('evaluate_research_results',**paths,exchange='TWSE',action_source='official-actions',
        constraint_source='official-limits',benchmark_exchange='TWSE',benchmark_symbol='TAIEX_TR',
        benchmark_source='official-tr',execute=True,stdout=output)
    report=json.loads(output.getvalue())
    assert report['status']=='no_inputs' and report['labels_inserted']==report['outcomes_inserted']==0
    assert not any(path.exists() for path in paths.values())


def test_real_prospective_record_settles_with_its_own_cost_target(system,cash_datasets,tmp_path,monkeypatch):
    from uuid import uuid4
    from market.services.research_registry import ResearchRegistry
    from market.services.research_governance import ResearchGovernance
    from market.services.research_shadow_models import train_shadow_model
    stores,args,clock=system
    for name in ('research_registry','research_governance','research_shadow'):
        monkeypatch.setattr('market.services.'+name+'.datetime',clock)
    clock.current=SIGNAL-timedelta(minutes=30)
    artifact=train_shadow_model(*cash_datasets(3),horizon=3,trained_at=SIGNAL-timedelta(hours=1),
        valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))
    registry=ResearchRegistry(tmp_path/'registry.sqlite3');registry.initialize()
    identity=dict(model_id='synthetic-cash',version='v1',horizon=3)
    registry.register_shadow_model(**identity,artifact=artifact,manifest={'scope':'isolated_synthetic'})
    governance=ResearchGovernance(tmp_path/'governance.sqlite3');governance.initialize()
    for revision,action in enumerate(('register','shadow')):
        governance.transition(registry,identity=identity,action=action,expected_revision=revision,request_id=uuid4().hex)
    clock.current=SIGNAL+timedelta(seconds=10)
    stores[5].initialize()
    stores[5].save(registry,stores[4],governance,**identity,exchange='TWSE',symbol='2330',signal_at=SIGNAL)
    clock.current=ASOF
    result=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert result['prediction_records']==result['outcomes_inserted']==1
    assert result['states']['prediction:settled_research']==1
    record=stores[7].history(as_of=clock.current)[0]['record']
    assert record['prediction_target_compatibility']=='matched_exact_cash_v2'
    assert record['eligible_for_target_matched_research_evaluation'] is True
    assert record['eligible_for_model_calibration'] is False and record['servable'] is False
    assert record['inputs']['profile']['version']!=args['profile'].version
    again=evaluate_results(*stores,**args,execute=True,clock=lambda:clock.current)
    assert again['outcomes_inserted']==again['labels_inserted']==0
