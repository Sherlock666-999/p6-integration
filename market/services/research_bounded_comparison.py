"""One predeclared stronger-penalty comparison; no search or 2026 selection."""
from datetime import date
import math,random
from statistics import mean
from market.services.daily_forecast_research import _standardizer,_fit_logistic,_fit_ridge,_logit,_sigmoid


def fold_membership(records,sessions,*,test_from,test_until):
    test=[r for r in records if test_from<=r['signal_date']<=test_until and r['exit_date']<=test_until]
    if not test:raise ValueError('Empty declared evaluation fold')
    earlier=[d for d in sessions if d<test[0]['signal_date']]
    if len(earlier)<5:raise ValueError('Official embargo sessions unavailable')
    cutoff=earlier[-5]
    train=[r for r in records if date(2022,1,1)<=r['signal_date']<test[0]['signal_date'] and r['exit_date']<cutoff]
    if len(train)<100 or len(test)<20 or len({r['sample'].net_return>0 for r in train})<2:
        raise ValueError('Declared fold has inadequate training/test/class coverage')
    return train,test,cutoff


def _loss(y,p):return -(y*math.log(max(1e-15,p))+(1-y)*math.log(max(1e-15,1-p)))


def metrics(rows):
    positives=[r for r in rows if r['win']];negative=[r for r in rows if not r['win']]
    auc=None if not positives or not negative else sum((a['probability']>b['probability'])+.5*(a['probability']==b['probability']) for a in positives for b in negative)/(len(positives)*len(negative))
    bins=[]
    for i in range(10):
        group=[r for r in rows if min(9,int(r['probability']*10))==i]
        bins.append(dict(bin=i,n=len(group),mean_probability=mean(r['probability'] for r in group) if group else None,
            positive_rate=mean(r['win'] for r in group) if group else None))
    return dict(n=len(rows),positive=len(positives),brier=mean((r['probability']-r['win'])**2 for r in rows),
        logloss=mean(_loss(r['win'],r['probability']) for r in rows),auc=auc,
        ridge_net_return_mae=mean(abs(r['expected_return']-r['net_return']) for r in rows),
        ridge_net_return_rmse=math.sqrt(mean((r['expected_return']-r['net_return'])**2 for r in rows)),
        risk_mae=mean(abs(r['expected_risk']-r['risk']) for r in rows),reliability_bins=bins,
        conditional_label_mean_net_return=mean(r['net_return'] for r in rows),
        inference_coverage=1,recommendation_trade_coverage=0,no_recommendation_rate=1,
        strategy_win_rate=None,strategy_max_drawdown=None)


def compare_fold(train,test,*,logistic_penalty,ridge_penalty):
    training=[r['sample'] for r in train];means,scales=_standardizer(training)
    models=dict(logistic=_fit_logistic(training,means,scales,penalty=logistic_penalty),
        ridge=_fit_ridge(training,means,scales,'net_return',penalty=ridge_penalty),
        risk=_fit_ridge(training,means,scales,'max_adverse',penalty=ridge_penalty))
    if any(m is None for m in models.values()):raise ValueError('Declared estimator could not fit')
    base_rate=(sum(s.net_return>0 for s in training)+.5)/(len(training)+1)
    base_return=mean(float(s.net_return) for s in training);base_risk=mean(float(s.max_adverse) for s in training)
    groups={positive:[s for s in training if (s.features[1]>0)==positive] for positive in (True,False)}
    rates={k:(sum(s.net_return>0 for s in v)+.5)/(len(v)+1) for k,v in groups.items()}
    rows=[];base=[];momentum=[]
    for r in test:
        s=r['sample'];common=dict(date=s.signal_date.isoformat(),exit_date=s.exit_date.isoformat(),win=int(s.net_return>0),
            net_return=float(s.net_return),risk=float(s.max_adverse))
        rows.append(dict(common,probability=_sigmoid(_logit(models['logistic'],s)),
            expected_return=_logit(models['ridge'],s),expected_risk=_logit(models['risk'],s)))
        base.append(dict(common,probability=base_rate,expected_return=base_return,expected_risk=base_risk))
        momentum.append(dict(common,probability=rates[s.features[1]>0],expected_return=base_return,expected_risk=base_risk))
    return dict(models=models,predictions=rows,metrics=metrics(rows),frequency=metrics(base),momentum=metrics(momentum))


def paired_intervals(folds,*,draws=500,block=10,seed=20261123,include_policy_net_return=False):
    rng=random.Random(seed);draws_by_metric=dict(brier=[],logloss=[])
    if include_policy_net_return:
        draws_by_metric['policy_net_return']=[]
    differences=[]
    for a,b in folds:
        if [r['date'] for r in a]!=[r['date'] for r in b]:raise ValueError('Paired identical cohort required')
        part=[]
        for u,v in zip(a,b):
            values=((v['probability']-v['win'])**2-(u['probability']-u['win'])**2,
                _loss(v['win'],v['probability'])-_loss(u['win'],u['probability']))
            if include_policy_net_return:
                values+=(v['policy_net_return']-u['policy_net_return'],)
            part.append(values)
        differences.append(part)
    for _ in range(draws):
        sample=[]
        for part in differences:
            selected=[]
            while len(selected)<len(part):
                start=rng.randrange(len(part));selected.extend(part[(start+j)%len(part)] for j in range(block))
            sample.extend(selected[:len(part)])
        for j,key in enumerate(draws_by_metric):draws_by_metric[key].append(mean(r[j] for r in sample))
    return {key:dict(delta_challenger_minus_control=mean(v[j] for part in differences for v in part),
        block95=[sorted(values)[int((draws-1)*q)] for q in (.025,.975)]) for j,(key,values) in enumerate(draws_by_metric.items())}
