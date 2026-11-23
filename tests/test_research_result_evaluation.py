"""Isolated end-to-end evaluator fixtures; no real performance is manufactured."""
from datetime import datetime, timedelta
from io import StringIO
import json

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
