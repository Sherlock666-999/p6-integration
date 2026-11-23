"""Isolated engineering evidence only; these are never real training rows."""
from dataclasses import replace
from datetime import date,datetime,time,timedelta
from decimal import Decimal,localcontext
import hashlib

import pytest

from market.services.research_corporate_actions import CorporateAction
from market.services.research_features import ResearchFeatureStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_observed_labels import holding_schedule
from market.services.research_historical_asof import reconstruct_price_features,save_reconstructed_feature
from market.services.research_price_store import PriceObservation,_utc
from market.services.research_qualification import qualify_sample,assess_stock_cash_label
from market.services.research_short_labels import build_short_return_label
from market.services.research_total_return import ReturnBar,TAIPEI
from market.services.trading_costs import CostProfile,HISTORICAL_TWSE_TICK_VERSION,compute_buy_cash,validate_cost_date

D=Decimal
SEEN=datetime(2026,11,22,15,tzinfo=TAIPEI)


def historical_inputs(tmp_path):
    days=[];day=date(2022,1,3)
    while len(days)<21:
        if day.weekday()<5:days.append(day)
        day+=timedelta(days=1)
    bars=[PriceObservation('TWSE','2330','D','isolated-official-raw',datetime.combine(day,time(9),TAIPEI),
        datetime.combine(day,time(13,30),TAIPEI),SEEN,SEEN,'r'+str(i),D(100),D(102),D(98),D(101),10000)
        for i,day in enumerate(days)]
    proofs={}
    for bar,day in zip(bars,days):
        published=datetime.combine(day,time(17,30),TAIPEI)
        quote=f'Isolated test original revision {bar.revision}: {day.isoformat()} finalized raw OHLCV published at {published.isoformat()}.'
        path=tmp_path/(day.isoformat()+'.txt');path.write_text(quote,encoding='utf-8')
        proofs[day.isoformat()]=dict(exchange='TWSE',symbol='2330',source=bar.source,revision=bar.revision,
            trade_date=day.isoformat(),public_by=published.isoformat(),source_url='https://www.twse.com.tw/isolated-engineering-proof',
            document_path=str(path),document_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            supporting_quote=quote,revision_vintage_verified=True,proof_version='exact-bar-publication-reviewed-v1')
    return bars,dict(signal_at=datetime.combine(days[-1],time(20),TAIPEI),expected_sessions=days,proofs=proofs)


def profile():
    return CostProfile('isolated-historical-cost-v1',date(2021,1,1),date(2026,11,20),D('.001425'),D(10),D(20),D('.003'),D(0),
                       'isolated fixed broker scenario',tick_rule_version=HISTORICAL_TWSE_TICK_VERSION)


def cash_inputs():
    days=[date(2022,1,3)+timedelta(days=i) for i in range(4)]
    bars=[ReturnBar('TWSE','2330',day,D(100),D(102),D(98),D(101),100000,SEEN,'isolated-raw','r1',
                   tradable=True,limit_down=D(90),limit_up=D(110)) for day in days[1:]]
    state=dict(exchange='TWSE',symbol='2330',source='isolated-actions',coverage_status='complete',
        starts_on=days[1],ends_on=days[-1],coverage_available_at=_utc(SEEN),coverage_sha256='a'*64,
        coverage_revision='r1',actions=[])
    return dict(exchange='TWSE',symbol='2330',sessions=days,signal_date=days[0],horizon_sessions=3,
                stock_bars=bars,action_state=state,profile=profile(),label_as_of=SEEN)


def test_reconstruction_separates_original_clock_and_saves_once(tmp_path):
    bars,kwargs=historical_inputs(tmp_path);before=[bar.row() for bar in bars]
    result=reconstruct_price_features(bars,**kwargs)
    assert result['status']=='ready' and result['history_kind']=='reconstructed_asof_input'
    assert result['features']['return_1d']==0
    assert [bar.row() for bar in bars]==before
    assert all(bar.first_seen_at.year==2026 for bar in bars)
    store=ResearchFeatureStore(tmp_path/'features.sqlite3')
    assert save_reconstructed_feature(store,result,exchange='TWSE',symbol='2330') is True
    second=reconstruct_price_features(bars,**kwargs)
    assert save_reconstructed_feature(store,second,exchange='TWSE',symbol='2330') is False


def test_current_receipt_without_publication_proof_is_not_pit(tmp_path):
    bars,kwargs=historical_inputs(tmp_path)
    result=reconstruct_price_features(bars,**dict(kwargs,proofs={}))
    assert result['status']=='blocked_data' and result['features'] is None
    assert result['diagnostic_feature_vector'] is not None
    with pytest.raises(ValueError,match='diagnostic'):
        save_reconstructed_feature(ResearchFeatureStore(tmp_path/'not-created.sqlite3'),result,exchange='TWSE',symbol='2330')
    assert not (tmp_path/'not-created.sqlite3').exists()


@pytest.mark.parametrize('problem,reason',[
 ('late','not_public'),('vintage','vintage_unverified'),('wrong_revision','identity_mismatch'),
 ('tamper','sha_mismatch'),('no_time','bound_not_in_evidence')])
def test_unverified_or_future_publication_rejected(tmp_path,problem,reason):
    bars,kwargs=historical_inputs(tmp_path);key=kwargs['expected_sessions'][-1].isoformat();proof=kwargs['proofs'][key]
    if problem=='late':proof['public_by']=(kwargs['signal_at']+timedelta(hours=1)).isoformat()
    elif problem=='vintage':proof['revision_vintage_verified']=False
    elif problem=='wrong_revision':proof['revision']='different-vintage'
    elif problem=='tamper':proof['document_sha256']='b'*64
    else:proof['public_by']=proof['public_by'].replace('17:30','18:30')
    result=reconstruct_price_features(bars,**kwargs)
    assert result['status']=='blocked_data' and any(reason in r for r in result['missing_reasons'])


def test_t_plus_one_bar_cannot_enter_t_features(tmp_path):
    bars,kwargs=historical_inputs(tmp_path)
    bars.append(replace(bars[-1],bar_start_at=bars[-1].bar_start_at+timedelta(days=1),bar_end_at=bars[-1].bar_end_at+timedelta(days=1)))
    with pytest.raises(ValueError,match='Future'):
        reconstruct_price_features(bars,**kwargs)


def test_duplicate_and_wrong_signal_session_rejected(tmp_path):
    bars,kwargs=historical_inputs(tmp_path)
    with pytest.raises(ValueError,match='Duplicate'):
        reconstruct_price_features([*bars,bars[-1]],**kwargs)
    with pytest.raises(ValueError,match='final input'):
        reconstruct_price_features(bars,**dict(kwargs,signal_at=kwargs['signal_at']+timedelta(days=1)))


def test_no_benchmark_blocks_full_contract_but_not_verified_fit_component():
    data=cash_inputs();label=assess_stock_cash_label(**data)
    assert label['status']=='ready_research_label'
    with localcontext() as ctx:
        ctx.prec=34
        assert D(label['net_total_return'])==D(410)/D(100143)
    levels=qualify_sample(feature_ready=True,cash_label=label)
    assert levels['MODEL_TRAINABLE'] is True
    assert levels['BACKTEST_ELIGIBLE'] is False and levels['FULLY_VALIDATED'] is False
    original=build_short_return_label(**data,benchmark_bars=[])
    assert original['status']=='blocked_data' and original['missing_reason']=='total_return_benchmark_missing'
    assert label['label_version']!=original['label_version']


def test_three_levels_do_not_publish_even_if_all_evidence_flags_pass():
    label=assess_stock_cash_label(**cash_inputs())
    b=qualify_sample(feature_ready=True,cash_label=label,strategy_execution_verified=True)
    assert b['BACKTEST_ELIGIBLE'] and not b['FULLY_VALIDATED']
    c=qualify_sample(feature_ready=True,cash_label=label,strategy_execution_verified=True,benchmark_complete=True,
                     independent_test_complete=True,statistical_validation_complete=True)
    assert c['FULLY_VALIDATED'] and c['servable'] is False


@pytest.mark.parametrize('problem',['unknown_actions','unknown_constraints','locked'])
def test_fit_still_requires_verified_cash_not_just_prices(problem):
    data=cash_inputs()
    if problem=='unknown_actions':data['action_state']={**data['action_state'],'coverage_status':'missing'}
    elif problem=='unknown_constraints':data['stock_bars']=[replace(bar,tradable=None) for bar in data['stock_bars']]
    else:data['stock_bars']=[replace(bar,open=D(90),close=D(90),low=D(90),high=D(90)) for bar in data['stock_bars']]
    label=assess_stock_cash_label(**data)
    assert label['status']=='blocked_data'
    assert not qualify_sample(feature_ready=True,cash_label=label)['MODEL_TRAINABLE']


def test_cash_dividend_counted_once_without_adjusting_raw_prices_twice():
    data=cash_inputs();day=data['sessions'][2]
    action=CorporateAction('TWSE','2330','isolated-actions','dividend',day,'cash_dividend',D(1),D(4),None,SEEN,SEEN,'r1')
    data['action_state']={**data['action_state'],'actions':[action]}
    data['stock_bars']=[replace(bar,open=D(96),high=D(98),low=D(94),close=D(97)) if bar.trade_date>=day else bar for bar in data['stock_bars']]
    label=assess_stock_cash_label(**data)
    assert label['cash_entitlements']=='4000'
    with localcontext() as ctx:
        ctx.prec=34
        assert D(label['net_total_return'])==D(428)/D(100143)


def test_historical_cost_version_enables_2022_without_changing_default():
    cost=compute_buy_cash(D(100),1000,trade_date=date(2022,1,4),unit='board',profile=profile())
    assert cost['cash']==D(100143)
    old=replace(profile(),tick_rule_version='tw-stock-bands-research-2025-2026-v1')
    with pytest.raises(ValueError,match='verified'):
        validate_cost_date(date(2022,1,4),old)
    for day in (date(2020,12,31),date(2026,11,23)):
        with pytest.raises(ValueError):validate_cost_date(day,profile())


def test_pending_is_not_zero_return_or_trainable():
    data=cash_inputs();data['label_as_of']=datetime(2022,1,4,10,tzinfo=TAIPEI)
    label=assess_stock_cash_label(**data)
    assert label['status']=='pending_maturity' and label['net_total_return'] is None
    assert not qualify_sample(feature_ready=True,cash_label=label)['MODEL_TRAINABLE']


def test_feature_vector_cannot_be_changed_after_proof_validation(tmp_path):
    bars,kwargs=historical_inputs(tmp_path)
    result=reconstruct_price_features(bars,**kwargs)
    result['features']={**result['features'],'return_1d':.7}
    with pytest.raises(ValueError,match='reproduce'):
        save_reconstructed_feature(ResearchFeatureStore(tmp_path/'no.sqlite3'),result,exchange='TWSE',symbol='2330')
    assert not (tmp_path/'no.sqlite3').exists()


def test_calendar_closure_aligns_next_session_and_does_not_backdate(tmp_path):
    store=ResearchCalendarStore(tmp_path/'calendar.sqlite3');store.initialize()
    # Isolated schedule with an explicitly cited one-day closure, no price data.
    observed=datetime(2024,11,1,15,tzinfo=TAIPEI)
    schedule=dict(exchange='TWSE',year=2024,source_url='https://www.twse.com.tw/holidaySchedule/holidaySchedule',
        closed_dates=['2024-10-31'],fetched_at=observed.isoformat(),supplemental_closures=[dict(
            exchange='TWSE',closed_date='2024-10-31',source_url='https://wwwc.twse.com.tw/isolated-proof.pdf',
            body_sha256='a'*64,retrieved_at=observed.isoformat(),source_published_on='2024-10-30',
            closure_scope='full_session',verification_version='official-body-reviewed-v1')])
    assert store.append_calendar(schedule,observed_at=observed) is True
    assert store.append_calendar(schedule,observed_at=observed+timedelta(seconds=1)) is False
    assert store.calendar_as_of(exchange='TWSE',year=2024,prediction_at=observed-timedelta(seconds=1)) is None
    result=holding_schedule(store,exchange='TWSE',signal_date=date(2024,10,30),horizon=3,as_of=observed)
    assert result['sessions']==[date(2024,10,30),date(2024,11,1),date(2024,11,4),date(2024,11,5)]
