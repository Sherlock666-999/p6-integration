"""Frozen 2330 3/5-session research entry policy and matched-cohort estimators.

Limit orders are price-penetration scenarios, not fills. The comparison of
daily-only, minute-only and fused models uses identical intraday targets.
Historical availability is reconstructed and the exposed holdout is not blind.
"""
from datetime import timedelta
from decimal import Decimal
from dataclasses import replace
import math,random
from statistics import mean,pstdev

from market.services.daily_forecast_research import _sigmoid,_solve_linear,FEATURE_NAMES as DAILY_NAMES
from market.services.research_intraday_inputs import FEATURE_NAMES as MINUTE_NAMES
from market.services.research_historical_minute_bootstrap import PROFILE,CLOCKS
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick,compute_roundtrip_net_return

SCHEMA='2330-entry-policy-research-v1'
SLOTS=('next_session',)+tuple(t.strftime('%H:%M') for t in CLOCKS)
FAMILY={'daily':tuple('daily_'+name for name in DAILY_NAMES),
        'minute':tuple('minute_'+name for name in MINUTE_NAMES)}
FAMILY['fused']=FAMILY['daily']+FAMILY['minute']
DISCOUNTS=(0,25,50,100)
PENALTY=.5
MIN_DATES=30
MIN_FILLS=10
DRAWS=300
BLOCK=10
EMBARGO=5
BUY_PROFILE=replace(PROFILE,version='entry-limit-buy-zero-slip-v1',slippage_bps=Decimal(0))


def legal_limit(reference,bps):
    if (not isinstance(reference,Decimal) or not reference.is_finite()
            or not 0<reference<=Decimal('1000000') or reference%ordinary_stock_tick(reference)
            or type(bps) is not int or bps not in DISCOUNTS):
        raise ValueError('Explicit legal price and fixed discount required')
    raw=reference*(Decimal(1)-Decimal(bps)/Decimal(10000))
    tick=ordinary_stock_tick(raw)
    value=(raw//tick)*tick
    if value<=0 or value%ordinary_stock_tick(value):
        raise ValueError('Invalid candidate tick')
    return value


def partition(count,horizon):
    """Split on the entry session, not on each correlated clock observation."""
    if type(horizon) is not int or horizon not in (3,5):
        raise ValueError('Only 3/5 sessions are reviewed')
    candidates=list(range(21,count-horizon+1))
    cut=len(candidates)*3//4
    if not 0<cut<len(candidates):
        return [],[]
    first=candidates[cut]
    return [i for i in candidates[:cut] if i+horizon-1<first-EMBARGO],candidates[cut:]


def window_bars(bars,start,end):
    """Require every scheduled minute in the entry window, no assumed missing=zero."""
    expected=[]
    cursor=start
    while cursor<end:
        expected.append(cursor)
        cursor+=timedelta(minutes=1)
    selected=[b for b in bars if start<=b.started_at<end]
    if [b.started_at for b in selected]!=expected:
        return None
    return selected


def limit_outcomes(*,reference,bars,start,end,terminal,holding_low,entry_date,exit_date,
                   buy_profile=BUY_PROFILE,sell_profile=PROFILE):
    """Strict penetration and a positive-volume minute; use limit as worst buy price.

    No order book, queue, constraints or actual fill is claimed. The whole
    holding-period official daily low is a conservative downside proxy,
    including prices before the assumed fill. Missing entry minutes are unknown.
    """
    if holding_low is None or terminal is None:
        return None
    selected=window_bars(bars,start,end)
    if selected is None:
        return None
    result={}
    for discount in DISCOUNTS:
        limit=legal_limit(reference,discount)
        filled=any(b.volume_lots>0 and b.low<limit for b in selected)
        net=Decimal(0);risk=Decimal(0)
        if filled:
            net=compute_roundtrip_net_return(limit,terminal,1000,
                entry_date=entry_date,exit_date=exit_date,unit='board',
                buy_profile=buy_profile,sell_profile=sell_profile)['net_return']
            risk=max(Decimal(0),Decimal(1)-holding_low/limit)
        result[str(discount)]=dict(limit=str(limit),assumed_fill=filled,net=float(net),risk=float(risk))
    return result


def _vector(features,names):
    if any(name not in features for name in names):
        raise ValueError('Incomplete matched feature vector')
    out=[]
    for name in names:
        value=features[name]
        if isinstance(value,bool):
            raise ValueError('Boolean feature not supported')
        value=float(value)
        if not math.isfinite(value):
            raise ValueError('Nonfinite feature')
        out.append(value)
    return out


def _design(rows,names,means,scales):
    return [(1.,)+tuple((v-means[i])/scales[i] for i,v in enumerate(_vector(r['features'],names)))
            for r in rows]


def _dot(w,x):
    return sum(a*b for a,b in zip(w,x))


def fit_estimator(train,names):
    names=tuple(names)
    if names not in FAMILY.values() or len(train)<MIN_DATES or len({r['win'] for r in train})!=2:
        raise ValueError('Matched chronological training requires both classes')
    vectors=[_vector(r['features'],names) for r in train]
    means=[mean(v[i] for v in vectors) for i in range(len(names))]
    scales=[max(pstdev(v[i] for v in vectors),1e-12) for i in range(len(names))]
    scales=[1. if s<=1e-12 else s for s in scales]
    matrix=_design(train,names,means,scales)
    n=len(names)+1
    labels=[r['win'] for r in train];targets=[r['net'] for r in train]
    w=[math.log((sum(labels)+.5)/(len(labels)-sum(labels)+.5))]+[0.]*(n-1)
    for _ in range(35):
        gradient=[0.]*n;hessian=[[0.]*n for _ in range(n)]
        for x,y in zip(matrix,labels):
            p=_sigmoid(_dot(w,x));weight=p*(1-p)
            for i in range(n):
                gradient[i]+=(y-p)*x[i]
                for j in range(n):
                    hessian[i][j]+=weight*x[i]*x[j]
        for i in range(1,n):
            gradient[i]-=.5*w[i];hessian[i][i]+=.5
        delta=_solve_linear(hessian,gradient)
        if delta is None:raise ValueError('Logistic system unavailable')
        delta=[min(3.,max(-3.,d)) for d in delta]
        w=[a+b for a,b in zip(w,delta)]
        if max(map(abs,delta))<1e-7:break
    gram=[[0.]*n for _ in range(n)];cross=[0.]*n
    for x,y in zip(matrix,targets):
        for i in range(n):
            cross[i]+=x[i]*y
            for j in range(n):
                gram[i][j]+=x[i]*x[j]
    for i in range(1,n):gram[i][i]+=1.
    ridge=_solve_linear(gram,cross)
    if ridge is None or any(not math.isfinite(v) for v in [*w,*ridge]):
        raise ValueError('Nonfinite estimator')
    return dict(names=list(names),means=means,scales=scales,logistic=w,ridge=ridge,
        baseline_probability=mean(labels),baseline_return=mean(targets))


def predict(model,features):
    names=tuple(model['names'])
    if names not in FAMILY.values() or len(model['means'])!=len(names) or len(model['scales'])!=len(names):
        raise ValueError('Unknown model feature contract')
    for key in ('logistic','ridge'):
        if len(model[key])!=len(names)+1 or any(type(v) not in (int,float) or not math.isfinite(v) for v in model[key]):
            raise ValueError('Invalid coefficient vector')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in model['means']+model['scales']) or any(v<=0 for v in model['scales']):
        raise ValueError('Invalid scaler')
    x=_design([{'features':features}],names,model['means'],model['scales'])[0]
    p=_sigmoid(_dot(model['logistic'],x));net=_dot(model['ridge'],x)
    if not math.isfinite(net):raise ValueError('Invalid return estimate')
    return dict(raw_probability=p,net_return_score=net,probability_calibrated=False)


def metrics(model,test):
    if not test:raise ValueError('Empty holdout')
    estimates=[predict(model,r['features']) for r in test]
    p=[s['raw_probability'] for s in estimates];y=[r['win'] for r in test]
    net=[s['net_return_score'] for s in estimates];actual=[r['net'] for r in test]
    def brier(probs):return mean((a-b)**2 for a,b in zip(probs,y))
    def loss(probs):return -mean(b*math.log(max(a,1e-12))+(1-b)*math.log(max(1-a,1e-12)) for a,b in zip(probs,y))
    def rmse(predicted):return math.sqrt(mean((a-b)**2 for a,b in zip(predicted,actual)))
    prior=[model['baseline_probability']]*len(test);base=[model['baseline_return']]*len(test)
    return dict(rows=len(test),dates=len({r['entry_date'] for r in test}),
        brier=brier(p),baseline_brier=brier(prior),logloss=loss(p),baseline_logloss=loss(prior),
        rmse=rmse(net),baseline_rmse=rmse(base),accuracy=mean(int((a>=.5)==bool(b)) for a,b in zip(p,y)))


def regime(features,slot):
    key='daily_return_5d' if slot=='next_session' else 'minute_day_return'
    return 'up' if float(features[key])>=0 else 'down'


def candidate_stats(rows,discount):
    # Separate slot cohorts guarantee at most one sample for a trading date.
    rows=sorted(rows,key=lambda r:r['entry_date'])
    if len({r['entry_date'] for r in rows})!=len(rows):
        raise ValueError('One sample per candidate/slot/date required')
    complete=[r['limits'][str(discount)] for r in rows if r['limits'] is not None]
    fills=[r for r in complete if r['assumed_fill']]
    values=[r['net']-PENALTY*r['risk'] for r in complete]
    n=len(values)
    # Do not impute unknown windows. Require at least 95% observed coverage,
    # retain the missing count and test all policies on the same complete cohort.
    eligible_sample=(n>=MIN_DATES and n*100>=95*len(rows) and len(fills)>=MIN_FILLS)
    lower=upper=None
    if eligible_sample:
        rng=random.Random(20261125);draws=[]
        for _ in range(DRAWS):
            indices=[]
            while len(indices)<n:
                start=rng.randrange(n-BLOCK+1);indices.extend(range(start,start+BLOCK))
            draws.append(mean(values[i] for i in indices[:n]))
        draws.sort();lower=draws[int(.025*(DRAWS-1))];upper=draws[int(.975*(DRAWS-1))]
    return dict(signals=len(rows),complete_signals=n,unknown_signals=len(rows)-n,assumed_fills=len(fills),
        assumed_fill_frequency=len(fills)/n if n else None,
        positive_if_assumed_filled=mean(int(r['net']>0) for r in fills) if fills else None,
        mean_net_if_assumed_filled=mean(r['net'] for r in fills) if fills else None,
        mean_net_per_signal=mean(r['net'] for r in complete) if n else None,
        mean_downside_per_signal=mean(r['risk'] for r in complete) if n else None,
        utility_mean=mean(values) if n else None,utility_interval=[lower,upper],
        adequate=eligible_sample,eligible=bool(eligible_sample and lower>0))


def fit_policy(rows,slot):
    if slot not in SLOTS:raise ValueError('Unknown entry slot')
    groups={'all':rows}
    for state in ('up','down'):
        groups[state]=[r for r in rows if regime(r['features'],slot)==state]
    return {state:{str(d):candidate_stats(group,d) for d in DISCOUNTS} for state,group in groups.items()}


def choose_price(policy,features,slot,reference):
    if slot not in SLOTS:raise ValueError('Unknown entry slot')
    group=regime(features,slot);statistics=policy[group]
    if any(not row['adequate'] for row in statistics.values()):
        group='all';statistics=policy[group]
    eligible=[(int(d),v) for d,v in statistics.items() if v['eligible']]
    eligible.sort(key=lambda item:(-item[1]['utility_interval'][0],-item[1]['utility_mean'],item[0]))
    ranked=[dict(discount_bps=d,limit_price=str(legal_limit(reference,d)),statistics=statistics[str(d)]) for d in DISCOUNTS]
    chosen=eligible[0][0] if eligible else None
    return dict(status='research_candidate' if chosen is not None else 'wait',
        candidate_price=str(legal_limit(reference,chosen)) if chosen is not None else None,
        discount_bps=chosen,regime=group,candidates=ranked,
        broker_fill_probability=None,broker_fills_verified=False,tradability_verified=False,
        research_only=True,servable=False)


def evaluate_policy(policy,test,slot):
    decisions=[];unknown=0
    for r in test:
        choice=choose_price(policy,r['features'],slot,Decimal(r['reference']))
        d=choice['discount_bps']
        if r['limits'] is None:
            unknown+=1
            continue
        outcome=r['limits'][str(d)] if d is not None else dict(net=0.,risk=0.,assumed_fill=False)
        decisions.append((d,outcome))
    n=len(decisions)
    chosen=[v for d,v in decisions if d is not None]
    return dict(signals=len(test),complete_signals=n,unknown_signals=unknown,selected=len(chosen),
        assumed_fills=sum(v['assumed_fill'] for v in chosen),
        mean_net_per_complete_signal=mean(v['net'] for _,v in decisions) if n else None,
        mean_utility_per_complete_signal=mean(v['net']-PENALTY*v['risk'] for _,v in decisions) if n else None,
        wait_baseline=0.,fixed_50bps_mean_net=mean(r['limits']['50']['net'] for r in test if r['limits'] is not None) if n else None)


def fit_research(train,test):
    """Fit frozen price policies and a fair same-target daily/minute/fused comparison."""
    daily_train=[r for r in train if r['slot']=='next_session']
    daily_test=[r for r in test if r['slot']=='next_session']
    intraday_train=[r for r in train if r['slot']!='next_session']
    intraday_test=[r for r in test if r['slot']!='next_session']
    for tr,te in ((daily_train,daily_test),(intraday_train,intraday_test)):
        if len({r['entry_date'] for r in tr})<MIN_DATES or len({r['entry_date'] for r in te})<10:
            raise ValueError('Insufficient common signal dates')
    if max(r['exit_date'] for r in train)>=min(r['entry_date'] for r in test):
        raise ValueError('Training outcome overlaps holdout')
    next_model=fit_estimator(daily_train,FAMILY['daily'])
    estimators={key:fit_estimator(intraday_train,names) for key,names in FAMILY.items()}
    policies={slot:fit_policy([r for r in train if r['slot']==slot],slot) for slot in SLOTS}
    return dict(next_session_model=next_model,intraday_models=estimators,policies=policies,
        holdout=dict(next_session=metrics(next_model,daily_test),
            matched_intraday={key:metrics(model,intraday_test) for key,model in estimators.items()},
            price_policy={slot:evaluate_policy(policies[slot],[r for r in test if r['slot']==slot],slot) for slot in SLOTS}))
