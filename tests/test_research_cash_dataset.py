"""Synthetic archive fixtures; no rows are real forward predictions."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import shutil
from dataclasses import replace

import pytest
from django.core.management import call_command
from io import StringIO

from tests.test_research_cash_training import cash_datasets
from market.services.research_cash_dataset import build_cash_dataset
from market.services.research_features import ResearchFeatureStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_shadow_inputs import FEATURE_VERSION
from market.services.research_price_store import _utc


def raw_json(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def add_prediction(shadows,feature,*,model='isolated',snapshot):
    signal=datetime.fromisoformat(feature['prediction_at'])
    inferred=signal+timedelta(seconds=10)
    record=dict(exchange=feature['exchange'],symbol=feature['symbol'],model_id=model,model_version='v1',horizon=3,
        signal_at=_utc(signal),prediction_at=_utc(inferred),mode='prospective_shadow',servable=False,
        validation_status='research_only',feature_sha256=snapshot['feature_sha256'],
        input_sha256=feature['input_sha256'],source_cutoff=feature['source_cutoff'],
        model_artifact_sha256='a'*64,model_manifest_sha256='b'*64,control_event_sha256='c'*64,
        output={'probability':'0.5','expected_net_return':'0'})
    raw=raw_json(record);digest=hashlib.sha256(raw.encode()).hexdigest()
    with shadows._connect('rw') as connection:
        connection.execute('''INSERT INTO research_shadow_prediction
            (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)''',('TWSE','2330',model,'v1',3,_utc(signal),raw,digest,_utc(inferred)))
    return digest


@pytest.fixture(scope='module')
def archive_seed(tmp_path_factory,cash_datasets):
    root=tmp_path_factory.mktemp('cash-dataset-source-fixture')
    stores=dict(features=ResearchFeatureStore(root/'features.sqlite3'),calendars=ResearchCalendarStore(root/'calendar.sqlite3'),
        shadows=ResearchShadowStore(root/'shadow.sqlite3'),outcomes=ResearchShadowOutcomeStore(root/'outcomes.sqlite3'))
    for store in stores.values():store.initialize()
    train,cal=cash_datasets(3);rows=[*train,*cal];keys=[]
    source=rows[0].holding_calendar['sources'][0]
    stores['calendars'].append_calendar({**source,'fetched_at':source['provider_fetched_at']},
                                       observed_at=datetime.fromisoformat(source['available_at']))
    for row in rows:
        feature=row.feature_evidence;signal=datetime.fromisoformat(feature['prediction_at'])
        stores['features'].save_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION,
            input_sha256=feature['input_sha256'],source_cutoff=datetime.fromisoformat(feature['source_cutoff']),features=feature)
        # Only this isolated fixture receives synthetic receipt times, never real archives.
        with stores['features']._connect('rw') as connection:
            connection.execute('UPDATE research_feature_snapshot SET created_at=? WHERE prediction_at=?',
                (_utc(signal+timedelta(seconds=5)),_utc(signal)))
        snapshot=stores['features'].load_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION)
        digest=add_prediction(stores['shadows'],feature,snapshot=snapshot)
        stores['outcomes'].settle(stores['shadows'],prediction_sha256=digest,label_options=row.label_inputs,execute=True)
        keys.append(digest)
    return stores,rows,keys


@pytest.fixture
def archives(archive_seed,tmp_path):
    originals,rows,keys=archive_seed
    stores={}
    for name,store in originals.items():
        path=tmp_path/store.path.name;shutil.copy2(store.path,path);stores[name]=type(store)(path)
    return stores,rows,keys


def build(archives,**options):
    return build_cash_dataset(**archives[0],horizon=3,**options)


def test_retained_archives_build_reproducible_purged_training_without_fitting(archives,monkeypatch):
    def forbidden(*args,**kwargs):raise AssertionError('Dataset construction fitted a model')
    monkeypatch.setattr('market.services.research_shadow_models.train_shadow_model',forbidden)
    first=build(archives);second=build(archives)
    assert first['status']=='ready' and first['document']==second['document']
    assert first['counts']['unique_samples']==140
    assert len(first['document']['training'])==107 and len(first['document']['calibration'])==30
    assert first['counts']['purged_samples']==3
    assert first['training_performed'] is False and first['production_predictions_enabled'] is False
    assert first['document']['input_manifest'][0]['source_label_input_sha256']!=first['document']['input_manifest'][0]['rebuilt_label_input_sha256']


def test_latest_withdrawal_excludes_old_good_result(archives):
    stores,rows,keys=archives
    options=deepcopy(rows[0].label_inputs);options['stock_bars']=[]
    stores['outcomes'].settle(stores['shadows'],prediction_sha256=keys[0],label_options=options,execute=True)
    result=build(archives)
    assert result['counts']['unique_samples']==139
    assert any(item['reason']=='latest_outcome_not_settled' for item in result['excluded'])


def test_same_stock_and_date_from_two_models_count_once(archives):
    stores,rows,_=archives;row=rows[0];feature=row.feature_evidence
    snapshot=stores['features'].load_feature(exchange='TWSE',symbol='2330',prediction_at=datetime.fromisoformat(feature['prediction_at']),feature_version=FEATURE_VERSION)
    digest=add_prediction(stores['shadows'],feature,model='other-isolated-model',snapshot=snapshot)
    stores['outcomes'].settle(stores['shadows'],prediction_sha256=digest,label_options=row.label_inputs,execute=True)
    result=build(archives)
    assert result['counts']['unique_samples']==140 and result['counts']['duplicate_samples']==1


def test_corrupted_feature_is_a_hard_failure_not_a_convenient_exclusion(archives):
    with archives[0]['features']._connect('rw') as connection:
        connection.execute("UPDATE research_feature_snapshot SET feature_sha256='wrong'")
    with pytest.raises(ValueError):build(archives)


def test_limits_fail_explicitly_without_truncation(archives):
    with pytest.raises(ValueError,match='limit'):build(archives,max_outcomes=2)
    with pytest.raises(ValueError,match='byte limit'):build(archives,max_bytes=10)


def test_missing_archives_are_blocked_and_not_created(tmp_path):
    stores=dict(features=ResearchFeatureStore(tmp_path/'f.sqlite3'),calendars=ResearchCalendarStore(tmp_path/'c.sqlite3'),
        shadows=ResearchShadowStore(tmp_path/'p.sqlite3'),outcomes=ResearchShadowOutcomeStore(tmp_path/'o.sqlite3'))
    result=build_cash_dataset(**stores,horizon=3)
    assert result['status']=='blocked_data' and result['document'] is None
    assert not list(tmp_path.iterdir())


def test_command_dry_run_and_immutable_json_output(archives,tmp_path):
    options={name:store.path for name,store in archives[0].items()}
    output=tmp_path/'dataset.json';arguments=dict(**options,horizon=3,output=output)
    stream=StringIO();call_command('build_cash_training_dataset',**arguments,stdout=stream)
    assert not output.exists() and json.loads(stream.getvalue())['dataset_written'] is False
    stream=StringIO();call_command('build_cash_training_dataset',**arguments,execute=True,stdout=stream)
    assert output.exists() and json.loads(stream.getvalue())['dataset_written'] is True
    original=output.read_bytes()
    stream=StringIO();call_command('build_cash_training_dataset',**arguments,execute=True,stdout=stream)
    assert output.read_bytes()==original and json.loads(stream.getvalue())['dataset_written'] is False
    registry=tmp_path/'candidate.sqlite3';stream=StringIO()
    call_command('train_research_shadow',dataset=output,registry=registry,model_id='isolated-built-dataset',
        model_version='v1',horizon=3,valid_from=datetime.now(timezone.utc)+timedelta(minutes=1),execute=True,stdout=stream)
    assert json.loads(stream.getvalue())['fitted'] is True
    assert json.loads(stream.getvalue())['production_predictions_enabled'] is False


def test_predeclared_cohort_does_not_fill_missing_stock_data(archives):
    result=build(archives,symbols=['TWSE:2618'])
    assert result['status']=='blocked_data' and result['document'] is None
    assert result['counts']['latest_predictions']==0


@pytest.mark.parametrize('options',[{'max_outcomes':False},{'max_outcomes':0},{'max_bytes':True},
    {'max_bytes':20_000_001},{'symbols':['2330']},{'as_of':datetime.now(timezone.utc)+timedelta(days=1)}])
def test_invalid_limits_scope_and_future_cutoff_fail_explicitly(archives,options):
    with pytest.raises(ValueError):build(archives,**options)


def test_late_computation_of_older_knowledge_does_not_replace_newer_observation(archives):
    stores,rows,keys=archives
    options=deepcopy(rows[0].label_inputs);options['stock_bars']=[]
    stores['outcomes'].settle(stores['shadows'],prediction_sha256=keys[0],label_options=options,
        as_of=datetime.now(timezone.utc)-timedelta(days=1),execute=True)
    assert build(archives)['counts']['unique_samples']==140


def test_conflicting_duplicate_labels_do_not_choose_the_more_profitable_model(archives):
    from decimal import Decimal
    stores,rows,_=archives;row=rows[0];feature=row.feature_evidence
    snapshot=stores['features'].load_feature(exchange='TWSE',symbol='2330',prediction_at=datetime.fromisoformat(feature['prediction_at']),feature_version=FEATURE_VERSION)
    digest=add_prediction(stores['shadows'],feature,model='different-result-model',snapshot=snapshot)
    options=deepcopy(row.label_inputs)
    options['stock_bars'][-1]=replace(options['stock_bars'][-1],close=Decimal('100.5'),revision='v2')
    stores['outcomes'].settle(stores['shadows'],prediction_sha256=digest,label_options=options,execute=True)
    result=build(archives)
    assert result['counts']['unique_samples']==139
    assert any(entry['reason']=='conflicting_duplicate_sample_evidence' for entry in result['excluded'])


def test_existing_output_is_never_overwritten(archives,tmp_path):
    from django.core.management.base import CommandError
    output=tmp_path/'owned.json';output.write_text('existing user content',encoding='utf-8')
    with pytest.raises(CommandError):
        call_command('build_cash_training_dataset',**{name:store.path for name,store in archives[0].items()},
                     horizon=3,output=output,execute=True,stdout=StringIO())
    assert output.read_text(encoding='utf-8')=='existing user content'
    assert not list(tmp_path.glob('.cash-dataset-*.tmp'))
