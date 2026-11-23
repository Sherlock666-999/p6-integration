"""Model-free synthetic label fixtures; never actual forward performance."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from io import StringIO
import json
import hashlib
import shutil

import pytest
from django.core.management import call_command

from tests.test_research_cash_training import cash_datasets
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_initial_dataset import build_initial_cash_dataset
from market.services.research_features import ResearchFeatureStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_shadow_inputs import FEATURE_VERSION
from market.services.research_price_store import _utc


@pytest.fixture(scope='module')
def seed(tmp_path_factory,cash_datasets):
    root=tmp_path_factory.mktemp('model-free-label-fixture')
    features=ResearchFeatureStore(root/'features.sqlite3');features.initialize()
    calendars=ResearchCalendarStore(root/'calendars.sqlite3');calendars.initialize()
    labels=ResearchObservedLabelStore(root/'labels.sqlite3')
    train,cal=cash_datasets(3);rows=[*train,*cal]
    source=rows[0].holding_calendar['sources'][0]
    calendars.append_calendar({**source,'fetched_at':source['provider_fetched_at']},
        observed_at=datetime.fromisoformat(source['available_at']))
    for row in rows:
        feature=row.feature_evidence
        features.save_feature(exchange='TWSE',symbol='2330',prediction_at=datetime.fromisoformat(feature['prediction_at']),
            feature_version=FEATURE_VERSION,input_sha256=feature['input_sha256'],
            source_cutoff=datetime.fromisoformat(feature['source_cutoff']),features=feature)
        # No model or prediction archive exists in this entire fixture.
        labels.observe(features,calendars,exchange='TWSE',symbol='2330',horizon=3,
            signal_at=datetime.fromisoformat(feature['prediction_at']),label_options=row.label_inputs,execute=True)
    return features,calendars,labels,rows


@pytest.fixture
def archives(seed,tmp_path):
    stores=[]
    for store in seed[:3]:
        target=tmp_path/store.path.name;shutil.copy2(store.path,target);stores.append(type(store)(target))
    return (*stores,seed[3])


def observe(archives,**extra):
    features,calendars,labels,rows=archives;row=rows[0]
    return labels.observe(features,calendars,exchange='TWSE',symbol='2330',horizon=3,
        signal_at=datetime.fromisoformat(row.feature_evidence['prediction_at']),label_options=row.label_inputs,**extra)


def test_no_model_is_required_to_make_first_training_dataset(archives):
    features,_,labels,_=archives
    result=build_initial_cash_dataset(features,labels,horizon=3)
    assert result['status']=='ready' and len(result['document']['training'])==107
    assert len(result['document']['calibration'])==30
    assert result['document']['evidence_scope']=='observed_labels_without_model_dependency'
    assert result['training_performed'] is False and result['production_predictions_enabled'] is False


def test_reconstruction_is_not_backdated_as_a_live_signal_and_retries_reuse(archives):
    first=observe(archives,execute=True)
    again=observe(archives,execute=True)
    assert first['changed'] is False and again['record']==first['record']
    record=first['record']
    assert record['history_kind']=='reconstructed_asof_input'
    assert record['feature_created_at']>record['signal_at']
    assert record['computed_at']>=record['feature_created_at']
    assert 'probability' not in record and 'model_id' not in record
    assert Decimal(record['label']['net_total_return'])>0


def test_default_plan_does_not_create_label_archive(seed,tmp_path):
    features,calendars,_,rows=seed;labels=ResearchObservedLabelStore(tmp_path/'new.sqlite3')
    result=observe((features,calendars,labels,rows))
    assert result['changed'] is False and result['status']=='ready_research_label'
    assert not labels.path.exists()


def test_latest_missing_prices_withdraw_ready_sample_without_zero_label(archives):
    features,calendars,labels,rows=archives
    options=deepcopy(rows[0].label_inputs);options['stock_bars']=[]
    result=labels.observe(features,calendars,exchange='TWSE',symbol='2330',horizon=3,
        signal_at=datetime.fromisoformat(rows[0].feature_evidence['prediction_at']),label_options=options,execute=True)
    assert result['record']['label_win'] is None and result['status']=='blocked_data'
    built=build_initial_cash_dataset(features,labels,horizon=3)
    assert built['counts']['unique_samples']==139


def test_restored_identical_inputs_are_latest_and_restore_dataset_membership(archives):
    features,calendars,labels,rows=archives
    signal=datetime.fromisoformat(rows[0].feature_evidence['prediction_at'])
    first=observe(archives,execute=True)['record']
    options=deepcopy(rows[0].label_inputs);options['stock_bars']=[]
    withdrawn=labels.observe(features,calendars,exchange='TWSE',symbol='2330',horizon=3,
        signal_at=signal,label_options=options,execute=True)['record']
    assert build_initial_cash_dataset(features,labels,horizon=3)['counts']['unique_samples']==139
    restored=observe(archives,execute=True)
    assert restored['changed'] is True and restored['status']=='ready_research_label'
    assert restored['record']['evidence_key']==first['evidence_key']
    assert restored['record']['previous_observation_key']==withdrawn['observation_key']
    assert restored['record']['observation_key']!=first['observation_key']
    assert build_initial_cash_dataset(features,labels,horizon=3)['counts']['unique_samples']==140
    assert observe(archives,execute=True)['changed'] is False


def test_legacy_observation_is_reused_without_new_metadata_or_row_rewrite(archives):
    first=observe(archives,execute=True)['record']
    legacy=dict(first,observation_key=first['evidence_key'])
    del legacy['evidence_key'];del legacy['previous_observation_key'];del legacy['revision']
    raw=json.dumps(legacy,sort_keys=True,separators=(',',':'),allow_nan=False)
    with archives[2]._connect('rw') as connection:
        connection.execute('''UPDATE research_observed_cash_label SET observation_key=?,record_json=?,record_sha256=?
            WHERE observation_key=?''',(legacy['observation_key'],raw,hashlib.sha256(raw.encode()).hexdigest(),first['observation_key']))
    again=observe(archives,execute=True)
    assert again['changed'] is False and again['record']==legacy
    assert build_initial_cash_dataset(archives[0],archives[2],horizon=3)['counts']['unique_samples']==140


def test_normalized_input_hash_roundtrip_is_exact(archives):
    result=observe(archives)['record']
    built=build_initial_cash_dataset(archives[0],archives[2],horizon=3)
    assert all(item['source_label_input_sha256']==item['rebuilt_label_input_sha256'] for item in built['document']['input_manifest'])
    assert result['input_normalization']=='utc_before_label_computation_v1'


def test_bootstrap_command_builds_json_without_model_then_training_can_fit(archives,tmp_path):
    output=tmp_path/'first-dataset.json';stream=StringIO()
    call_command('build_initial_cash_dataset',features=archives[0].path,labels=archives[2].path,horizon=3,
        output=output,execute=True,stdout=stream)
    assert json.loads(stream.getvalue())['dataset_written'] is True
    stream=StringIO()
    call_command('train_research_shadow',dataset=output,registry=tmp_path/'model.sqlite3',model_id='isolated-bootstrap',
        model_version='v1',horizon=3,valid_from=datetime.now(timezone.utc)+timedelta(minutes=1),execute=True,stdout=stream)
    assert json.loads(stream.getvalue())['fitted'] is True
    assert json.loads(stream.getvalue())['production_predictions_enabled'] is False


def test_missing_source_feature_does_not_invent_observation(seed,tmp_path):
    features=ResearchFeatureStore(tmp_path/'missing.sqlite3')
    labels=ResearchObservedLabelStore(tmp_path/'labels.sqlite3')
    result=observe((features,seed[1],labels,seed[3]),execute=True)
    assert result['status']=='blocked_data' and result['record'] is None
    assert not features.path.exists() and not labels.path.exists()


def test_tampered_saved_label_halts_bootstrap_instead_of_cherry_picking(archives):
    with archives[2]._connect('rw') as connection:
        connection.execute("UPDATE research_observed_cash_label SET record_json='{}'")
    with pytest.raises(ValueError):build_initial_cash_dataset(archives[0],archives[2],horizon=3)


@pytest.mark.parametrize('damage',['stock','horizon','session'])
def test_caller_cannot_substitute_stock_period_or_calendar(archives,damage):
    features,calendars,labels,rows=archives;options=deepcopy(rows[0].label_inputs)
    if damage=='stock':options['symbol']='2618'
    elif damage=='horizon':options['horizon_sessions']=5
    else:options['sessions']=options['sessions'][:-1]
    with pytest.raises(ValueError):
        labels.observe(features,calendars,exchange='TWSE',symbol='2330',horizon=3,
            signal_at=datetime.fromisoformat(rows[0].feature_evidence['prediction_at']),label_options=options)


def test_five_day_labels_are_separate_and_need_their_own_samples(archives,cash_datasets):
    row=cash_datasets(5)[0][0]
    record=archives[2].observe(archives[0],archives[1],exchange='TWSE',symbol='2330',horizon=5,
        signal_at=datetime.fromisoformat(row.feature_evidence['prediction_at']),label_options=row.label_inputs,execute=True)['record']
    assert record['horizon']==5 and record['label']['horizon_sessions']==5
    assert record['label']['exit_date']!=observe(archives)['record']['label']['exit_date']
    result=build_initial_cash_dataset(archives[0],archives[2],horizon=5)
    assert result['status']=='blocked_data' and result['document'] is None


def test_unmatured_label_has_no_win_or_return(archives):
    signal=datetime.fromisoformat(archives[3][0].feature_evidence['prediction_at'])
    result=observe(archives,as_of=signal+timedelta(minutes=1),execute=True)
    assert result['status']=='pending_maturity'
    assert result['record']['label_win'] is None and result['record']['label']['net_total_return'] is None
    assert build_initial_cash_dataset(archives[0],archives[2],horizon=3)['counts']['unique_samples']==140


def test_two_workers_record_one_new_observation(seed,tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    labels=ResearchObservedLabelStore(tmp_path/'fresh.sqlite3');labels.initialize()
    args=(seed[0],seed[1],labels,seed[3])
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:observe(args,execute=True),range(2)))
    assert sum(item['changed'] for item in results)==1


def test_equal_evidence_workers_finishing_in_reverse_order_append_once(seed,tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event,Barrier
    labels=ResearchObservedLabelStore(tmp_path/'fresh.sqlite3');labels.initialize()
    args=(seed[0],seed[1],labels,seed[3])
    computed=datetime.now(timezone.utc)
    class ObservationClock(datetime):
        @classmethod
        def now(cls,tz=None):
            return computed.astimezone(tz) if tz is not None else computed.replace(tzinfo=None)
    monkeypatch.setattr('market.services.research_observed_labels.datetime',ObservationClock)
    # Both synthetic cutoffs are truly in the past even with coarse Windows
    # wall-clock resolution; the product must still reject future cutoffs.
    early=computed-timedelta(seconds=1);later=early+timedelta(microseconds=1)
    later_saved=Event();assembled=Barrier(2);save=labels._save_revision
    def in_reverse(record,**kwargs):
        # Both workers must finish source assembly before imposing commit order.
        # Slow preparation under Windows QA load is not a storage-order failure.
        assembled.wait(timeout=30)
        if record['as_of']==_utc(early):
            assert later_saved.wait(30)
            return save(record,**kwargs)
        try:return save(record,**kwargs)
        finally:later_saved.set()
    monkeypatch.setattr(labels,'_save_revision',in_reverse)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(observe,args,as_of=cutoff,execute=True) for cutoff in (early,later)]
        results=[];errors=[]
        for future in futures:
            try:results.append(future.result())
            except Exception as error:errors.append(repr(error))
    assert not errors,errors
    assert sum(item['changed'] for item in results)==1
    assert len(labels.snapshot(as_of=datetime.now(timezone.utc),horizon=3))==1


def test_real_time_observation_classification_is_distinct_from_reconstruction(archives,tmp_path):
    features,calendars,_,rows=archives
    signal=datetime.fromisoformat(rows[0].feature_evidence['prediction_at'])
    # Synthetic fixture-only receipt time; no real source timestamps are edited.
    with features._connect('rw') as connection:
        connection.execute('UPDATE research_feature_snapshot SET created_at=? WHERE prediction_at=?',
                           (_utc(signal+timedelta(seconds=5)),_utc(signal)))
    labels=ResearchObservedLabelStore(tmp_path/'observed.sqlite3')
    result=observe((features,calendars,labels,rows),execute=True)
    assert result['record']['history_kind']=='observed_daily_signal'
    assert 'probability' not in result['record']


def test_declared_target_cannot_disagree_with_retained_order_quantity(archives):
    labels=archives[2]
    with labels._connect('rw') as connection:
        identifier,raw=connection.execute('SELECT id,record_json FROM research_observed_cash_label ORDER BY id LIMIT 1').fetchone()
        record=json.loads(raw);record['target_contract']['initial_shares']=2000
        changed=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False)
        connection.execute('UPDATE research_observed_cash_label SET record_json=?,record_sha256=? WHERE id=?',
                           (changed,hashlib.sha256(changed.encode()).hexdigest(),identifier))
    with pytest.raises(ValueError,match='target'):
        build_initial_cash_dataset(archives[0],labels,horizon=3,target_contract=record['target_contract'])
