"""Fixed adaptive recipe, chronological gating and price-only scenario tests."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from market.services import research_2330_adaptive_price as adaptive
from market.services import research_2330_entry_policy as old
from market.services.intraday_entry_model import MinuteBar
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI


def test_legal_adaptive_discount_and_bound():
    features={'daily_volatility_20d':.02}
    assert adaptive.candidate_price(Decimal(1000),features,'fixed_25')==Decimal(997)
    assert adaptive.candidate_price(Decimal(1000),features,'vol_050')==Decimal(990)
    assert adaptive.candidate_price(Decimal(1500),{'daily_volatility_20d':.5},'vol_150')==Decimal(1455)
    with pytest.raises(ValueError):
        adaptive.candidate_price(Decimal(1500),{'daily_volatility_20d':-.1},'vol_050')


def test_risk_starts_at_assumed_fill_and_unknown_window_stays_unknown():
    day=date(2026,10,1);last=day+timedelta(days=2)
    start=datetime.combine(day,time(9),TAIPEI)
    signal=datetime.combine(day,time(10,30),TAIPEI)
    bars=[]
    for offset in [*range(265),270]:
        low=Decimal(900 if offset==10 else 995 if offset==91 else 1000)
        bars.append(MinuteBar(start+timedelta(minutes=offset),Decimal(1000),Decimal(1005),
                              low,Decimal(1000),10))
    closing=MinuteBar(datetime.combine(last,time(13,30),TAIPEI),
                       Decimal(1050),Decimal(1050),Decimal(1050),Decimal(1050),10)
    holding=[day,day+timedelta(days=1),last]
    daily={day:SimpleNamespace(low=Decimal(900)),
           holding[1]:SimpleNamespace(low=Decimal(1000)),last:SimpleNamespace(low=Decimal(1000))}
    features=dict.fromkeys(old.FAMILY['fused'],0.)
    features['daily_volatility_20d']=.02
    row=dict(slot='10:30',signal_at=_utc(signal),reference='1000',features=features,
        limits=old.limit_outcomes(reference=Decimal(1000),bars=bars,
            start=signal+timedelta(minutes=1),end=signal+timedelta(minutes=31),
            terminal=Decimal(1050),holding_low=Decimal(900),entry_date=day,exit_date=last))
    result=adaptive.outcomes(row,daily,{day:bars,last:[closing]},holding)
    assert row['limits']['0']['risk']==.1 and result['fixed_0']['risk']==.005
    assert result['fixed_0']['net']==row['limits']['0']['net']
    assert result['fixed_50']['assumed_fill'] is False # strict penetration, not touch
    assert result['fixed_0']['whole_day_risk_fallback'] is False
    # Gap after the order window is conservative full-day fallback, not
    # fabricated post-fill evidence. Missing entry window is unknown.
    later_gap=[b for b in bars if b.started_at!=start+timedelta(minutes=180)]
    fallback=adaptive.outcomes(row,daily,{day:later_gap,last:[closing]},holding)
    assert fallback['fixed_0']['risk']==.1 and fallback['fixed_0']['whole_day_risk_fallback']
    entry_gap=[b for b in bars if b.started_at!=start+timedelta(minutes=95)]
    assert adaptive.outcomes(row,daily,{day:entry_gap,last:[closing]},holding) is None


def examples(count=160,negative=False,shift=False):
    days=[date(2025,1,1)+timedelta(days=i) for i in range(count+5)]
    index={d.isoformat():i for i,d in enumerate(days)}
    rows=[]
    for i,d in enumerate(days[:count]):
        f=dict.fromkeys(old.FAMILY['fused'],0.)
        f['daily_volatility_20d']=.02
        f['daily_return_5d']=((i%9)-4)/100
        net=-.03 if negative or shift and i>=count//2 else .04
        candidates={action:dict(limit=str(adaptive.candidate_price(Decimal(1000),f,action)),
            assumed_fill=True,net=net if action=='vol_050' else net-.01,
            risk=.002,whole_day_risk_fallback=False) for action in adaptive.ACTIONS}
        rows.append(dict(slot='next_session',entry_date=d.isoformat(),
            exit_date=days[i+4].isoformat(),reference='1000',features=f,adaptive_limits=candidates))
    return rows,index


def test_positive_purged_validation_enables_policy_and_preserves_comparison(monkeypatch):
    monkeypatch.setattr(adaptive,'DRAWS',40)
    rows,index=examples()
    fitted=adaptive.fit_validated(rows,'next_session',index)
    assert fitted['enabled'],fitted['reasons']
    for fold in fitted['folds']:
        assert index[fold['last_training_exit']]<index[fold['first_validation_date']]-old.EMBARGO
    choice=adaptive.choose(fitted,rows[0]['features'],'next_session',Decimal(1000))
    assert choice['action']=='vol_050' and choice['candidate_price']=='990'
    assert choice['broker_fill_probability'] is None and choice['servable'] is False
    report=adaptive.evaluate(fitted,rows[-20:],'next_session')
    assert report['gated']['assumed_fills']==20
    assert report['gated']['net_per_signal']>report['fixed_50bps']['net_per_signal']
    assert report['wait']['net_per_signal']==0.


@pytest.mark.parametrize('kwargs',[dict(negative=True),dict(shift=True)])
def test_no_positive_validation_never_forces_trade(kwargs,monkeypatch):
    monkeypatch.setattr(adaptive,'DRAWS',40)
    rows,index=examples(**kwargs)
    fitted=adaptive.fit_validated(rows,'next_session',index)
    assert not fitted['enabled']
    choice=adaptive.choose(fitted,rows[0]['features'],'next_session',Decimal(1000))
    assert choice['status']=='wait' and choice['candidate_price'] is None
    assert choice['validation_reasons']


def test_missing_coverage_blocks_fitting_and_unknowns_stay_unknown():
    rows,index=examples()
    for r in rows[::10]:r['adaptive_limits']=None
    fit=adaptive.fit_slot(rows,'next_session')
    assert all(not v['eligible'] for v in fit['candidates'].values())
    artifact=adaptive.fit_validated(rows,'next_session',index)
    assert not artifact['enabled']
    report=adaptive.evaluate(artifact,rows,'next_session')
    assert report['gated']['unknown_signals']==16
    assert report['gated']['complete_signals']==144
    assert report['gated']['assumed_fills']==0
