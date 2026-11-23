"""Isolated connection/chronology regressions, not historical performance evidence."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
import hashlib,json
from dataclasses import replace
import pytest
from django.test import Client,override_settings

from market.services.research_2330_training import chronological_partition,_json_value
from market.services.research_2330_results import historical_experiment,MODEL_ID
from market.services.research_registry import ResearchRegistry
from market.services.research_public_price_reconstruction import reconstruct_public_prices,RULE_URL,review_public_price_rule
from market.services.research_price_store import PriceObservation
from market.services.research_total_return import TAIPEI


def public_inputs():
    days=[];day=date(2022,1,3)
    while len(days)<21:
        if day.weekday()<5:days.append(day)
        day+=timedelta(days=1)
    seen=datetime(2026,11,23,tzinfo=TAIPEI)
    bars=[PriceObservation('TWSE','2330','D','TWSE_MI_INDEX_ALLBUT0999',
        datetime.combine(d,time(9),TAIPEI),datetime.combine(d,time(13,30),TAIPEI),seen,seen,
        str(d),Decimal(100),Decimal(102),Decimal(99),Decimal(101),10000) for d in days]
    rule=dict(version='historical-law-public-trade-price-facts-v1',source_url=RULE_URL,
              conservative_rule_known_from='2021-12-08')
    return bars,dict(expected_sessions=days,signal_at=datetime.combine(days[-1],time(20),TAIPEI),rule=rule)


def test_public_reconstruction_masks_volume_without_rewriting_original_clocks():
    bars,kwargs=public_inputs();before=[b.row() for b in bars]
    result=reconstruct_public_prices(bars,**kwargs)
    assert result['status']=='ready' and result['features']['volume_missing']==1
    assert result['features']['volume_ratio']==0
    assert [b.row() for b in bars]==before
    assert bars[0].first_seen_at.year==2026
    assert result['original_historical_vintage_certified'] is False
    assert result['evidence']['bound_is_exact_publication_timestamp'] is False


@pytest.mark.parametrize('mutation',['future','duplicate','wrong_provider','missing','old_rule'])
def test_public_price_failures_are_not_silently_qualified(mutation):
    bars,kwargs=public_inputs()
    if mutation=='future':bars[-1]=replace(bars[-1],bar_end_at=kwargs['signal_at']+timedelta(minutes=1))
    if mutation=='duplicate':bars.append(bars[0])
    if mutation=='wrong_provider':bars[0]=replace(bars[0],source='FugleHistoricalProvider')
    if mutation=='missing':bars=bars[1:]
    if mutation=='old_rule':kwargs['rule']['conservative_rule_known_from']='2023-01-01'
    if mutation in {'future','duplicate'}:
        with pytest.raises(ValueError):reconstruct_public_prices(bars,**kwargs)
    else:assert reconstruct_public_prices(bars,**kwargs)['status']=='blocked_data'


def test_historical_rule_url_and_current_revision_alone_are_not_proof(tmp_path):
    body='修正日期 民國110年12月07日 公布揭示成交價格及數量 市後由本公司編製日報表'.encode()
    source=tmp_path/'rule.html';source.write_bytes(body)
    receipt=tmp_path/'receipt.json';receipt.write_text(json.dumps(dict(path=str(source),sha256=hashlib.sha256(body).hexdigest(),url=RULE_URL)))
    with pytest.raises(ValueError,match='Historical version label'):review_public_price_rule(receipt)


@pytest.mark.parametrize('horizon',[3,5])
def test_chronology_purges_future_labels_and_has_five_session_embargo(horizon):
    sessions=[];day=date(2022,1,3)
    while day<=date(2026,11,20):
        if day.weekday()<5:sessions.append(day)
        day+=timedelta(days=1)
    rows=[dict(signal_date=d,exit_date=sessions[i+horizon]) for i,d in enumerate(sessions[:-horizon])]
    parts=chronological_partition(rows,sessions,horizon=horizon)
    for left,right in [('training','validation'),('validation','calibration'),('calibration','test')]:
        boundary=parts[right][0]['signal_date'];cutoff=[d for d in sessions if d<boundary][-5]
        assert all(r['exit_date']<cutoff for r in parts[left])
    assert all(r['signal_date'].year<=2024 for r in parts['training'])
    assert all(r['signal_date'].year==2025 for r in parts['calibration'])
    assert all(r['signal_date'].year==2026 for r in parts['test'])
    with pytest.raises(ValueError,match='Duplicate'):chronological_partition(rows+[rows[0]],sessions,horizon=horizon)


def test_ml_serialization_does_not_weaken_cash_serialization():
    from market.services.research_shadow_outcomes import _json_value as cash
    assert _json_value(dict(score=.25,cash=Decimal('2.74982072')))==dict(score=.25,cash='2.74982072')
    with pytest.raises(ValueError):cash(.25)
    with pytest.raises(ValueError):_json_value(float('nan'))


def test_sunday_issuer_share_change_never_changes_holder_cash_or_quantity():
    from market.services.research_corporate_actions import CorporateAction
    from market.services.research_qualification import assess_stock_cash_label
    from market.services.research_total_return import ReturnBar
    from market.services.trading_costs import CostProfile,HISTORICAL_TWSE_TICK_VERSION
    seen=datetime(2026,11,23,tzinfo=TAIPEI)
    days=[date(2024,8,29),date(2024,8,30),date(2024,9,2),date(2024,9,3)]
    profile=CostProfile('isolated',date(2021,1,1),date(2026,11,20),Decimal('.001425'),Decimal(10),Decimal(20),Decimal('.003'),Decimal(0),
                        'isolated cash scenario',tick_rule_version=HISTORICAL_TWSE_TICK_VERSION)
    bars=[ReturnBar('TWSE','2330',d,Decimal(100),Decimal(102),Decimal(98),Decimal(101),100000,seen,'isolated','r1',
                    tradable=True,limit_down=Decimal(90),limit_up=Decimal(110)) for d in days[1:]]
    state=dict(exchange='TWSE',symbol='2330',source='isolated',coverage_status='complete',starts_on=days[1],ends_on=days[-1],
                   coverage_available_at=seen.astimezone(__import__('datetime').timezone.utc).isoformat(timespec='microseconds'),coverage_sha256='a'*64,coverage_revision='r1',actions=[])
    kwargs=dict(exchange='TWSE',symbol='2330',sessions=days,signal_date=days[0],horizon_sessions=3,stock_bars=bars,
                action_state=state,profile=profile,label_as_of=seen)
    before=assess_stock_cash_label(**kwargs)
    state['actions']=[CorporateAction('TWSE','2330','isolated','sunday-rsu',date(2024,9,1),'issuer_share_count_change',
                                      Decimal(1),Decimal(0),None,seen,seen,'revision1')]
    after=assess_stock_cash_label(**kwargs)
    assert before['status']==after['status']=='ready_research_label',(before.get('missing_reason'),after.get('missing_reason'))
    assert before['net_total_return']==after['net_total_return']
    assert after['final_shares']==1000 and Decimal(after['cash_entitlements'])==0
    assert before['input_sha256']!=after['input_sha256']
    with pytest.raises(ValueError):replace(state['actions'][0],share_factor=Decimal('1.001')).row()


def test_retained_results_do_not_create_storage_and_cannot_serve(tmp_path):
    assert historical_experiment(tmp_path,horizon=3)['status']=='pending'
    assert list(tmp_path.iterdir())==[]
    store=ResearchRegistry(tmp_path/'v3-model-registry.sqlite3');store.initialize()
    keys=('version','horizon','generated_at','counts','periods','metrics','target_contract','oos_status',
          'limitations','MODEL_TRAINABLE','BACKTEST_ELIGIBLE','FULLY_VALIDATED','feature_scope')
    report=dict.fromkeys(keys);report.update(predictions=[{'symbol':'2330','historical_signal_at':'2026-01-02'}])
    store.register_report(model_id=MODEL_ID,version='isolated',horizon=3,report=report,manifest={'isolated':True})
    before=(tmp_path/'v3-model-registry.sqlite3').read_bytes()
    result=historical_experiment(tmp_path,horizon=3,limit=1)
    assert result['total_results']==1 and result['servable'] is False
    assert (tmp_path/'v3-model-registry.sqlite3').read_bytes()==before


@pytest.mark.parametrize('query,status',[('',200),('?horizon=5d&limit=1',200),('?limit=0',400),('?horizon=1d',400),('?limit=2&limit=3',400)])
def test_experiment_api_is_readonly_and_bounds_queries(tmp_path,query,status):
    from market.middleware import _requests
    _requests.clear()
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        client=Client()
        assert client.get('/api/v3/experiments/2330/'+query).status_code==status
        assert list(tmp_path.iterdir())==[]
        assert client.get('/api/v3/experiments/2603/').status_code==404
    _requests.clear()
