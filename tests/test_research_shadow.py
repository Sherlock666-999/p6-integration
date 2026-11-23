"""Isolated synthetic engineering fixtures; never real shadow performance."""
from copy import deepcopy
from dataclasses import replace
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo
from io import StringIO
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.services.daily_forecast_research import FEATURE_NAMES,ForecastSample,DailyBar,daily_price_features
from market.services.research_shadow_models import (
    ObservedTrainingRow,train_shadow_model,validate_shadow_model,predict_shadow_model,sha,
)
from market.services.research_shadow_inputs import build_shadow_input,validate_shadow_input,FEATURE_VERSION
from market.services.research_shadow import ResearchShadowStore
from market.services.research_registry import ResearchRegistry
from market.services.research_governance import ResearchGovernance
from market.services.research_features import ResearchFeatureStore
from market.services.research_price_store import ResearchPriceStore,PriceObservation,_utc
from market.services.research_calendar import ResearchCalendarStore

TAIPEI=ZoneInfo('Asia/Taipei')
SIGNAL=datetime(2026,11,23,20,tzinfo=TAIPEI)


def fixture_dates(start,count):
    # Only synthetic fixtures use this weekday list; product code requires a
    # retained official annual schedule and discloses its emergency-closure gap.
    result=[]
    while len(result)<count:
        if start.weekday()<5:
            result.append(start)
        start+=timedelta(days=1)
    return result


def training_rows(horizon=3):
    dates=fixture_dates(date(2026,4,1),180)
    rows=[]
    for index in range(155):
        sample=ForecastSample('TWSE:2330',dates[index],dates[index+1],dates[index+horizon],
            tuple(float((index+column)%7)/100 for column in range(7)),
            Decimal('0.02') if index%2 else Decimal('-0.02'),Decimal('0.025'),Decimal('-0.05'))
        rows.append(ObservedTrainingRow(sample,
            datetime.combine(sample.signal_date,time(14),TAIPEI),
            datetime.combine(sample.exit_date,time(15),TAIPEI),
            sha(['synthetic-input',index]),sha(['synthetic-label',index]),sha(['synthetic-calendar']),
            tuple(dates[index+1:index+horizon+1])))
    return rows[:100],rows[110:150]


@pytest.fixture(scope='module')
def artifact():
    train,cal=training_rows()
    return train_shadow_model(train,cal,horizon=3,trained_at=SIGNAL-timedelta(hours=1),
                              valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))


def test_fixed_training_recipe_is_reproducible_and_distinct_from_fold(artifact):
    train,cal=training_rows()
    second=train_shadow_model(train[::-1],cal[::-1],horizon=3,trained_at=SIGNAL-timedelta(hours=1),
                              valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))
    assert second==artifact
    assert artifact['schema']=='daily-prospective-shadow-v1'
    assert artifact['training_manifest']['count']==100 and artifact['calibration_manifest']['count']==40
    out=predict_shadow_model(artifact,features=dict.fromkeys(FEATURE_NAMES,0.0),prediction_at=SIGNAL)
    assert isinstance(out['probability'],str) and 0<float(out['probability'])<1
    assert out['servable'] is False and out['validation_status']=='research_only'


@pytest.mark.parametrize('damage',['feature_late','label_immature','wrong_horizon','duplicate','overlap'])
def test_training_rejects_leakage_immaturity_and_bad_contract(damage):
    train,cal=training_rows()
    if damage=='feature_late':
        row=train[0]
        train[0]=replace(row,feature_available_at=datetime.combine(row.sample.signal_date,time(20,0,1),TAIPEI))
    elif damage=='label_immature':
        train[0]=replace(train[0],label_available_at=SIGNAL)
    elif damage=='wrong_horizon':
        train[0]=replace(train[0],holding_sessions=train[0].holding_sessions[:-1])
    elif damage=='duplicate':
        train.append(train[0])
    else:
        cal=[*train[-10:],*cal]
    with pytest.raises(ValueError):
        train_shadow_model(train,cal,horizon=3,trained_at=SIGNAL-timedelta(hours=1),
                           valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))


@pytest.mark.parametrize('damage',['fold_schema','nan','expiry','immature_metadata','schema','bool_horizon'])
def test_bad_artifacts_cannot_be_used(artifact,damage):
    bad=deepcopy(artifact)
    if damage=='fold_schema': bad['schema']='daily-fold-model-v1'
    elif damage=='nan': bad['logistic']['weights'][0]=float('nan')
    elif damage=='expiry': bad['expires_at']=_utc(SIGNAL+timedelta(days=32))
    elif damage=='immature_metadata': bad['calibration_labels_available_until']=_utc(SIGNAL)
    elif damage=='schema': bad['feature_names'].reverse()
    else: bad['horizon']=True
    with pytest.raises(ValueError): validate_shadow_model(bad)


@pytest.mark.parametrize('when',[SIGNAL-timedelta(seconds=1),SIGNAL+timedelta(days=7)])
def test_model_effectiveness_is_not_extended(artifact,when):
    with pytest.raises(ValueError,match='not effective'):
        predict_shadow_model(artifact,features=dict.fromkeys(FEATURE_NAMES,0.0),prediction_at=when)


def test_five_day_model_has_its_own_labels_and_artifact():
    train,cal=training_rows(5)
    model=train_shadow_model(train,cal,horizon=5,trained_at=SIGNAL-timedelta(hours=1),
                             valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))
    assert model['horizon']==5
    assert model['training_manifest']!=train_shadow_model(*training_rows(),horizon=3,
        trained_at=SIGNAL-timedelta(hours=1),valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))['training_manifest']


@pytest.fixture
def inputs(tmp_path):
    prices=ResearchPriceStore(tmp_path/'prices.sqlite3');prices.initialize()
    calendars=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendars.initialize()
    first=SIGNAL-timedelta(days=70)
    calendars.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/fixture-calendar',fetched_at=_utc(first)),observed_at=first)
    days=fixture_dates(SIGNAL.date()-timedelta(days=45),32)
    days=[day for day in days if day<=SIGNAL.date()][-21:]
    assert len(days)==21 and days[-1]==SIGNAL.date()
    observations=[]
    for index,day in enumerate(days):
        observations.append(PriceObservation('TWSE','2330','D','synthetic-fixture',
            datetime.combine(day,time(0),TAIPEI),datetime.combine(day,time(13,30),TAIPEI),
            datetime.combine(day,time(14),TAIPEI),datetime.combine(day,time(14,1),TAIPEI),'v1',
            Decimal(100+index),Decimal(102+index),Decimal(99+index),Decimal(101+index),1000+index))
    prices.append(observations)
    return prices,calendars,observations


def build(inputs):
    return build_shadow_input(inputs[0],inputs[1],exchange='TWSE',symbol='2330',
                              source='synthetic-fixture',signal_at=SIGNAL)


def test_ready_inputs_recompute_exactly_the_historical_feature_function(inputs):
    payload=build(inputs)
    assert payload['status']=='ready'
    validate_shadow_input(payload)
    bars=[DailyBar('2330',row.bar_start_at.astimezone(TAIPEI).date(),row.open,row.high,row.low,row.close,row.volume_shares)
          for row in inputs[2]]
    assert payload['features']==dict(zip(FEATURE_NAMES,daily_price_features(bars)))
    assert payload['source_cutoff']<=payload['prediction_at']


def test_daily_feature_values_match_independent_arithmetic():
    from statistics import pstdev
    bars=[DailyBar('fixture',date(2026,1,1)+timedelta(days=i),Decimal(100+i),Decimal(101+i),
                   Decimal(99+i),Decimal(100+i),2000 if i==20 else 1000) for i in range(21)]
    expected=(120/119-1,120/115-1,0.2,pstdev([value/(value-1)-1 for value in range(101,121)]),
              120/110.5-1,2.0,0.0)
    assert daily_price_features(bars)==pytest.approx(expected,abs=1e-15)


def test_late_daily_revision_is_excluded_without_changing_signal_inputs(inputs):
    original=build(inputs)
    last=inputs[2][-1]
    inputs[0].append([replace(last,revision='late',first_seen_at=SIGNAL+timedelta(seconds=1),
                             available_at=SIGNAL+timedelta(seconds=2),high=Decimal('999'),close=Decimal('998'))])
    assert build(inputs)==original


def test_unknown_availability_is_not_treated_as_historical_pit(inputs):
    with inputs[0]._connect('rw') as connection:
        connection.execute('UPDATE research_price_bar SET available_at=NULL')
    payload=build(inputs)
    assert payload['status']=='blocked_data' and payload['features'] is None
    assert 'observed_available_daily_price_window_incomplete' in payload['missing_reasons']


def test_title_like_naked_feature_vector_cannot_replace_retained_price_evidence(inputs):
    payload=build(inputs)
    payload['features']['return_1d']+=0.5
    with pytest.raises(ValueError,match='retained input evidence'): validate_shadow_input(payload)


@pytest.fixture
def system(tmp_path,inputs,artifact,monkeypatch):
    class Clock(datetime):
        current=SIGNAL-timedelta(minutes=30)
        @classmethod
        def now(cls,tz=None):
            return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)
    for name in ('research_registry','research_features','research_governance','research_shadow'):
        monkeypatch.setattr('market.services.'+name+'.datetime',Clock)
    registry=ResearchRegistry(tmp_path/'registry.sqlite3');registry.initialize()
    registry.register_shadow_model(model_id='synthetic-shadow',version='v1',horizon=3,
                                   artifact=artifact,manifest={'scope':'isolated_fixture'})
    governance=ResearchGovernance(tmp_path/'governance.sqlite3');governance.initialize()
    identity=dict(model_id='synthetic-shadow',version='v1',horizon=3)
    for revision,action in enumerate(['register','shadow']):
        governance.transition(registry,identity=identity,action=action,expected_revision=revision,request_id=uuid4().hex)
    Clock.current=SIGNAL+timedelta(seconds=5)
    features=ResearchFeatureStore(tmp_path/'features.sqlite3');features.initialize()
    payload=build(inputs)
    features.save_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=FEATURE_VERSION,
        input_sha256=payload['input_sha256'],source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload)
    Clock.current=SIGNAL+timedelta(seconds=10)
    predictions=ResearchShadowStore(tmp_path/'shadow.sqlite3');predictions.initialize()
    return registry,features,governance,predictions,Clock


def save(system):
    registry,features,governance,predictions,_=system
    return predictions.save(registry,features,governance,exchange='TWSE',symbol='2330',
                            model_id='synthetic-shadow',version='v1',horizon=3,signal_at=SIGNAL)


def test_prospective_record_uses_actual_inference_time_and_retries_without_recomputing(system,monkeypatch):
    changed,record=save(system)
    assert changed and record['signal_at']!=record['prediction_at']
    assert record['prediction_at']==_utc(SIGNAL+timedelta(seconds=10))
    assert record['mode']=='prospective_shadow' and record['label_status']=='pending_maturity'
    system[-1].current=SIGNAL+timedelta(days=8)
    def forbidden(*args,**kwargs): raise AssertionError('Retry ran model inference')
    monkeypatch.setattr('market.services.research_shadow.predict_shadow_model',forbidden)
    assert save(system)==(False,record)
    assert len(system[3].history(as_of=system[-1].current))==1
    assert system[3].history(as_of=SIGNAL)==[]


def test_missed_signal_is_not_backfilled_as_a_prospective_prediction(system):
    system[-1].current=SIGNAL+timedelta(minutes=5,seconds=1)
    with pytest.raises(ValueError,match='do not backdate'): save(system)
    assert system[3].history(as_of=system[-1].current)==[]


def test_control_disable_stops_new_shadow_records(system):
    registry,_,governance,_,clock=system
    governance.transition(registry,identity=dict(model_id='synthetic-shadow',version='v1',horizon=3),
                          action='disable',expected_revision=2,request_id=uuid4().hex)
    with pytest.raises(ValueError,match='not active'): save(system)


def test_record_tamper_is_detected_and_does_not_recalculate(system):
    save(system)
    with system[3]._connect('rw') as connection:
        connection.execute("UPDATE research_shadow_prediction SET record_json='{}'")
    with pytest.raises(ValueError,match='integrity'): save(system)
    with pytest.raises(ValueError,match='integrity'): system[3].history(as_of=system[-1].current)


def test_freeze_fold_and_evaluation_reports_cannot_be_loaded_as_prospective(system):
    registry=system[0]
    registry.register_report(model_id='report',version='v1',horizon=3,report={},manifest={'fixture':True})
    with pytest.raises(ValueError,match='not a prospective'):
        registry.load_shadow_run(model_id='report',version='v1',horizon=3,signal_at=system[-1].current)


def test_prediction_plan_and_command_dryrun_do_not_run_inference(system,monkeypatch):
    registry,features,governance,predictions,_=system
    def forbidden(*args,**kwargs): raise AssertionError('Dry run performed inference')
    monkeypatch.setattr('market.services.research_shadow.predict_shadow_model',forbidden)
    before=predictions.path.read_bytes()
    output=StringIO()
    call_command('run_research_shadow',registry=registry.path,features=features.path,
        governance=governance.path,archive=predictions.path,exchange='TWSE',symbol='2330',
        model_id='synthetic-shadow',model_version='v1',horizon=3,signal_at=SIGNAL,stdout=output)
    assert json.loads(output.getvalue())['inference_performed'] is False
    assert predictions.path.read_bytes()==before


def test_prediction_command_execute_and_retry_are_immutable(system):
    registry,features,governance,predictions,_=system
    for expected in (True,False):
        output=StringIO()
        call_command('run_research_shadow',registry=registry.path,features=features.path,
            governance=governance.path,archive=predictions.path,exchange='TWSE',symbol='2330',
            model_id='synthetic-shadow',model_version='v1',horizon=3,signal_at=SIGNAL,execute=True,stdout=output)
        result=json.loads(output.getvalue())
        assert result['inserted'] is expected and result['production_predictions_enabled'] is False


def test_input_command_blocked_data_does_not_create_feature_archive(inputs,tmp_path,monkeypatch):
    monkeypatch.setattr('django.utils.timezone.now',lambda:SIGNAL+timedelta(seconds=10))
    with inputs[0]._connect('rw') as connection:
        connection.execute('UPDATE research_price_bar SET available_at=NULL')
    target=tmp_path/'absent-features.sqlite3'
    output=StringIO()
    call_command('build_daily_shadow_inputs',prices=inputs[0].path,calendars=inputs[1].path,
        features=target,exchange='TWSE',symbols=['2330'],source='synthetic-fixture',signal_at=SIGNAL,
        execute=True,stdout=output)
    result=json.loads(output.getvalue())
    assert result['ready']==0 and result['inserted']==0 and not target.exists()


def dataset_row(row):
    sample=row.sample
    return dict(sample=dict(symbol=sample.symbol,signal_date=sample.signal_date.isoformat(),
        entry_date=sample.entry_date.isoformat(),exit_date=sample.exit_date.isoformat(),features=list(sample.features),
        net_return=str(sample.net_return),raw_return=str(sample.raw_return),max_adverse=str(sample.max_adverse)),
        feature_available_at=_utc(row.feature_available_at),label_available_at=_utc(row.label_available_at),
        input_sha256=row.input_sha256,label_sha256=row.label_sha256,calendar_sha256=row.calendar_sha256,
        holding_sessions=[day.isoformat() for day in row.holding_sessions])


def test_training_command_dryrun_fit_and_reuse_do_not_touch_holdout(tmp_path,monkeypatch):
    # This is a synthetic command lifecycle, not a fit at the machine's current
    # time. Keep its fixed effective date valid after that date has passed.
    monkeypatch.setattr('market.management.commands.train_research_shadow.timezone.now',
                        lambda:SIGNAL-timedelta(minutes=1))
    train,cal=training_rows()
    source=tmp_path/'observed-fixture.json'
    source.write_text(json.dumps(dict(schema='observed-shadow-training-v1',
        training=list(map(dataset_row,train)),calibration=list(map(dataset_row,cal)))),encoding='utf-8')
    target=tmp_path/'registry.sqlite3'
    args=dict(dataset=source,registry=target,model_id='isolated-cli-shadow',model_version='v1',
              horizon=3,valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))
    output=StringIO()
    call_command('train_research_shadow',**args,stdout=output)
    assert json.loads(output.getvalue())['fitted'] is False and not target.exists()
    output=StringIO()
    call_command('train_research_shadow',**args,execute=True,stdout=output)
    assert json.loads(output.getvalue())['inserted'] is True
    def forbidden(*args,**kwargs): raise AssertionError('Retry retrained the immutable version')
    monkeypatch.setattr('market.management.commands.train_research_shadow.train_shadow_model',forbidden)
    output=StringIO()
    call_command('train_research_shadow',**args,execute=True,stdout=output)
    assert json.loads(output.getvalue())['fitted'] is False
    changed=json.loads(source.read_text(encoding='utf-8'))
    changed['training'][0]['input_sha256']='b'*64
    source.write_text(json.dumps(changed),encoding='utf-8')
    with pytest.raises(CommandError): call_command('train_research_shadow',**args,execute=True)
