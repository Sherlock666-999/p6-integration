"""Synthetic temporary archives only; not a financial research dataset."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from io import StringIO
import json,hashlib
import pytest
from django.core.management import call_command
from market.services.research_long_training import run_long_training
from market.services.research_features import ResearchFeatureStore
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_horizon import FEATURE_NAMES
from market.services.research_long_features import FEATURE_VERSION
from market.services.research_total_return import LABEL_VERSION
from market.services.research_registry import ResearchRegistry
from market.services.research_price_store import ResearchPriceStore,_utc
from tests.test_research_long_horizon import samples,TRAIN,VALIDATE

NOW=datetime(2026,11,23,15,tzinfo=timezone.utc)

def stores(root):
    return (ResearchFeatureStore(root/'features.sqlite3'),ResearchLongLabelStore(root/'labels.sqlite3'),
            ResearchRegistry(root/'registry.sqlite3'),ResearchPriceStore(root/'jobs.sqlite3'))

def run(archives,**kwargs):
    options=dict(exchange='TWSE',symbols=['2330'],training_from=datetime(2010,1,1,tzinfo=timezone.utc)-timedelta(days=1),training_cutoff=TRAIN,validation_from=VALIDATE,evaluation_as_of=NOW,clock=lambda:NOW)
    options.update(kwargs);return run_long_training(*archives,**options)

@pytest.fixture
def archive(tmp_path,monkeypatch):
    # The repository's feature store records the real wall clock at insert time.
    # An isolated 2026 cohort must use the SAME frozen clock as the run cutoff;
    # otherwise tests start failing when executed after the fixture's date.
    class FixtureDatetime(datetime):
        @classmethod
        def now(cls,tz=None):
            instant=NOW-timedelta(seconds=1)
            return instant.astimezone(tz) if tz is not None else instant.replace(tzinfo=None)

    monkeypatch.setattr('market.services.research_features.datetime',FixtureDatetime)
    f,l,r,j=stores(tmp_path);f.initialize();l.initialize()
    for horizon in (126,252):
        for index,s in enumerate(samples(horizon)):
            vector=[*[str(v) for v in s.features[:3]],*[int(v) for v in s.features[3:]]]
            provenance=dict(isolated_fixture_index=index)
            input_sha=hashlib.sha256(json.dumps(provenance,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            payload=dict(status='ready_research_features',research_only=True,servable=False,feature_version=FEATURE_VERSION,
                feature_names=list(FEATURE_NAMES),exchange='TWSE',symbol='2330',sector_group='nonfinancial',
                as_of=_utc(s.signal_at),source_cutoff=_utc(s.feature_available_at),model_vector=vector,input_sha256=input_sha,provenance=provenance)
            f.save_feature(exchange='TWSE',symbol='2330',prediction_at=s.signal_at,feature_version=FEATURE_VERSION,
                input_sha256=input_sha,source_cutoff=s.feature_available_at,features=payload)
            label=dict(status='ready_research_label',research_only=True,servable=False,label_version=LABEL_VERSION,
                exchange='TWSE',symbol='2330',signal_at=s.signal_at.isoformat(),available_at=s.label_available_at.isoformat(),
                horizon_sessions=horizon,input_sha256='b'*64,entry_date=(s.signal_at+timedelta(days=1)).date().isoformat(),
                exit_date=s.exit_at.date().isoformat(),net_total_return=str(s.net_excess_return),
                net_excess_vs_frictionless_total_return_index=str(s.net_excess_return),max_adverse_wealth_bound=str(s.max_adverse_wealth_bound),
                gross_total_return='0.05',benchmark_total_return='0',cash_entitlements='0',cost_profile_version='isolated-fixture-v1')
            l.append_label(label,computed_at=s.label_available_at)
    return f,l,r,j


def test_missing_data_dry_run_creates_nothing(tmp_path):
    a=stores(tmp_path);result=run(a)
    assert result['status']=='blocked_data' and result['fit_calls']==0
    assert list(tmp_path.iterdir())==[]


def test_future_created_feature_does_not_enter_frozen_historical_run(archive):
    # A late-created snapshot cannot be made eligible by backdating its signal.
    features=archive[0]
    with features._connect('rw') as connection:
        connection.execute('UPDATE research_feature_snapshot SET created_at=?',
                           (_utc(NOW+timedelta(seconds=1)),))
    planned=run(archive)
    assert planned['status']=='blocked_data'
    assert planned['fit_calls']==planned['registered_reports']==0
    for horizon in ('126','252'):
        assembly=planned['horizons'][horizon]['assembly']
        assert assembly['exclusions']['feature_not_yet_computed_at_research_run']>0
        assert planned['horizons'][horizon]['sectors']['nonfinancial']['counts']['training']==0


def test_retained_archive_train_evaluate_and_repeat_are_separate(archive):
    f,l,r,j=archive;before=[s.path.read_bytes() for s in (f,l)]
    with patch('market.services.research_long_training.fit_long_ridge',side_effect=AssertionError('dryrun fit')):
        planned=run(archive)
    assert planned['status']=='ready_or_existing_research_only' and planned['fit_calls']==0
    assert not r.path.exists() and not j.path.exists()
    first=run(archive,mode='train')
    assert first['fit_calls']==4 and first['registered_reports']==2
    assert first['environment']['python'] and first['environment']['implementation']=='CPython'
    with patch('market.services.research_long_training.fit_long_ridge',side_effect=AssertionError('repeat fit')):
        repeat=run(archive,mode='train');evaluated=run(archive,mode='evaluate');again=run(archive,mode='evaluate')
    assert repeat['fit_calls']==repeat['registered_reports']==0
    assert evaluated['fit_calls']==0 and evaluated['registered_reports']==2
    assert again['fit_calls']==again['registered_reports']==0
    assert all(row['report']['historical_evaluation_not_blind'] for row in r.status())
    assert len(r.status())==4 and before==[s.path.read_bytes() for s in (f,l)]
    for h in ('126','252'):
        counts=first['horizons'][h]['sectors']['nonfinancial']['counts']
        assert counts['training']>=50 and counts['nonoverlapping_windows']>=3
        assert first['horizons'][h]['assembly']['exclusions']['no_mature_training_label_at_cutoff']>0
    # A correction learned after the training boundary cannot alter its frozen matrix.
    original=l.labels_as_of(exchange='TWSE',symbol='2330',horizon_sessions=126,label_version=LABEL_VERSION,prediction_at=TRAIN)[0]
    corrected=dict(original,input_sha256='c'*64,available_at=_utc(TRAIN+timedelta(days=1)),
        net_total_return='-0.9',net_excess_vs_frictionless_total_return_index='-0.9')
    l.append_label(corrected,computed_at=NOW)
    with patch('market.services.research_long_training.fit_long_ridge',side_effect=AssertionError('late correction refit')):
        after=run(archive,mode='train')
    assert after['fit_calls']==after['registered_reports']==0
    with patch('market.services.research_long_training._environment',return_value=dict(first['environment'],python='isolated-other-runtime')):
        incompatible=run(archive,mode='evaluate')
    assert incompatible['registered_reports']==incompatible['fit_calls']==0
    assert incompatible['horizons']['126']['sectors']['nonfinancial']['missing']==['no_frozen_long_model_for_this_training_intent']


def test_evaluation_without_frozen_model_never_fits(archive):
    with patch('market.services.research_long_training.fit_long_ridge',side_effect=AssertionError('evaluation fit')):
        result=run(archive,mode='evaluate')
    assert result['fit_calls']==0 and result['registered_reports']==0
    assert result['horizons']['126']['sectors']['nonfinancial']['missing']==['no_frozen_long_model_for_this_training_intent']


def test_126_only_fit_and_evaluation_never_read_252(archive):
    features,labels,registry,jobs=archive
    with patch.object(labels,'labels_as_of',wraps=labels.labels_as_of) as read:
        trained=run(archive,horizon_sessions=126,mode='train')
        evaluated=run(archive,horizon_sessions=126,mode='evaluate')
    assert set(trained['horizons'])==set(evaluated['horizons'])=={'126'}
    assert read.call_args_list and all(call.kwargs['horizon_sessions']==126 for call in read.call_args_list)
    assert trained['fit_calls']==2 and evaluated['fit_calls']==0
    assert trained['registered_reports']==evaluated['registered_reports']==1
    assert {entry['horizon'] for entry in registry.status()}=={126}


def test_declared_cohort_bounds_alias_and_embargo_rejected(archive):
    for options in (dict(symbols=[]),dict(symbols=['2330','2330']),dict(symbols=[True]),dict(validation_from=TRAIN),
        dict(evaluation_as_of=NOW+timedelta(days=1)),dict(horizon_sessions=63),dict(horizon_sessions=126.0)):
        with pytest.raises(ValueError):run(archive,**options)
    with pytest.raises(ValueError):run((archive[0],archive[1],archive[2],archive[2]))


def test_label_budget_is_enforced_before_silent_truncation(archive):
    with pytest.raises(ValueError,match='record budget'):
        archive[1].labels_as_of(exchange='TWSE',symbol='2330',horizon_sessions=126,label_version=LABEL_VERSION,prediction_at=NOW,max_records=1)
    with archive[1]._connect('rw') as c:c.execute("UPDATE research_long_label SET symbol='2881' WHERE id=1")
    with pytest.raises(ValueError,match='indexed identity'):
        archive[1].labels_as_of(exchange='TWSE',symbol='2881',horizon_sessions=126,label_version=LABEL_VERSION,prediction_at=NOW)


def test_management_default_is_read_only_and_returns_missing_data(tmp_path):
    output=StringIO();a=stores(tmp_path)
    call_command('run_long_research_training',features=a[0].path,labels=a[1].path,registry=a[2].path,jobs=a[3].path,
        exchange='TWSE',symbols=['2330'],training_from='2010-01-01T00:00:00+08:00',training_cutoff=TRAIN.isoformat(),validation_from=VALIDATE.isoformat(),
        evaluation_as_of='2026-11-20T12:00:00+00:00',horizon=126,stdout=output)
    result=json.loads(output.getvalue())
    assert result['fit_calls']==0 and set(result['horizons'])=={'126'} and list(tmp_path.iterdir())==[]


def test_feature_command_routes_composite_ledger_without_dropping_events(tmp_path):
    from market.services.research_2330_capital import COMPOSITE_SOURCE,Composite2330Actions
    options={}
    for name in ('company','calendar','price','action','fundamental','news'):
        path=tmp_path/(name+'.sqlite3');path.touch();options[name+'_archive']=path
    with patch('market.management.commands.build_long_research_features.build_long_features',return_value=dict(status='blocked_data')) as builder:
        call_command('build_long_research_features',**options,feature_archive=tmp_path/'output.sqlite3',exchange='TWSE',symbols=['2330'],
            price_source='isolated',action_source=COMPOSITE_SOURCE,as_of='2026-11-20T12:00:00+00:00',stdout=StringIO())
    assert isinstance(builder.call_args.kwargs['actions'],Composite2330Actions)
    assert not (tmp_path/'output.sqlite3').exists()
