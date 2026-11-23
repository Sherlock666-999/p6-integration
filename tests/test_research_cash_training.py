"""Isolated source fixtures; no generated samples are real research evidence."""
from copy import deepcopy
from dataclasses import replace
from datetime import date,datetime,time,timedelta
from decimal import Decimal as D
from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.services.research_cash_training import make_cash_training_row, encode_cash_row,parse_cash_row
from market.services.research_target_contracts import EXACT_SCHEMA, cash_target_contract
from market.services.research_shadow_models import train_shadow_model,validate_shadow_model,audit_shadow_training,predict_shadow_model
from market.services.research_shadow_inputs import build_shadow_input
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_price_store import ResearchPriceStore,PriceObservation,_utc
from market.services.research_total_return import ReturnBar,TotalReturnBenchmark,TAIPEI
from market.services.trading_costs import CostProfile
from tests.test_research_shadow import system,inputs,artifact  # shared isolated runtime fixtures

SIGNAL=datetime(2026,11,23,20,tzinfo=TAIPEI)


@pytest.fixture(scope='module')
def cash_datasets(tmp_path_factory):
    root=tmp_path_factory.mktemp('cash-target-source-fixture')
    calendars=ResearchCalendarStore(root/'calendar.sqlite3');calendars.initialize()
    first=datetime(2026,1,1,16,tzinfo=TAIPEI)
    calendars.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/isolated-calendar',fetched_at=_utc(first)),observed_at=first)
    prices=ResearchPriceStore(root/'prices.sqlite3');prices.initialize()
    days=[];day=date(2026,3,2)
    while len(days)<190:
        if day.weekday()<5:days.append(day)
        day+=timedelta(days=1)
    observations=[]
    for index,day in enumerate(days):
        observations.append(PriceObservation('TWSE','2330','D','isolated-source',
            datetime.combine(day,time(0),TAIPEI),datetime.combine(day,time(13,30),TAIPEI),
            datetime.combine(day,time(15),TAIPEI),datetime.combine(day,time(15),TAIPEI),'v1',
            D('100'),D('102'),D('98'),D('101') if index%2 else D('99'),100000))
    prices.append(observations)
    profile=CostProfile('cash-fixture-v1',date(2025,1,1),date(2026,12,31),D('.001425'),D('10'),D('20'),D('.003'),D('0'),'isolated research assumptions')
    def build(horizon):
        rows=[]
        for index in range(20,175):
            signal=datetime.combine(days[index],time(20),TAIPEI)
            completed=datetime.combine(days[index+horizon],time(16),TAIPEI)
            feature=build_shadow_input(prices,calendars,exchange='TWSE',symbol='2330',source='isolated-source',signal_at=signal)
            path=observations[index+1:index+horizon+1]
            bars=[ReturnBar('TWSE','2330',item.bar_start_at.date(),item.open,item.high,item.low,item.close,item.volume_shares,
                item.available_at,item.source,item.revision,tradable=True,limit_down=D('90'),limit_up=D('110')) for item in path]
            benchmark=[TotalReturnBenchmark(bar.trade_date,D('100'),D('100'),bar.available_at,'isolated-tr-index','v1') for bar in bars]
            calendar=calendars.sessions_as_of(exchange='TWSE',since=days[index]+timedelta(days=1),until=days[index+horizon],prediction_at=completed)
            options=dict(exchange='TWSE',symbol='2330',sessions=days[index:index+horizon+1],signal_date=days[index],horizon_sessions=horizon,
                stock_bars=bars,benchmark_bars=benchmark,profile=profile,
                action_state=dict(exchange='TWSE',symbol='2330',source='isolated-actions',coverage_status='complete',
                    starts_on=days[index+1],ends_on=days[index+horizon],coverage_available_at=_utc(completed),
                    coverage_sha256='a'*64,coverage_revision='v1',actions=[]))
            rows.append(make_cash_training_row(feature,options,calendar,label_computed_at=completed))
        return rows[:100],rows[110:150]
    return build


@pytest.fixture(scope='module')
def dataset(cash_datasets):
    return cash_datasets(3)


def parameters():
    return dict(horizon=3,trained_at=SIGNAL-timedelta(hours=1),valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))


def test_exact_rows_rebuild_cash_labels_and_artifact_declares_target(dataset):
    train,cal=dataset
    artifact=train_shadow_model(train,cal,**parameters())
    assert artifact['schema']==EXACT_SCHEMA
    assert artifact['target_contract']==cash_target_contract(train[0].label_inputs['profile'])
    assert artifact['target_contract']['label_version']=='short-total-return-raw-cash-v2'
    assert artifact['cost_model_version']=='tw-stock-cash-order-v1'
    assert artifact['status']=='research_only'
    assert artifact==train_shadow_model(train[::-1],cal[::-1],**parameters())
    # Independent first fixture exit is 101: paid 100143, net 100553.
    from decimal import localcontext
    with localcontext() as context:
        context.prec=34
        assert train[0].sample.net_return==D('410')/D('100143')


def test_five_day_cash_model_has_a_separate_maturity_and_manifest(cash_datasets,dataset):
    train,cal=cash_datasets(5)
    artifact=train_shadow_model(train,cal,**dict(parameters(),horizon=5))
    three=train_shadow_model(*dataset,**parameters())
    assert artifact['horizon']==5 and artifact['training_manifest']!=three['training_manifest']
    assert artifact['provenance_sha256']!=three['provenance_sha256']


@pytest.mark.parametrize('damage',['net_return','raw_return','risk','feature','label_hash','computed_late','holding_calendar'])
def test_arbitrary_labels_features_or_receipt_times_are_rejected(dataset,damage):
    train,cal=dataset;train=list(train);row=deepcopy(train[0])
    if damage=='net_return':row=replace(row,sample=replace(row.sample,net_return=D('.7')))
    elif damage=='raw_return':row=replace(row,sample=replace(row.sample,raw_return=D('.7')))
    elif damage=='risk':row=replace(row,sample=replace(row.sample,max_adverse=D('0')))
    elif damage=='feature':row.feature_evidence['features']['return_1d']=.9
    elif damage=='label_hash':row=replace(row,label_sha256='f'*64)
    elif damage=='computed_late':row=replace(row,label_computed_at=SIGNAL)
    elif damage=='holding_calendar':row.holding_calendar['sources'][0]['closed_dates']=[row.sample.entry_date.isoformat()]
    train[0]=row
    with pytest.raises(ValueError):audit_shadow_training(train,cal,**parameters())


def test_legacy_and_different_cash_profiles_cannot_be_mixed(dataset):
    from tests.test_research_shadow import training_rows
    train,cal=dataset
    with pytest.raises(ValueError,match='target'):
        audit_shadow_training(train,training_rows()[1],**parameters())
    changed=deepcopy(train[0]);changed.label_inputs['initial_shares']=2000
    changed=make_cash_training_row(changed.feature_evidence,changed.label_inputs,changed.holding_calendar,
                                  label_computed_at=changed.label_computed_at)
    with pytest.raises(ValueError,match='target'):
        audit_shadow_training([changed,*train[1:]],cal,**parameters())


def test_json_v2_training_command_is_dry_by_default_and_immutable_on_retry(dataset,tmp_path,monkeypatch):
    train,cal=dataset
    source=tmp_path/'dataset.json'
    source.write_text(json.dumps(dict(schema='observed-shadow-training-cash-v1',
        training=[encode_cash_row(row) for row in train],calibration=[encode_cash_row(row) for row in cal])),encoding='utf-8')
    registry=tmp_path/'registry.sqlite3'
    options=dict(dataset=source,registry=registry,model_id='isolated-cash',model_version='v1',horizon=3,
                 valid_from=SIGNAL,expires_at=SIGNAL+timedelta(days=7))
    # Registration must precede the synthetic future signal; no real model is registered.
    from tests.test_research_shadow import TAIPEI as ZONE
    clock=SIGNAL-timedelta(hours=1)
    monkeypatch.setattr('market.management.commands.train_research_shadow.timezone.now',lambda:clock)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return clock.astimezone(tz or ZONE)
    monkeypatch.setattr('market.services.research_registry.datetime',Clock)
    output=StringIO();call_command('train_research_shadow',**options,stdout=output)
    assert json.loads(output.getvalue())['fitted'] is False and not registry.exists()
    output=StringIO();call_command('train_research_shadow',**options,execute=True,stdout=output)
    assert json.loads(output.getvalue())['fitted'] is True
    def forbidden(*args,**kwargs):raise AssertionError('Idempotent retry refitted the model')
    monkeypatch.setattr('market.management.commands.train_research_shadow.train_shadow_model',forbidden)
    output=StringIO();call_command('train_research_shadow',**options,execute=True,stdout=output)
    assert json.loads(output.getvalue())['fitted'] is False


@pytest.mark.parametrize('damage',['missing','hash','shares','legacy_schema'])
def test_cash_artifact_target_cannot_be_omitted_or_relabelled(dataset,damage):
    model=train_shadow_model(*dataset,**parameters())
    if damage=='missing':del model['target_contract']
    elif damage=='hash':model['target_contract']['cost_profile_sha256']='0'*64
    elif damage=='shares':model['target_contract']['initial_shares']=True
    else:model['schema']='daily-prospective-shadow-v1'
    with pytest.raises(ValueError):validate_shadow_model(model)


def test_exact_target_is_carried_into_prospective_record_and_reused(system,dataset,monkeypatch):
    from uuid import uuid4
    registry,features,governance,predictions,clock=system
    clock.current=SIGNAL-timedelta(minutes=30)
    model=train_shadow_model(*dataset,**parameters())
    registry.register_shadow_model(model_id='isolated-cash',version='v1',horizon=3,artifact=model,manifest={'fixture':True})
    identity=dict(model_id='isolated-cash',version='v1',horizon=3)
    # Research shadow is a candidate transition, separate from failed OOS review.
    for revision,action in enumerate(['register','shadow']):
        governance.transition(registry,identity=identity,action=action,expected_revision=revision,request_id=uuid4().hex)
    clock.current=SIGNAL+timedelta(seconds=15)
    options=dict(exchange='TWSE',symbol='2330',model_id='isolated-cash',version='v1',horizon=3,signal_at=SIGNAL)
    inserted,record=predictions.save(registry,features,governance,**options)
    assert inserted and record['target_contract']==model['target_contract']
    def forbidden(*args,**kwargs):raise AssertionError('Retry recomputed inference')
    monkeypatch.setattr('market.services.research_shadow.predict_shadow_model',forbidden)
    assert predictions.save(registry,features,governance,**options)==(False,record)


@pytest.mark.parametrize('damage',['financial_float','caller_label','early_computation'])
def test_json_contract_does_not_accept_arbitrary_answers_or_float_prices(dataset,damage):
    document=encode_cash_row(dataset[0][0])
    if damage=='financial_float':document['label_inputs']['stock_bars'][0]['open']=100.0
    elif damage=='caller_label':document['sample']={'net_return':'.9'}
    else:document['label_computed_at']=_utc(datetime.combine(dataset[0][0].sample.exit_date,time(12),TAIPEI))
    with pytest.raises(ValueError):parse_cash_row(document)


def test_cost_expiry_never_becomes_an_assumed_future_fee_schedule(dataset):
    model=train_shadow_model(*dataset,**parameters())
    contract=cash_target_contract(replace(dataset[0][0].label_inputs['profile'],valid_through=date(2026,11,24)))
    model['target_contract']=contract
    with pytest.raises(ValueError,match='cost coverage'):
        predict_shadow_model(model,features=dict(zip(model['feature_names'],dataset[0][0].sample.features)),prediction_at=SIGNAL)
