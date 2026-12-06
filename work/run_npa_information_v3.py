"""PIT retrospective calibration and prespecified information-gain experiments."""
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from statistics import median
import sys
from time import perf_counter
import tracemalloc

import numpy as np

from npa_historical_multisource import BLOCKS, ROOT, WORK, difference_ci, load_archive
from run_npa_historical_bootstrap import Pair, counts, enough
from market.services import news_probability_adjustment as npa

PROTOCOL=WORK.parent/"docs/v3/TWSTOCK_CORE_NPA_PROTOCOL_V3.md"


def logit(values):
    p=np.clip(values,1e-6,1-1e-6)
    return np.log(p/(1-p))


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-38,38)))


def weights(rows):
    count=Counter(row.session for row in rows)
    return np.array([1/(len(count)*count[row.session]) for row in rows])


def fit_offset(rows,base,features):
    """Small deterministic Newton logistic offset with positive ridge curvature."""
    z=logit(base)
    y=np.array([r.outcome for r in rows])
    w=weights(rows)
    coef=np.zeros(features.shape[1])
    identity=np.eye(len(coef))*npa.L2_PENALTY
    for _ in range(35):
        p=sigmoid(z+features@coef)
        gradient=features.T@(w*(p-y))+npa.L2_PENALTY*coef
        hessian=(features.T*(w*p*(1-p)))@features+identity
        step=np.linalg.solve(hessian,gradient)
        coef-=step
        if np.max(np.abs(step))<1e-10:
            break
    return coef


def calibration(rows,*,slope):
    base=np.array([r.base for r in rows])
    x=np.column_stack((np.ones(len(rows)),logit(base))) if slope else np.ones((len(rows),1))
    offset=fit_offset(rows,base,x)
    return [float(offset[0]),float(1+offset[1]) if slope else 1.0]


def apply(base,coef):
    return sigmoid(coef[0]+coef[1]*logit(base))


def scores(rows,probabilities):
    if not rows:
        return None
    p=np.asarray(probabilities)
    y=np.array([r.outcome for r in rows])
    w=weights(rows)
    buckets=np.minimum((p*10).astype(int),9)
    reliability={}
    for i in range(10):
        idx=buckets==i
        if idx.any():
            reliability[i]={"rows":int(idx.sum()),"predicted":float(np.average(p[idx],weights=w[idx])),
                            "observed":float(np.average(y[idx],weights=w[idx]))}
    return {"brier":float(w@((p-y)**2)),"log_loss":float(-w@np.log(np.maximum(np.where(y,p,1-p),1e-15))),
            "bias":float(w@(p-y)),"reliability":reliability}


def available_changes(archive,rows):
    times,events=archive.timed(0)
    history={}
    views={}
    for at,event in zip(times,events):
        facts=event["financial_facts"]
        metric=facts.get("metric")
        if metric not in {npa.TSMC_REVENUE_METRIC,"cpi_mom_pct"}:
            continue
        previous=history.setdefault(metric,[])
        value=facts["value"]
        reference=(previous[-1] if metric==npa.TSMC_REVENUE_METRIC and previous else
                   median(previous[-3:]) if metric=="cpi_mom_pct" and len(previous)>=3 else None)
        views[event["story_id"]]=(at,metric,value-reference if reference is not None else None)
        previous.append(value)
    columns=[]
    for row in rows:
        cutoff=npa.clock(row.pair.slot)
        features={npa.TSMC_REVENUE_METRIC:0.0,"cpi_mom_pct":0.0}
        for story in row.signal.stories:
            item=views.get(story)
            if item and item[0]<=cutoff and item[2] is not None:
                at,metric,value=item
                features[metric]=npa.release_value(metric,value,at,cutoff,npa.STRUCTURED_RELEASE_SCALES) or 0.0
        columns.append(tuple(features.values()))
    return np.array(columns)


def designs(rows,extra=None,columns=None):
    values=np.array([(1.0,*row.signal.macro) for row in rows])
    return values if extra is None else np.column_stack((values,extra[:,columns]))


def predict_active(rows,base,coef,design):
    active=np.array([r.signal.active for r in rows])
    return np.where(active,sigmoid(logit(base)+design@coef),base)


def base_oof(rows,dates):
    results={}
    for month in sorted({r.session[:7] for r in rows}):
        first=bisect_left(dates,month+"-01")
        bound=dates[max(0,first-10)]
        training=[r for r in rows if r.session<bound and r.exit_session<month+"-01"]
        predicted=[r for r in rows if r.session.startswith(month)]
        if len({r.session for r in training})<60 or {r.outcome for r in training}!={0,1}:
            continue
        coef=calibration(training,slope=True)
        probabilities=apply(np.array([r.base for r in predicted]),coef)
        results.update(zip((r.slot for r in predicted),map(float,probabilities),strict=True))
    return results


def evaluate(group,all_rows,period,dates,archive):
    first,last=period
    boundary=bisect_left(dates,first)
    floor=dates[max(0,boundary-10)]
    test=[r for r in all_rows if first<=r.session<=last and r.exit_session<=last]
    train=[r for r in all_rows if r.session<floor and r.exit_session<first]
    start=min((r.session for r in train),default=None)
    training=dict(first=start,before=floor,days=len({r.session for r in train}),pairs=len(train))
    if training["days"]<60 or len({r.session for r in test})<30 or {r.outcome for r in train}!={0,1}:
        return dict(period=period,models={},status="insufficient_pairs")
    days=[d for d in dates if first<=d<=last]
    base=np.array([r.base for r in test])
    x=archive.observe(test,group)
    active=[i for i,r in enumerate(x) if r.signal.active]
    x_news=[x[i] for i in active]
    def report(p):
        return {"all":scores(test,p),"news":scores(x_news,np.asarray(p)[active])}
    models={"A":report(base)}
    for name,slope in (("B0_intercept",False),("B0_slope",True)):
        coef=calibration(train,slope=slope)
        p=apply(base,coef)
        models[name]=dict(report(p),training=training,coefficients=coef,
                          ci_vs_core=difference_ci(test,p,base,days))
    b0=apply(base,models["B0_slope"]["coefficients"])
    news_train=archive.observe(train,group,excluded=frozenset(counts(x)["stories"]))
    news_train=[r for r in news_train if r.signal.active]
    if enough(counts(news_train),True) and enough(counts(x),False):
        base_train=np.array([r.base for r in news_train])
        train_extra,test_extra=available_changes(archive,news_train),available_changes(archive,x)
        for name,cols in (("D2_revenue_change",[0]),("D2_cpi_model_surprise",[1]),("D2_both",[0,1])):
            x_train=designs(news_train,train_extra,cols)
            coef=fit_offset(news_train,base_train,x_train)
            p=predict_active(x,base,coef,designs(x,test_extra,cols))
            models[name]=dict(report(p),coefficients=coef.tolist(),training=counts(news_train),
                              ci_vs_core=difference_ci(test,p,base,days))
        oof=base_oof(train,dates)
        f_train=[r for r in news_train if r.pair.slot in oof]
        if enough(counts(f_train),True):
            coef=fit_offset(f_train,np.array([oof[r.pair.slot] for r in f_train]),designs(f_train))
            p=predict_active(x,b0,coef,designs(x))
            models["F"]=dict(report(p),coefficients=coef.tolist(),training=counts(f_train),
                             ci_vs_b0=difference_ci(test,p,b0,days),
                             role="exploratory_until_B0_independently_validated")
    return dict(period=period,models=models,status="research_only")


def main():
    start=perf_counter()
    tracemalloc.start()
    destination=ROOT/"information-v3.json"
    if destination.exists():
        raise SystemExit("V3 already recorded.")
    raw=(ROOT/"core-replay-v1.json").read_bytes()
    v2=json.loads((ROOT/"evaluation-v2.json").read_bytes())
    replay=json.loads(raw)
    dates=replay["sessions"]
    archive,receipts=load_archive(dates)
    if sha256(raw).hexdigest()!=v2["core_sha256"] or receipts!=v2["source_receipts"]:
        raise ValueError("Mismatched original cohort or history")
    groups={}
    for r in replay["rows"]:
        key=f"{r['group']}/H{r['horizon']}"
        if r["exit_session"]!=dates[r["position"]+r["horizon"]-1] or r["label"]!=int(r["net"]>0):
            raise ValueError("Original mature label mismatch")
        groups.setdefault(key,[]).append(Pair(r["session"],r["exit_session"],r["p0"],r["label"],r["slot"]))
    result={}
    for key,rows in groups.items():
        blocks=[evaluate(key,rows,block,dates,archive) for block in BLOCKS]
        result[key]={"blocks":blocks}
        print(key,",".join(blocks[-1]["models"]),flush=True)
    with destination.open("x",encoding="utf-8") as out:
        json.dump(dict(track="historical_reconstructed",generated_at=datetime.now(timezone.utc).isoformat(),
            core_sha256=v2["core_sha256"],source_receipts=receipts,protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),
            groups=result,seconds=perf_counter()-start,python_peak_bytes=tracemalloc.get_traced_memory()[1],
            requests=0),out,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
