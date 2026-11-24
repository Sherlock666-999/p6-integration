"""Isolated policy and common-cohort checks, no external data or order."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
import pytest
from market.services import research_2330_entry_policy as policy
from market.services.intraday_entry_model import MinuteBar
from market.services.research_total_return import TAIPEI


def test_tick_floor_and_price_penetration_not_touch():
    assert policy.legal_limit(Decimal(1000),25)==Decimal(997)
    assert policy.legal_limit(Decimal(1500),25)==Decimal(1495)
    with pytest.raises(ValueError):policy.legal_limit(Decimal(1501),25)
    day=date(2026,10,1);start=datetime.combine(day,time(10,31),TAIPEI)
    def bar(i,low):
        return MinuteBar(start+timedelta(minutes=i),Decimal(1500),Decimal(1505),Decimal(low),Decimal(1500),10)
    bars=[bar(0,1500),bar(1,1495)]
    args=dict(reference=Decimal(1500),start=start,end=start+timedelta(minutes=2),
        terminal=Decimal(1550),holding_low=Decimal(1490),entry_date=day,exit_date=day+timedelta(days=2))
    out=policy.limit_outcomes(bars=bars,**args)
    assert out['0']['assumed_fill'] is True
    assert out['25']['assumed_fill'] is False and out['25']['net']==0
    assert policy.limit_outcomes(bars=bars[:1],**args) is None


@pytest.mark.parametrize('horizon',(3,5))
def test_partition_purges_overlapping_labels(horizon):
    tr,te=policy.partition(485,horizon)
    assert max(tr)+horizon-1<min(te)-policy.EMBARGO
    assert len(set(tr)&set(te))==0
    assert max(te)+horizon<=485


def example(index,slot,net=None):
    d=date(2025,1,1)+timedelta(days=index)
    features={name:float((index%9)-4) for name in policy.FAMILY['fused']}
    target=(.02 if index%2 else -.015) if net is None else net
    limits={str(bps):dict(limit='1000',assumed_fill=True,net=.02,risk=.002) for bps in policy.DISCOUNTS}
    return dict(slot=slot,entry_date=d.isoformat(),exit_date=(d+timedelta(days=4)).isoformat(),
                reference='1000',features=features,net=target,win=int(target>0),limits=limits)


def test_matched_family_comparison_and_train_only_fitting(monkeypatch):
    monkeypatch.setattr(policy,'DRAWS',20)
    train=[example(i,s) for i in range(60) for s in policy.SLOTS]
    test=[example(i,s) for i in range(70,85) for s in policy.SLOTS]
    first=policy.fit_research(train,test)
    second=policy.fit_research(train,[dict(row,net=-.25,win=0) for row in test])
    assert first['intraday_models']==second['intraday_models']
    assert first['next_session_model']==second['next_session_model']
    assert first['policies']==second['policies']
    assert {v['rows'] for v in first['holdout']['matched_intraday'].values()}=={45}
    assert first['holdout']['next_session']['rows']==15
    assert first['holdout']!=second['holdout']


def test_unknown_and_wait_not_misreported_as_fill(monkeypatch):
    monkeypatch.setattr(policy,'DRAWS',20)
    rows=[example(i,'next_session') for i in range(40)]
    rows[0]['limits']=None
    stats=policy.candidate_stats(rows,0)
    assert stats['unknown_signals']==1 and stats['assumed_fills']==39
    for row in rows[1:]:
        row['limits']={str(bps):dict(limit='1000',assumed_fill=True,net=-.02,risk=.01) for bps in policy.DISCOUNTS}
    choice=policy.choose_price(policy.fit_policy(rows,'next_session'),rows[1]['features'],'next_session',Decimal(1000))
    assert choice['status']=='wait' and choice['candidate_price'] is None
    assert choice['broker_fill_probability'] is None
    assert choice['servable'] is False
    with pytest.raises(ValueError):policy.candidate_stats([rows[1],rows[1]],0)
