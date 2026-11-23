from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D, localcontext

import pytest

from market.services.research_corporate_actions import CorporateAction
from market.services.research_price_store import _utc
from market.services.research_short_labels import LABEL_VERSION, build_short_return_label
from market.services.research_total_return import ReturnBar, TotalReturnBenchmark, TAIPEI
from market.services.trading_costs import CostProfile


def inputs(horizon=3):
    # Isolated calendar only: Friday signal, weekend excluded, next open Monday.
    sessions=[date(2026,11,13),date(2026,11,16),date(2026,11,17),
              date(2026,11,18),date(2026,11,19),date(2026,11,20)]
    seen=datetime(2026,11,20,16,tzinfo=TAIPEI)
    bars=[ReturnBar('TWSE','2330',day,D('100'),D('102'),D('98'),D('101'),100000,
        datetime.combine(day,time(15),TAIPEI),'isolated-source','v1',tradable=True,
        limit_down=D('90'),limit_up=D('110')) for day in sessions[1:]]
    benchmark=[TotalReturnBenchmark(day,D('100'),D('100'),datetime.combine(day,time(15),TAIPEI),
        'isolated-tr-index','v1') for day in sessions[1:]]
    state=dict(exchange='TWSE',symbol='2330',source='isolated-actions',coverage_status='complete',
        starts_on=sessions[1],ends_on=sessions[-1],coverage_available_at=_utc(seen),coverage_sha256='a'*64,
        coverage_revision='v1',actions=[])
    profile=CostProfile('isolated-cost',date(2025,1,1),date(2026,12,31),D('.001425'),D('10'),
        D('20'),D('.003'),D('0'),'isolated test assumptions')
    return dict(exchange='TWSE',symbol='2330',sessions=sessions,signal_date=sessions[0],
        horizon_sessions=horizon,stock_bars=bars,benchmark_bars=benchmark,action_state=state,
        profile=profile,label_as_of=seen)


@pytest.mark.parametrize('horizon',[3,5])
def test_exact_cash_costs_and_adverse_path_are_distinct_from_estimated_returns(horizon):
    data=inputs(horizon)
    result=build_short_return_label(**data)
    assert result['status']=='ready_research_label'
    assert result['label_version']==LABEL_VERSION
    assert result['entry_date']=='2026-11-16'
    assert result['exit_date']==data['sessions'][horizon].isoformat()
    # Independent arithmetic: 100000+143 paid; 101000-144-303=100553 received.
    with localcontext() as context:
        context.prec=34
        assert D(result['net_total_return'])==D('410')/D('100143')
        assert D(result['max_adverse_wealth_bound'])==-D('2143')/D('100143')
    assert result['execution_status']=='opening_and_closing_board_prices_assumed_not_broker_fills'
    assert result['research_only'] is True and result['servable'] is False


@pytest.mark.parametrize('horizon',[True,False,0,1,4,126,'3',3.0])
def test_only_explicit_short_horizons_are_accepted(horizon):
    with pytest.raises(ValueError,match='3/5'):
        build_short_return_label(**dict(inputs(),horizon_sessions=horizon))


@pytest.mark.parametrize('problem,reason',[
    ('immature','not_matured_at_cutoff'),('missing_price','missing_price_path'),
    ('missing_actions','corporate_action_coverage_missing'),('missing_benchmark','benchmark_missing'),
    ('unavailable_price','price_path_not_available'),('locked','locked_limit'),
    ('no_liquidity','zero_volume'),('unknown_limits','limits_unknown')])
def test_missing_or_unexecutable_data_is_not_a_loss_zero_or_win(problem,reason):
    data=inputs(); bars=list(data['stock_bars'])
    if problem=='immature': data['label_as_of']=datetime(2026,11,18,12,tzinfo=TAIPEI)
    elif problem=='missing_price': del bars[1]
    elif problem=='missing_actions': data['action_state']={**data['action_state'],'coverage_status':'missing'}
    elif problem=='missing_benchmark': data['benchmark_bars']=[]
    elif problem=='unavailable_price': bars[0]=replace(bars[0],available_at=data['label_as_of']+timedelta(days=1))
    elif problem=='locked': bars[0]=replace(bars[0],open=D('90'),close=D('90'),low=D('90'),high=D('90'))
    elif problem=='no_liquidity': bars[1]=replace(bars[1],volume_shares=0)
    elif problem=='unknown_limits': bars[0]=replace(bars[0],limit_down=None,limit_up=None)
    result=build_short_return_label(**dict(data,stock_bars=bars))
    assert result['status']=='blocked_data' and reason in result['missing_reason']
    assert result['net_total_return'] is None


def test_cash_distribution_not_double_counted_and_versions_trace_inputs():
    data=inputs()
    seen=data['label_as_of']; ex=data['sessions'][2]
    action=CorporateAction('TWSE','2330','isolated-actions','dividend',ex,'cash_dividend',D('1'),D('4'),
        datetime(2026,11,13,16,tzinfo=TAIPEI),seen,seen,'v1')
    bars=[replace(bar,open=D('96'),close=D('97'),high=D('98'),low=D('94')) if bar.trade_date>=ex else bar
          for bar in data['stock_bars']]
    state={**data['action_state'],'actions':[action]}
    result=build_short_return_label(**dict(data,stock_bars=bars,action_state=state))
    # 97000 - 138 - 291 + 4000 = 100571; original cost 100143.
    with localcontext() as context:
        context.prec=34
        assert D(result['net_total_return'])==D('428')/D('100143')
    assert D(result['cash_entitlements'])==4000
    assert result['input_sha256']!=build_short_return_label(**data)['input_sha256']


def test_no_provider_splicing_or_adjusted_prices():
    data=inputs(); bars=list(data['stock_bars'])
    bars[1]=replace(bars[1],source='another-source')
    with pytest.raises(ValueError,match='splice'):
        build_short_return_label(**dict(data,stock_bars=bars))
    bars[1]=replace(data['stock_bars'][1],price_basis='adjusted')
    with pytest.raises(ValueError,match='adjusted'):
        build_short_return_label(**dict(data,stock_bars=bars))
