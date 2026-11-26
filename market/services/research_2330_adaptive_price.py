"""Predeclared adaptive limit-price challenger, isolated from the v1 recipe.

Fit only on matured training labels; validate the whole selection rule on
chronological blocks within training before enabling a slot. The exposed
holdout is evaluation only. No broker fill or optimal execution is asserted.
"""
from dataclasses import replace
from datetime import datetime,time,timedelta
from decimal import Decimal
import math,random
from statistics import mean,pstdev

from market.services import research_2330_entry_policy as old
from market.services.daily_forecast_research import _solve_linear
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick,compute_roundtrip_net_return

SCHEMA='2330-adaptive-price-policy-v2'
ACTIONS=('fixed_0','fixed_25','fixed_50','fixed_100','vol_025','vol_050','vol_100','vol_150')
MULTIPLIERS={'vol_025':Decimal('.25'),'vol_050':Decimal('.5'),
             'vol_100':Decimal('1'),'vol_150':Decimal('1.5')}
DAILY_NAMES=('daily_return_5d','daily_return_20d','daily_volatility_20d',
             'daily_sma20_gap','daily_volume_ratio','daily_volume_missing')
MINUTE_NAMES=DAILY_NAMES+('minute_day_return','minute_short_trend','minute_volume_ratio',
                          'minute_ohlc_vwap_proxy_gap','minute_breakdown')
RIDGE=20.
CLIP=4.
MAX_DISCOUNT_BPS=300
MIN_DATES=30
MIN_FILLS=10
MIN_COVERAGE=.95
BLOCK=10
DRAWS=1000
# Eight fixed slot/horizon gates, one-sided familywise .05 threshold. The
# moving-block bootstrap is an approximate uncertainty diagnostic, not a
# guarantee, especially with regime shifts and overlapping holding periods.
TAIL=.05/8
FOLDS=3


def names(slot):
    if slot not in old.SLOTS:raise ValueError('Unknown price slot')
    return DAILY_NAMES if slot=='next_session' else MINUTE_NAMES


def vector(features,slot):
    out=[]
    for key in names(slot):
        value=features[key]
        if isinstance(value,bool) or not math.isfinite(float(value)):
            raise ValueError('Invalid adaptive feature')
        out.append(float(value))
    if float(features['daily_volatility_20d'])<0:
        raise ValueError('Negative daily volatility')
    return out


def candidate_price(reference,features,action):
    if action not in ACTIONS:raise ValueError('Unknown predeclared candidate')
    if action.startswith('fixed_'):
        return old.legal_limit(reference,int(action[6:]))
    old.legal_limit(reference,0)
    volatility=Decimal(str(features['daily_volatility_20d']))
    if not volatility.is_finite() or volatility<0:raise ValueError('Invalid volatility')
    discount=min(Decimal(MAX_DISCOUNT_BPS)/10000,volatility*MULTIPLIERS[action])
    raw=reference*(1-discount)
    tick=ordinary_stock_tick(raw)
    result=(raw//tick)*tick
    if result<=0 or result%ordinary_stock_tick(result):
        raise ValueError('Invalid adaptive legal price')
    return result


def entry_window(row,day):
    if row['slot']=='next_session':
        return datetime.combine(day,time(9),TAIPEI),datetime.combine(day,time(13,25),TAIPEI)
    signal=datetime.fromisoformat(row['signal_at'])
    start=signal+timedelta(minutes=1)
    return start,start+timedelta(minutes=30)


def outcomes(row,daily,minutes,holding_days):
    """Identical entry window / sell close / costs, more specific risk proxy.

    A missing entry minute remains unknown for every action. After strict
    penetration use fill-bar and later lows, never earlier lows unless there
    is incomplete post-fill coverage, then fall back to the full official day
    low conservatively. Include the close auction and all subsequent day lows.
    """
    day,last=holding_days[0],holding_days[-1]
    start,end=entry_window(row,day);bars=minutes[day]
    selected=old.window_bars(bars,start,end)
    if selected is None:return None
    terminal=next((b.close for b in minutes[last] if
        b.started_at.astimezone(TAIPEI).time()==time(13,30) and b.volume_lots>0),None)
    if terminal is None:return None
    vector(row['features'],row['slot'])
    reference=Decimal(row['reference'])
    result={}
    for action in ACTIONS:
        limit=candidate_price(reference,row['features'],action)
        filled=next((b for b in selected if b.volume_lots>0 and b.low<limit),None)
        net=0.;risk=0.;fallback=False
        if filled is not None:
            net=float(compute_roundtrip_net_return(limit,terminal,1000,
                entry_date=day,exit_date=last,unit='board',
                buy_profile=old.BUY_PROFILE,sell_profile=old.PROFILE)['net_return'])
            stop=datetime.combine(day,time(13,25),TAIPEI)
            post=old.window_bars(bars,filled.started_at,stop)
            auction=next((b for b in bars if b.started_at.astimezone(TAIPEI).time()==time(13,30)
                          and b.volume_lots>0),None)
            fallback=post is None or auction is None
            low=daily[day].low if fallback else min([b.low for b in post if b.volume_lots>0]+[auction.low])
            low=min([low]+[daily[d].low for d in holding_days[1:]])
            risk=float(max(Decimal(0),1-low/limit))
        result[action]=dict(limit=str(limit),assumed_fill=filled is not None,net=net,risk=risk,
                            whole_day_risk_fallback=fallback)
    # Every fixed fill/return must match the v1 evidence. Only risk changes.
    if row['limits'] is None:raise ValueError('Entry window vintage mismatch')
    for bps in old.DISCOUNTS:
        a=result['fixed_'+str(bps)];b=row['limits'][str(bps)]
        if any(a[k]!=b[k] for k in ('limit','assumed_fill','net')):
            raise ValueError('Fixed scenario changed')
    return result


def _design(features,slot,centers,scales):
    return [1.]+[max(-CLIP,min(CLIP,(v-m)/s))
                 for v,m,s in zip(vector(features,slot),centers,scales)]


def _dot(w,x):return sum(a*b for a,b in zip(w,x))


def _utility(outcome):return outcome['net']-old.PENALTY*outcome['risk']


def _ordered(rows,slot):
    ordered=sorted(rows,key=lambda r:r['entry_date'])
    if (any(r['slot']!=slot for r in ordered)
        or len({r['entry_date'] for r in ordered})!=len(ordered)):
        raise ValueError('One chronological row per slot/date')
    return ordered


def fit_slot(rows,slot):
    rows=_ordered(rows,slot)
    complete=[r for r in rows if r['adaptive_limits'] is not None]
    n=len(complete);coverage=n/len(rows) if rows else 0.
    report=dict(slot=slot,names=list(names(slot)),signals=len(rows),complete_signals=n,
                coverage=coverage,means=[],scales=[],candidates={})
    if n<MIN_DATES or coverage<MIN_COVERAGE:
        reason='insufficient_complete_dates' if n<MIN_DATES else 'entry_window_coverage_below_95pct'
        for action in ACTIONS:report['candidates'][action]=dict(eligible=False,reason=reason)
        return report
    vectors=[vector(r['features'],slot) for r in complete]
    centers=[mean(v[i] for v in vectors) for i in range(len(names(slot)))]
    scales=[pstdev(v[i] for v in vectors) or 1. for i in range(len(names(slot)))]
    scales=[v if v>1e-12 else 1. for v in scales]
    matrix=[_design(r['features'],slot,centers,scales) for r in complete]
    dim=len(centers)+1;gram=[[0.]*dim for _ in range(dim)]
    for x in matrix:
        for i in range(dim):
            for j in range(dim):gram[i][j]+=x[i]*x[j]
    for i in range(1,dim):gram[i][i]+=RIDGE
    for action in ACTIONS:
        observations=[r['adaptive_limits'][action] for r in complete]
        fills=sum(o['assumed_fill'] for o in observations)
        info=dict(eligible=fills>=MIN_FILLS,assumed_fills=fills,
            historical_penetration_frequency=fills/n,mean_net_per_signal=mean(o['net'] for o in observations),
            mean_utility_per_signal=mean(_utility(o) for o in observations),
            whole_day_risk_fallbacks=sum(o['whole_day_risk_fallback'] for o in observations))
        if fills<MIN_FILLS:
            info['reason']='insufficient_assumed_fills'
        else:
            for key,targets in (
                ('utility_weights',[_utility(o) for o in observations]),
                ('net_weights',[o['net'] for o in observations]),
                ('penetration_weights',[float(o['assumed_fill']) for o in observations])):
                cross=[sum(x[i]*y for x,y in zip(matrix,targets)) for i in range(dim)]
                weights=_solve_linear(gram,cross)
                if weights is None or any(not math.isfinite(v) for v in weights):
                    raise ValueError('Adaptive ridge fit failed')
                info[key]=weights
        report['candidates'][action]=info
    return dict(report,means=centers,scales=scales)


def ranked_candidates(model,features,reference):
    slot=model['slot'];vector(features,slot)
    if set(model['candidates'])!=set(ACTIONS) or model['names']!=list(names(slot)):
        raise ValueError('Adaptive candidate model mismatch')
    if any(c['eligible'] for c in model['candidates'].values()):
        if (len(model['means'])!=len(names(slot)) or len(model['scales'])!=len(names(slot))
            or any(not math.isfinite(v) for v in model['means']+model['scales'])
            or any(v<=0 for v in model['scales'])):
            raise ValueError('Adaptive scaler mismatch')
        x=_design(features,slot,model['means'],model['scales'])
    items=[]
    for action in ACTIONS:
        c=model['candidates'][action]
        price=candidate_price(reference,features,action)
        item=dict(action=action,limit_price=str(price),eligible=c['eligible'],
                  historical_penetration_frequency=c.get('historical_penetration_frequency'),
                  expected_utility_score=None,expected_net_per_signal_score=None,
                  raw_penetration_score=None,reason=c.get('reason'))
        if c['eligible']:
            for key in ('utility_weights','net_weights','penetration_weights'):
                if len(c[key])!=len(x) or any(not math.isfinite(w) for w in c[key]):
                    raise ValueError('Adaptive coefficient mismatch')
            item.update(expected_utility_score=_dot(c['utility_weights'],x),
                expected_net_per_signal_score=_dot(c['net_weights'],x),
                raw_penetration_score=max(0.,min(1.,_dot(c['penetration_weights'],x))))
        items.append(item)
    # Multiple recipe names can land on the same tick. Preserve diagnostics but
    # do not treat identical prices as independent opportunities.
    eligible=[item for item in items if item['eligible'] and
              item['expected_utility_score']>0 and item['expected_net_per_signal_score']>0]
    eligible.sort(key=lambda item:(-item['expected_utility_score'],
                                  -item['expected_net_per_signal_score'],ACTIONS.index(item['action'])))
    return items,eligible[0] if eligible else None


def _decision(model,row):
    _,chosen=ranked_candidates(model,row['features'],Decimal(row['reference']))
    return chosen['action'] if chosen else None


def _zero():return dict(net=0.,risk=0.,assumed_fill=False,whole_day_risk_fallback=False)


def _summarize(pairs,*,interval=False):
    # Evaluate on identical complete rows for wait/fixed/learned. Unknown
    # windows remain explicit, including unknown windows when the policy waits.
    complete=[(r,d) for r,d in pairs if r['adaptive_limits'] is not None]
    outcomes=[r['adaptive_limits'][d] if d else _zero() for r,d in complete]
    fills=[o for o in outcomes if o['assumed_fill']]
    utilities=[_utility(o) for o in outcomes]
    n=len(complete);coverage=n/len(pairs) if pairs else 0.
    lower=None
    if interval and n>=MIN_DATES and len(fills)>=MIN_FILLS and coverage>=MIN_COVERAGE:
        rng=random.Random(20261125);draws=[]
        for _ in range(DRAWS):
            indices=[]
            while len(indices)<n:
                start=rng.randrange(n-BLOCK+1)
                indices.extend(range(start,start+BLOCK))
            draws.append(mean(utilities[i] for i in indices[:n]))
        draws.sort();lower=draws[int(TAIL*(DRAWS-1))]
    return dict(signals=len(pairs),complete_signals=n,unknown_signals=len(pairs)-n,
        coverage=coverage,selected=sum(d is not None for _,d in complete),
        selected_unknown=sum(d is not None and r['adaptive_limits'] is None for r,d in pairs),
        assumed_fills=len(fills),positive_if_assumed_filled=mean(o['net']>0 for o in fills) if fills else None,
        net_per_signal=mean(o['net'] for o in outcomes) if n else None,
        utility_per_signal=mean(utilities) if n else None,
        whole_day_risk_fallbacks=sum(o['whole_day_risk_fallback'] for o in fills),
        utility_lower_bound=lower)


def fit_validated(rows,slot,session_index):
    rows=_ordered(rows,slot)
    def index(r,k='entry_date'):return session_index[r[k]]
    # Split the training block in half; predict three consecutive blocks
    # with expanding earlier history and a full horizon plus five-session purge.
    start=len(rows)//2
    bounds=[start+(len(rows)-start)*i//FOLDS for i in range(FOLDS+1)]
    pairs=[];folds=[]
    for left,right in zip(bounds,bounds[1:]):
        validation=rows[left:right]
        if not validation:continue
        first=index(validation[0])
        train=[r for r in rows[:left] if index(r,'exit_date')<first-old.EMBARGO]
        model=fit_slot(train,slot)
        selected=[(r,_decision(model,r)) for r in validation]
        pairs.extend(selected)
        folds.append(dict(training_dates=len(train),validation_dates=len(validation),
            last_training_exit=max((r['exit_date'] for r in train),default=None),
            first_validation_date=validation[0]['entry_date'],**_summarize(selected)))
    report=_summarize(pairs,interval=True)
    reasons=[]
    if report['complete_signals']<MIN_DATES:reasons.append('validation_dates_below_30')
    if report['coverage']<MIN_COVERAGE:reasons.append('validation_coverage_below_95pct')
    if report['assumed_fills']<MIN_FILLS:reasons.append('validation_fills_below_10')
    if report['net_per_signal'] is None or report['net_per_signal']<=0:reasons.append('validation_net_not_positive')
    if report['utility_lower_bound'] is None or report['utility_lower_bound']<=0:
        reasons.append('validation_utility_lower_bound_not_positive')
    if len(folds)!=FOLDS or any(f['utility_per_signal'] is None or f['utility_per_signal']<0 for f in folds):
        reasons.append('validation_fold_instability')
    return dict(schema=SCHEMA,model=fit_slot(rows,slot),enabled=not reasons,
        validation=report,folds=folds,reasons=reasons,
        fixed_50bps_validation=_summarize([(r,'fixed_50') for r,_ in pairs]),
        wait_validation=_summarize([(r,None) for r,_ in pairs]))


def choose(artifact,features,slot,reference):
    if artifact['schema']!=SCHEMA or artifact['model']['slot']!=slot:
        raise ValueError('Adaptive slot artifact mismatch')
    items,best=ranked_candidates(artifact['model'],features,reference)
    enabled=artifact['enabled']
    if type(enabled) is not bool or enabled!=(not artifact['reasons']):
        raise ValueError('Adaptive validation gate mismatch')
    selected=best if enabled else None
    return dict(status='research_candidate' if selected else 'wait',
        strategy=SCHEMA,candidate_price=selected['limit_price'] if selected else None,
        action=selected['action'] if selected else None,
        discount_bps=None,regime='adaptive_features',candidates=items,
        exploratory_best=best,validation_gate_passed=enabled,validation_reasons=artifact['reasons'],
        reason=None if selected else ('validation_gate_not_passed' if not enabled else 'no_positive_current_candidate'),
        broker_fill_probability=None,broker_fills_verified=False,tradability_verified=False,
        research_only=True,servable=False)


def evaluate(artifact,rows,slot):
    rows=_ordered(rows,slot)
    pairs=[];exploratory=[]
    for r in rows:
        choice=choose(artifact,r['features'],slot,Decimal(r['reference']))
        pairs.append((r,choice['action']))
        best=choice['exploratory_best']
        exploratory.append((r,best['action'] if best else None))
    return dict(gated=_summarize(pairs),exploratory_ungated=_summarize(exploratory),
        fixed_50bps=_summarize([(r,'fixed_50') for r in rows]),
        wait=_summarize([(r,None) for r in rows]))
