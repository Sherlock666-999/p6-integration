"""Synthetic cash/execution engineering cases, not real intraday performance."""
from copy import deepcopy
from dataclasses import replace
from datetime import date,datetime,time,timedelta
from decimal import Decimal as D,localcontext
import json
import pytest
from market.services.research_intraday_labels import IntradayMinuteReceipt,build_intraday_absolute_cash_label,LABEL_VERSION
from market.services.research_total_return import ReturnBar,TAIPEI
from market.services.research_corporate_actions import CorporateAction
from market.services.trading_costs import CostProfile
from market.services.research_price_store import _utc


def receipt(day,*,exit_price=None):
    data=[]
    for i in range(271):
        start=datetime.combine(day,time(9),TAIPEI)+timedelta(minutes=i)
        if time(13,25)<=start.time()<time(13,30):continue
        price=exit_price if exit_price is not None else 100
        low=price if exit_price is not None else (40 if i==5 else 99)
        close=price if exit_price is not None else (101 if i==270 else 100)
        data.append(dict(date=start.isoformat(),open=price,high=max(price+1,close),low=low,close=close,volume=1))
    body=json.dumps(dict(symbol='2330',timeframe='1',data=data),separators=(',',':')).encode()
    url='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/2330?timeframe=1&sort=asc&from='+day.isoformat()+'&to='+day.isoformat()
    return IntradayMinuteReceipt(body,url,datetime.combine(day,time(15),TAIPEI))


def inputs(horizon=3):
    days=[date(2026,11,13),date(2026,11,16),date(2026,11,17),date(2026,11,18),date(2026,11,19)]
    signal=datetime.combine(days[0],time(10,30),TAIPEI)
    seen=datetime(2026,11,20,16,tzinfo=TAIPEI)
    bars=[ReturnBar('TWSE','2330',d,D('100'),D('102') if d==days[0] else D('104'),
        D('40') if d==days[0] else D('100'),D('101') if d==days[0] else D('103'),1000000,
        datetime.combine(d,time(15),TAIPEI),'isolated-daily','v1',tradable=True,limit_down=D('40'),limit_up=D('160')) for d in days]
    state=dict(exchange='TWSE',symbol='2330',source='isolated-action',coverage_status='complete',
        starts_on=days[0],ends_on=days[-1],coverage_available_at=_utc(seen),coverage_sha256='a'*64,actions=[])
    profile=CostProfile('isolated-minute-cash',date(2025,1,1),date(2026,12,31),D('.001425'),D('10'),D('20'),D('.003'),D('0'),'isolated fixture')
    return dict(signal_at=signal,actual_signal_at=signal+timedelta(seconds=20),sessions=days,horizon_sessions=horizon,
        entry_receipt=receipt(days[0]),exit_receipt=receipt(days[horizon-1],exit_price=103),
        stock_bars=bars,action_state=state,profile=profile,label_as_of=seen)


def mutate_receipt(r,fn):
    payload=json.loads(r.body);fn(payload['data'])
    return replace(r,body=json.dumps(payload,separators=(',',':')).encode())


@pytest.mark.parametrize('horizon',[3,5])
def test_exact_costs_entry_after_actual_signal_and_preentry_low_excluded(horizon):
    data=inputs(horizon);out=build_intraday_absolute_cash_label(**data)
    assert out['status']=='ready_research_label' and out['label_version']==LABEL_VERSION
    assert out['label_start_at']=='2026-11-13T02:31:00.000000+00:00'
    assert out['exit_date']==data['sessions'][horizon-1].isoformat()  # weekend not counted
    assert out['label_end_at'].endswith('05:31:00.000000+00:00')
    with localcontext() as c:
        c.prec=34
        # Buy100000+143; sell103000-147-309=102544.
        assert D(out['net_total_return'])==D(2401)/D(100143)
        assert D(out['max_adverse_wealth_bound'])==-D(1143)/D(100143)
    assert D(out['gross_total_return'])==D('.03')
    assert out['actually_observed_fill'] is False and out['MODEL_TRAINABLE'] is False
    assert out['execution_cashflows']['buy']['fee']=='143'


def test_no_pretend_maturity_receipt_or_tradability():
    data=inputs()
    assert build_intraday_absolute_cash_label(**dict(data,label_as_of=data['signal_at']))['status']=='pending_maturity'
    assert build_intraday_absolute_cash_label(**dict(data,entry_receipt=None))['missing_reason']=='original_entry_or_exit_minute_receipt_missing'
    late=replace(data['entry_receipt'],received_at=data['label_as_of']+timedelta(seconds=1))
    assert 'not_available_at_cutoff' in build_intraday_absolute_cash_label(**dict(data,entry_receipt=late))['missing_reason']
    unknown=[replace(b,tradable=None) for b in data['stock_bars']]
    assert 'tradability' in build_intraday_absolute_cash_label(**dict(data,stock_bars=unknown))['missing_reason']
    state=dict(data['action_state'],coverage_status='missing')
    assert 'coverage_missing' in build_intraday_absolute_cash_label(**dict(data,action_state=state))['missing_reason']


def test_original_multisession_exit_receipt_preserves_outcome_and_rejects_unrequested_dates():
    from market.services.research_historical_minute_backfill import historical_url
    data=inputs();day=data['sessions'][2];prior=data['sessions'][1]
    one=data['exit_receipt']
    doc=json.loads(one.body);doc.update(exchange='TWSE',market='TSE',type='EQUITY')
    doc['data']=json.loads(receipt(prior,exit_price=100).body)['data']+doc['data']
    raw=json.dumps(doc).encode()
    packet=IntradayMinuteReceipt(raw,historical_url(prior,day),data['label_as_of'])
    original=build_intraday_absolute_cash_label(**data)
    result=build_intraday_absolute_cash_label(**dict(data,exit_receipt=packet))
    assert result['status']=='ready_research_label'
    assert result['net_total_return']==original['net_total_return']
    assert result['input_sha256']!=original['input_sha256']
    assert packet.candles(data['sessions'][0],data['label_as_of']) is None
    doc['data']+=json.loads(receipt(data['sessions'][0]).body)['data']
    with pytest.raises(ValueError,match='Unexpected date'):
        replace(packet,body=json.dumps(doc).encode()).candles(day,data['label_as_of'])


def test_first_low_volume_minute_cannot_be_skipped_to_choose_better_entry():
    data=inputs()
    out=build_intraday_absolute_cash_label(**dict(data,initial_shares=2000))
    assert out['missing_reason']=='first_post_signal_minute_volume_below_order_size' and out['net_total_return'] is None
    entry=mutate_receipt(data['entry_receipt'],lambda rows:[r.update(volume=0) for r in rows if 'T10:' in r['date'] or 'T11:' in r['date']])
    out=build_intraday_absolute_cash_label(**dict(data,entry_receipt=entry))
    assert out['missing_reason']=='post_signal_execution_gap_unresolved'


def test_cash_entitlement_counted_once_and_entry_date_ex_dividend_not_entitled():
    data=inputs();state=deepcopy(data['action_state']);seen=data['label_as_of']
    action=CorporateAction('TWSE','2330','isolated-action','cash',data['sessions'][1],'cash_dividend',D(1),D(4),None,seen,seen,'v1')
    state['actions']=[action]
    out=build_intraday_absolute_cash_label(**dict(data,action_state=state))
    with localcontext() as c:
        c.prec=34
        assert D(out['net_total_return'])==D(6401)/D(100143)
    assert out['cash_entitlements']=='4000'
    state['actions']=[replace(action,effective_date=data['sessions'][0])]
    assert build_intraday_absolute_cash_label(**dict(data,action_state=state))['cash_entitlements']=='0'


def test_split_requires_exit_auction_capacity_and_unknown_action_not_zero():
    data=inputs();state=deepcopy(data['action_state']);seen=data['label_as_of']
    action=CorporateAction('TWSE','2330','isolated-action','split',data['sessions'][1],'split',D(2),D(0),None,seen,seen,'v1')
    state['actions']=[action]
    assert build_intraday_absolute_cash_label(**dict(data,action_state=state))['missing_reason']=='exit_auction_volume_below_adjusted_order_size'
    state['actions']=[replace(action,kind='unmodeled')]
    assert build_intraday_absolute_cash_label(**dict(data,action_state=state))['missing_reason']=='unmodeled_company_action'


@pytest.mark.parametrize('damage',['terminal_missing','price_conflict','raw_adjusted','locked_exit','expired_cost','wrong_symbol','credential_url'])
def test_invalid_or_unprovable_execution_not_fabricated(damage):
    data=inputs()
    if damage=='terminal_missing':data['entry_receipt']=mutate_receipt(data['entry_receipt'],lambda rows:rows.pop())
    elif damage=='price_conflict':data['stock_bars'][0]=replace(data['stock_bars'][0],close=D(100))
    elif damage=='raw_adjusted':
        data['stock_bars'][0]=replace(data['stock_bars'][0],price_basis='adjusted')
        with pytest.raises(ValueError):build_intraday_absolute_cash_label(**data)
        return
    elif damage=='locked_exit':
        data['stock_bars']=[replace(b,limit_up=D(103),high=min(b.high,D(103))) for b in data['stock_bars']]
        data['exit_receipt']=mutate_receipt(data['exit_receipt'],lambda rows:[r.update(high=103,low=103,open=103,close=103) for r in rows])
    elif damage=='expired_cost':data['profile']=replace(data['profile'],valid_through=date(2026,11,12))
    elif damage=='wrong_symbol':
        data['stock_bars'][0]=replace(data['stock_bars'][0],symbol='2603')
        with pytest.raises(ValueError):build_intraday_absolute_cash_label(**data)
        return
    else:
        data['entry_receipt']=replace(data['entry_receipt'],source_url=data['entry_receipt'].source_url+'&api_key=synthetic-secret')
        with pytest.raises(ValueError):build_intraday_absolute_cash_label(**data)
        return
    out=build_intraday_absolute_cash_label(**data)
    assert out['status']=='blocked_data' and out['net_total_return'] is None and out['label_win'] is None


def test_horizon_and_signal_identity_are_not_daily_or_backdated():
    data=inputs()
    for changes in [dict(horizon_sessions=True),dict(horizon_sessions=30),dict(actual_signal_at=data['signal_at']-timedelta(seconds=1))]:
        with pytest.raises(ValueError):build_intraday_absolute_cash_label(**dict(data,**changes))


@pytest.mark.parametrize('receipt_name',['entry_receipt','exit_receipt'])
@pytest.mark.parametrize('field,value',[('exchange','TPEX'),('market','OTC'),('type','INDEX')])
def test_original_receipt_rejects_conflicting_market_or_asset_identity(receipt_name,field,value):
    data=inputs();original=data[receipt_name];payload=json.loads(original.body)
    payload[field]=value
    data[receipt_name]=replace(original,body=json.dumps(payload,separators=(',',':')).encode())
    with pytest.raises(ValueError,match='another market or asset'):
        build_intraday_absolute_cash_label(**data)


def test_original_receipt_accepts_consistent_explicit_identity():
    data=inputs()
    for name in ('entry_receipt','exit_receipt'):
        original=data[name];payload=json.loads(original.body)
        payload.update(exchange='TWSE',market='TSE',type='EQUITY')
        data[name]=replace(original,body=json.dumps(payload,separators=(',',':')).encode())
    assert build_intraday_absolute_cash_label(**data)['status']=='ready_research_label'


@pytest.mark.parametrize('missing_clock',['10:32','11:00','13:24'])
def test_missing_post_entry_minute_cannot_become_a_ready_cash_label(missing_clock):
    data=inputs()
    # The daily low is already 40. Retaining this post-entry low proves a
    # roughly 60% drawdown; omitting it must not turn that into a 1% bound.
    full=mutate_receipt(data['entry_receipt'],lambda rows:[r.update(low=40)
        for r in rows if 'T11:00:' in r['date']])
    verified=build_intraday_absolute_cash_label(**dict(data,entry_receipt=full))
    assert verified['status']=='ready_research_label'
    assert D(verified['max_adverse_wealth_bound'])<D('-.6')
    sparse=mutate_receipt(full,lambda rows:rows.__setitem__(slice(None),
        [r for r in rows if 'T'+missing_clock+':' not in r['date']]))
    blocked=build_intraday_absolute_cash_label(**dict(data,entry_receipt=sparse))
    assert blocked['status']=='blocked_data'
    assert blocked['missing_reason']=='post_entry_minute_coverage_incomplete'
    assert blocked['net_total_return'] is None and blocked['label_win'] is None
    assert blocked.get('max_adverse_wealth_bound') is None


def test_post_entry_coverage_preserves_conditional_entry_and_auction_gap():
    data=inputs()
    # The target explicitly uses the first supplied traded minute within its
    # two-minute window. Earlier missing slots do not alter that contract.
    entry=mutate_receipt(data['entry_receipt'],lambda rows:rows.__setitem__(slice(None),
        [r for r in rows if 'T10:31:' not in r['date']]))
    result=build_intraday_absolute_cash_label(**dict(data,entry_receipt=entry))
    assert result['status']=='ready_research_label'
    assert result['label_start_at']=='2026-11-13T02:32:00.000000+00:00'
    assert len(json.loads(entry.body)['data'])==265  # 13:25–13:29 are not missing evidence.


def test_slippage_unknown_volume_and_cash_coverage_proof_are_explicit():
    data=inputs()
    missing=mutate_receipt(data['entry_receipt'],lambda rows:rows[0].update(volume=None))
    assert build_intraday_absolute_cash_label(**dict(data,entry_receipt=missing))['status']=='blocked_data'
    tight=[replace(b,limit_up=D(104)) for b in data['stock_bars']]
    out=build_intraday_absolute_cash_label(**dict(data,stock_bars=tight,profile=replace(data['profile'],slippage_bps=D(1000))))
    assert out['missing_reason']=='slippage_execution_outside_session_limits'
    state=dict(data['action_state']);state.pop('coverage_sha256')
    assert build_intraday_absolute_cash_label(**dict(data,action_state=state))['missing_reason']=='corporate_action_coverage_evidence_invalid'


def test_readonly_audit_lists_missing_independent_inputs_and_creates_nothing(tmp_path):
    from io import StringIO
    from django.core.management import call_command
    output=StringIO()
    call_command('audit_intraday_cash_readiness',root=tmp_path,signal_at=inputs()['signal_at'],stdout=output)
    result=json.loads(output.getvalue())
    assert result['fit_calls']==result['requests']==result['mysql_writes']==0
    for horizon in ('3','5'):
        row=result['results'][horizon]
        assert row['status']=='blocked_data' and row['label'] is None
        assert 'input:missing_calendar_archive' in row['missing']
        assert 'observed_intraday_feature_snapshot_missing' in row['missing']
        assert 'original_entry_minute_receipt_missing' in row['missing']
        assert 'explicit_cost_profile_missing' in row['missing']
    assert not list(tmp_path.iterdir())


def test_receipt_manifest_sha_and_secret_url_rejected_without_export(tmp_path):
    from io import StringIO
    from django.core.management import call_command
    from django.core.management.base import CommandError
    import hashlib
    data=inputs();r=data['entry_receipt'];body=tmp_path/'original.body';body.write_bytes(r.body)
    manifest=tmp_path/'receipt.json'
    row=dict(trade_date=data['signal_at'].date().isoformat(),body_file=body.name,
        body_sha256='0'*64,source_url=r.source_url,received_at=r.received_at.isoformat())
    def run():
        manifest.write_text(json.dumps(dict(schema='intraday-original-minute-receipts-v1',receipts=[row])))
        with pytest.raises(CommandError) as error:
            call_command('audit_intraday_cash_readiness',root=tmp_path,signal_at=data['signal_at'],receipt_manifest=manifest,stdout=StringIO())
        assert 'synthetic-private-key' not in str(error.value)
    run()
    row.update(body_sha256=hashlib.sha256(r.body).hexdigest(),source_url=r.source_url+'&api_key=synthetic-private-key')
    run()
    assert body.read_bytes()==r.body and not list(tmp_path.glob('*.sqlite3'))


def test_settlement_adapter_binds_feature_time_and_delegates_real_cash_core(tmp_path,monkeypatch):
    """Isolated adapter interfaces; core arithmetic/receipt parsing remains real."""
    from types import SimpleNamespace
    from market.services import research_intraday_settlement as adapter
    from market.services.research_price_store import PriceObservation
    data=inputs();signal=data['signal_at']
    payload=dict(status='ready_intraday_input',missing_reasons=[],input_sha256='b'*64,source_cutoff=_utc(signal))
    snapshot=dict(features=payload,input_sha256='b'*64,source_cutoff=_utc(signal),created_at=_utc(data['actual_signal_at']))
    for name in ('v3-cached-minute-observations.sqlite3','v3-calendar-observations.sqlite3',
        'v3-intraday-feature-observations.sqlite3','v3-cached-price-observations.sqlite3',
        'v3-corporate-actions.sqlite3','v3-return-evidence.sqlite3'):(tmp_path/name).write_bytes(b'isolated mocked interface')
    monkeypatch.setattr(adapter,'build_intraday_input',lambda *a,**k:deepcopy(payload))
    monkeypatch.setattr(adapter.ResearchFeatureStore,'load_feature',lambda *a,**k:deepcopy(snapshot))
    monkeypatch.setattr(adapter.ResearchCalendarStore,'sessions_as_of',lambda *a,**k:dict(status='available',
        sessions=data['sessions'],sources=[dict(available_at=_utc(data['label_as_of']))]))
    rows=[PriceObservation('TWSE','2330','D','TWSE_MI_INDEX_ALLBUT0999',datetime.combine(b.trade_date,time(9),TAIPEI),
        datetime.combine(b.trade_date,time(13,30),TAIPEI),b.available_at,b.available_at,'v1',b.open,b.high,b.low,b.close,b.volume_shares)
        for b in data['stock_bars']]
    monkeypatch.setattr(adapter.ResearchPriceStore,'as_of',lambda *a,**k:rows)
    class Actions:
        def __init__(self,path):self.path=path
        def actions_as_of(self,**kwargs):return deepcopy(data['action_state'])
    class Evidence:
        def __init__(self,path):self.path=path
        def as_of(self,**kwargs):return [SimpleNamespace(trade_date=b.trade_date,tradable=True,
            limit_down=b.limit_down,limit_up=b.limit_up,available_at=b.available_at,
            payload=lambda:dict(isolated_mock_interface=True)) for b in data['stock_bars']]
    monkeypatch.setattr(adapter,'action_store_type',lambda source:Actions)
    monkeypatch.setattr(adapter,'evidence_store_type',lambda source:Evidence)
    def run():return adapter.assemble_intraday_cash_inputs(tmp_path,signal_at=signal,horizon=3,
        as_of=data['label_as_of'],profile=data['profile'],entry_receipt=data['entry_receipt'],exit_receipt=data['exit_receipt'])
    result=run()
    assert result['missing']==[] and result['status']=='ready_research_label'
    assert result['label']['net_total_return']==build_intraday_absolute_cash_label(**data)['net_total_return']
    snapshot['created_at']=_utc(signal+timedelta(minutes=6))
    blocked=run()
    assert blocked['label'] is None and 'snapshot_not_prospectively_created_within_signal_window' in blocked['missing']
    snapshot['features']=dict(payload,features={'naked':1})
    with pytest.raises(ValueError,match='provenance'):run()
