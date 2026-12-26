"""One-pass, historical-reconstructed prediction audit for the four-stock CORE.

Reads existing local daily caches and the configured local database in read-only
mode. It writes aggregate evidence only; no quote or credential snapshots are
copied into the repository.
"""
from __future__ import annotations

import json
import math
import sys
from functools import lru_cache
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import ElasticNet, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score, average_precision_score, brier_score_loss, log_loss,
    mean_absolute_error, mean_squared_error, precision_score, r2_score,
    recall_score, roc_auc_score, mean_pinball_loss,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from engine import Panel, buy, digest  # noqa: E402
from sources import DATA, STOCKS, US, data  # noqa: E402
from validate import conditional  # noqa: E402

SYMBOLS = tuple(STOCKS)
YEARS = (2024, 2025, 2026)
HORIZONS = (3, 5)
SEED = 20261226
PROTOCOL_HASH = __import__("hashlib").sha256((HERE / "protocol.md").read_bytes()).hexdigest()


def finite_float(v):
    return None if v is None or not np.isfinite(v) else float(v)


def history_slice(target_index, width):
    """Feature window for a target session; exclusive stop prevents future bars."""
    return slice(max(0, int(target_index)-int(width)), int(target_index))


def matured_before(signal_index, horizon, cut, purge=10):
    """A label must finish before the purged test boundary."""
    return int(signal_index)+int(horizon) <= int(cut)-int(purge)


def minute_rows():
    """Fetch raw minute data from local MySQL using its dedicated reader account."""
    import importlib.util
    import mysql.connector

    spec=importlib.util.spec_from_file_location("twstock_alpha_local_config",ROOT/"config.py")
    local_config=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(local_config)
    opts = local_config.settings()["DATABASE"].copy()
    conn = mysql.connector.connect(**opts)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SET SESSION TRANSACTION READ ONLY")
        cur.execute(
            "SELECT stock_id, bar_time, open_price, high_price, low_price, close_price, volume "
            "FROM minute_prices WHERE stock_id IN (%s,%s,%s,%s) "
            "ORDER BY stock_id, bar_time",
            SYMBOLS,
        )
        rows = cur.fetchall()
        cur.close()
        return rows
    finally:
        conn.close()


def make_minute_features(rows, panels):
    grouped = defaultdict(list)
    audit = {s: {"rows": 0, "days": 0, "complete_days": 0, "duplicate_timestamps": 0,
                 "incomplete_days": 0, "first": None, "last": None} for s in SYMBOLS}
    for r in rows:
        stamp = r["bar_time"]
        day = stamp.date().isoformat()
        s = str(r["stock_id"])
        grouped[(s, day)].append((stamp, float(r["open_price"]), float(r["high_price"]),
                                  float(r["low_price"]), float(r["close_price"]), float(r["volume"])))
        a = audit[s]
        a["rows"] += 1
        a["first"] = day if a["first"] is None else min(a["first"], day)
        a["last"] = day if a["last"] is None else max(a["last"], day)
    result = {}
    for (s, day), rr in grouped.items():
        a = audit[s]
        a["days"] += 1
        rr.sort(key=lambda z: z[0])
        times = [z[0] for z in rr]
        dup = len(times) - len(set(times))
        a["duplicate_timestamps"] += dup
        if (len(rr) != 266 or dup or times[0].strftime("%H:%M") != "09:00"
                or times[-1].strftime("%H:%M") != "13:30"):
            a["incomplete_days"] += 1
            continue
        a["complete_days"] += 1
        o = np.array([z[1] for z in rr]); hi = np.array([z[2] for z in rr])
        lo = np.array([z[3] for z in rr]); c = np.array([z[4] for z in rr])
        vol = np.array([z[5] for z in rr])
        tp = (hi + lo + c) / 3
        vwap = float(np.average(tp, weights=np.maximum(vol, 0))) if vol.sum() else np.nan
        total = max(float(vol.sum()), 1.0)
        daily_ret = np.diff(np.log(np.maximum(c, 1e-9)))
        high_i, low_i = int(np.argmax(hi)), int(np.argmin(lo))
        def tailret(n):
            return c[-1] / c[max(0, len(c)-n)] - 1
        result[(s, day)] = [
            c[-1] / max(vwap, 1e-9) - 1,  # OHLC typical-price VWAP approximation
            c[min(4, len(c)-1)] / o[0] - 1,
            c[min(14, len(c)-1)] / o[0] - 1,
            c[min(29, len(c)-1)] / o[0] - 1,
            c[min(59, len(c)-1)] / o[0] - 1,
            tailret(5), tailret(15), tailret(30), tailret(60),
            vol[-15:].sum() / total, vol[-30:].sum() / total, vol[-60:].sum() / total,
            (high_i + 1) / len(rr), (low_i + 1) / len(rr),
            float(np.std(daily_ret, ddof=1)) if len(daily_ret) > 1 else 0.0,
            float(np.sum((vol / total) ** 2)),
            (c[-1] - lo.min()) / max(1e-9, hi.max() - lo.min()),
            float(np.sum(np.sign(daily_ret) * (vol[1:] / max(vol[1:].sum(), 1.0)))),
        ]
    return result, audit


def pct_return(x):
    x = np.asarray(x, dtype=float)
    if not len(x) or not np.isfinite(x).all() or np.any(x <= 0):
        return np.nan
    return float(x[-1] / x[0] - 1)


@lru_cache(maxsize=2048)
def get_us_returns(day):
    out = []
    for name in US:
        vals = {r["date"]: float(r["Close"]) for r in data(name) if r.get("Close", 0) > 0 and r["date"] < day}
        dates = sorted(vals)
        if len(dates) < 21:
            out.extend([np.nan] * 3)
            continue
        c = np.array([vals[d] for d in dates[-21:]])
        out.extend([c[-1] / c[-2] - 1, c[-1] / c[-6] - 1, c[-1] / c[-21] - 1])
    return out


def daily_groups(panels):
    feature_rows, labels, meta = {}, {}, {}
    for s, p in panels.items():
        n = p.n
        close, op, hi, lo = p.close, p.op, np.array([b["max"] for b in p.b]), p.lo
        vol = np.array([b["Trading_Volume"] for b in p.b], dtype=float)
        adj = np.full(n, np.nan)
        for j in range(1, n):
            if p.ok[j] and p.close[j-1] > 0:
                adj[j] = (close[j] + p.div[j]) / close[j-1] - 1
        f1=np.full((n, 13), np.nan); f2=np.full((n, 8), np.nan)
        f3=np.full((n, 7), np.nan); f5=np.full((n, 14), np.nan)
        for i in p.x:
            if i < 21 or i >= n: continue
            hist_slice=history_slice(i,20)
            r=adj[hist_slice]
            if not np.isfinite(r).all(): continue
            hist=close[hist_slice]; hh=hi[hist_slice]; ll=lo[hist_slice]; vv=vol[hist_slice]
            def mret(k): return float(np.prod(1+r[-k:])-1)
            gains=np.maximum(r[-14:],0).sum(); losses=np.maximum(-r[-14:],0).sum()
            rsi=50.0 if gains+losses==0 else 100*gains/max(gains+losses,1e-12)
            streak=0
            sign=np.sign(r[-1])
            for z in r[::-1]:
                if np.sign(z)==sign: streak+=int(sign)
                else: break
            f1[i]=[mret(k) for k in (1,3,5,10,20)]+[
                close[i-1]/np.mean(hist[-5:])-1, close[i-1]/np.mean(hist)-1,
                rsi/100, (close[i-1]-np.max(hh))/max(np.max(hh),1e-9),
                (close[i-1]-np.min(ll))/max(np.min(ll),1e-9), streak,
                -np.sign(mret(5))*r[-1], mret(3)-mret(20)/4]
            f2[i]=[np.std(r[-5:],ddof=1),np.std(r[-10:],ddof=1),np.std(r,ddof=1),
                np.mean((hh[-14:]-ll[-14:])/np.maximum(hist[-14:],1e-9)),
                np.std(np.array([p.op[j]/max(p.ref[j],1e-9)-1 for j in range(i-20,i)]),ddof=1),
                np.std(np.minimum(r,0)),np.std(np.maximum(r,0)),
                np.std(r[-5:],ddof=1)/max(np.std(r,ddof=1),1e-8)]
            x=np.asarray(p.x[i],float)
            f3[i]=[x[0],x[9],x[10],x[11],x[12],
                   np.sum(x[9:12]), (x[9]+x[10]+x[11])]
            d=p.dates[i-1]
            market=[]
            for k in (1,5,20):
                seq=[p.mkt.get(p.dates[j],np.nan) for j in range(max(0,i-k),i)]
                market.append(seq[-1]/seq[0]-1 if len(seq)==k and np.isfinite(seq).all() and seq[0]>0 else np.nan)
            usret=get_us_returns(d)
            f5[i]=market + usret + [mret(5)-market[1],mret(20)-market[2]]
        feature_rows[s]={"core":np.array([p.x.get(i,[np.nan]*16) for i in range(n)],float),
                         "f1":f1,"f2":f2,"f3":f3,"f5":f5}
        for i in range(n):
            if i < 21 or not p.ok[i]: continue
            if i+5 > n or not p.ok[i:i+5].all(): continue
            # These two prediction targets are explicitly referenced to prior close.
            gap=p.op[i]/max(p.close[i-1],1e-9)-1
            y={"gap":gap,"low":p.lo[i]/max(p.close[i-1],1e-9)-1}
            for h in HORIZONS:
                gross=p.close[i+h-1]/p.op[i]-1
                net=p.payout(i,h)/buy(p.op[i])-1
                y[f"direction{h}"]=float(gross>0)
                y[f"profit{h}"]=float(net>0)
                y[f"net{h}"]=net
                y[f"gross{h}"]=gross
                y[f"downside{h}"]=float(np.min(p.lo[i:i+h])/p.op[i]-1)
            feature_rows[s]["labels"] = feature_rows[s].get("labels",{})
            feature_rows[s]["labels"][i]=y
            meta[(s,i)]=(s,p.dates[i],i)
    # Add peer relative 5/20d strength to F5 (against other three stocks).
    for s,p in panels.items():
        f5=feature_rows[s]["f5"]
        for i in p.x:
            if i >= p.n: continue
            d=p.dates[i-1]
            peers=[]
            for t,q in panels.items():
                if t==s or d not in q.dates: continue
                j=q.dates.index(d)
                if j>=20 and q.ok[j-20:j+1].all():
                    rr=np.array([(q.close[k]+q.div[k])/q.close[k-1]-1 for k in range(j-19,j+1)])
                    peers.append([np.prod(1+rr[-5:])-1,np.prod(1+rr)-1])
            if len(peers)==3 and np.isfinite(f5[i]).all():
                f5[i,12:14]=[f5[i,12]-np.mean(np.array(peers)[:,0]),
                             f5[i,13]-np.mean(np.array(peers)[:,1])]
    # Relative-return labels are aligned to the same close-to-close window.
    for s,p in panels.items():
        for i,y in feature_rows[s].get("labels",{}).items():
            start_i=i-1
            for h in HORIZONS:
                end_i=i+h-1
                start_day,end_day=p.dates[start_i],p.dates[end_i]
                if p.close[start_i]<=0:continue
                stock_ret=(p.close[end_i]+p.div[i:end_i+1].sum())/p.close[start_i]-1
                market_start=p.mkt.get(start_day);market_end=p.mkt.get(end_day)
                if market_start and market_end and market_start>0:
                    y[f"relative_market{h}"]=stock_ret-(market_end/market_start-1)
                peers=[]
                for t,q in panels.items():
                    if t==s or start_day not in q.dates or end_day not in q.dates:continue
                    a=q.dates.index(start_day);b=q.dates.index(end_day)
                    if b>a and q.ok[a:b+1].all():
                        peers.append((q.close[b]+q.div[a+1:b+1].sum())/q.close[a]-1)
                if len(peers)==3:
                    y[f"relative_peer{h}"]=stock_ret-float(np.mean(peers))
    return feature_rows,meta


def add_market_state(x, train, vol_col=2, trend_col=4, rel_col=12):
    # All thresholds are derived from the training fold only.
    x=np.asarray(x,float); train=np.asarray(train,float)
    vol=np.nan_to_num(x[:,vol_col],nan=0); tr=np.nan_to_num(x[:,trend_col],nan=0)
    rel=np.nan_to_num(x[:,rel_col],nan=0)
    tv=np.nan_to_num(train[:,vol_col],nan=0)
    q25,q75=np.quantile(tv,[.25,.75]) if len(tv) else (0,0)
    return np.c_[x,(vol>=q75).astype(float),(vol<=q25).astype(float),
                 (tr>0).astype(float),(tr<0).astype(float),(rel>0).astype(float)]


def weights(dates):
    c=defaultdict(int)
    for d in dates:c[d]+=1
    return np.array([1/c[d] for d in dates],float)


def cls_metrics(y,p,w,dates,baseline_prob=None):
    y=np.asarray(y,dtype=int);p=np.clip(np.asarray(p,float),1e-7,1-1e-7);w=np.asarray(w,float)
    out={"n":int(len(y)),"positive_rate":float(np.average(y,weights=w)),
         "brier":float(np.average((p-y)**2,weights=w)),
         "log_loss":float(np.average(-(y*np.log(p)+(1-y)*np.log(1-p)),weights=w)),
         "accuracy":float(accuracy_score(y,p>=.5,sample_weight=w)),
         "precision":float(precision_score(y,p>=.5,sample_weight=w,zero_division=0)),
         "recall":float(recall_score(y,p>=.5,sample_weight=w,zero_division=0)),
         "pr_auc":finite_float(average_precision_score(y,p,sample_weight=w))}
    out["auc"]=finite_float(roc_auc_score(y,p,sample_weight=w)) if len(np.unique(y))==2 else None
    prev=float(np.average(y,weights=w))
    bp=prev if baseline_prob is None else float(baseline_prob)
    base_brier=float(np.average((bp-y)**2,weights=w))
    out["train_prevalence_baseline_brier"]=base_brier
    out["brier_skill_vs_prevalence"]=1-out["brier"]/max(base_brier,1e-12)
    out["calibration_bias"]=float(np.average(p-y,weights=w))
    bins=[]
    for lo in np.linspace(0,.9,10):
        mask=(p>=lo)&(p<lo+.1 if lo<.9 else p<=1)
        if mask.any(): bins.append({"lower":float(lo),"n":int(mask.sum()),"predicted":float(np.average(p[mask],weights=w[mask])),"observed":float(np.average(y[mask],weights=w[mask]))})
    out["calibration_bins"]=bins
    hi=p>=.6; low=p<=.4
    out["high_confidence"]={"n":int(hi.sum()),"observed":float(np.average(y[hi],weights=w[hi])) if hi.any() else None}
    out["low_confidence"]={"n":int(low.sum()),"observed":float(np.average(y[low],weights=w[low])) if low.any() else None}
    return out


def reg_metrics(y,p,w):
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    rmse=math.sqrt(float(np.average((y-p)**2,weights=w)))
    mae=float(np.average(abs(y-p),weights=w));mean=float(np.average(y,weights=w))
    denom=float(np.average((y-mean)**2,weights=w))
    return {"n":int(len(y)),"rmse":rmse,"mae":mae,"r2":1-float(np.average((y-p)**2,weights=w))/denom if denom>1e-15 else None}


def rank_ic(y,p,dates):
    groups=defaultdict(list)
    for yy,pp,d in zip(y,p,dates):groups[d].append((yy,pp))
    vals=[]
    for rows in groups.values():
        if len(rows)>=3 and np.std([x[0] for x in rows])>1e-10 and np.std([x[1] for x in rows])>1e-10:
            z=spearmanr(np.array(rows)[:,0],np.array(rows)[:,1]).statistic
            if np.isfinite(z):vals.append(float(z))
    return {"mean":float(np.mean(vals)) if vals else None,"n_dates":len(vals)}


def block_ci(date_values, reps=1000):
    # Moving block bootstrap over Taiwan dates, 20 sessions per block.
    keys=sorted(date_values);x=np.array([date_values[k] for k in keys],float)
    if len(x)<25:return {"lower95":None,"upper95":None,"n_dates":len(x),"block":20}
    rng=np.random.default_rng(SEED);B=20;vals=[]
    starts=np.arange(max(1,len(x)-B+1))
    for _ in range(reps):
        pieces=[]
        while sum(len(z) for z in pieces)<len(x):
            st=int(rng.choice(starts));pieces.append(x[st:st+B])
        vals.append(np.concatenate(pieces)[:len(x)].mean())
    return {"lower95":float(np.quantile(vals,.025)),"upper95":float(np.quantile(vals,.975)),"n_dates":len(x),"block":B,"reps":reps}


def make_model(kind):
    if kind=="logistic":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),LogisticRegression(C=.35,max_iter=2000,random_state=SEED))
    if kind=="elastic_logistic":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),LogisticRegression(C=.35,penalty="elasticnet",solver="saga",l1_ratio=.20,max_iter=3000,random_state=SEED))
    if kind=="hgb_classifier":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=7,l2_regularization=2.0,learning_rate=.05,min_samples_leaf=30,random_state=SEED))
    if kind=="ridge":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),Ridge(alpha=1.5))
    if kind=="elastic":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),ElasticNet(alpha=.0005,l1_ratio=.2,max_iter=5000,random_state=SEED))
    if kind=="hgb_regressor":
        return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=7,l2_regularization=2.0,learning_rate=.05,min_samples_leaf=30,loss="squared_error",random_state=SEED))
    raise ValueError(kind)


def build_rows(panels, groups, minute_map=None):
    rows=[]
    for s,p in panels.items():
        g=groups[s]
        for i,y in g.get("labels",{}).items():
            d=p.dates[i]
            if not all(np.isfinite(g[k][i]).all() for k in ("core","f1","f2","f3","f5")): continue
            mr=(minute_map or {}).get((s,p.dates[i-1]))
            rows.append({"s":s,"i":i,"date":d,"signal_date":p.dates[i-1],"y":y,
                         "core":g["core"][i],"f1":g["f1"][i],"f2":g["f2"][i],"f3":g["f3"][i],"f5":g["f5"][i],"minute":mr})
    return rows


def matrix(rows, ablation, include_stock=True):
    chunks=[]
    for r in rows:
        if ablation=="E0":a=r["core"]
        elif ablation=="E1":a=r["f1"]
        elif ablation=="E2":a=np.r_[r["f1"],r["f2"]]
        elif ablation=="E3":a=np.r_[r["f1"],r["f2"],r["f3"]]
        elif ablation=="E4":a=np.r_[r["f1"],r["f2"],r["f3"],r["f5"]]
        elif ablation=="E5":a=np.r_[r["f1"],r["f2"],r["f3"],r["f5"],r["minute"]]
        else:raise ValueError(ablation)
        one=np.array([float(r["s"]==s) for s in SYMBOLS]) if include_stock else np.empty(0)
        chunks.append(np.r_[a,one])
    return np.asarray(chunks,float)


def state_matrix(base_train, base_test, trend_col=4, vol_col=15, rel_col=40):
    """Append market states; volatility thresholds are learned from train only."""
    base_train=np.asarray(base_train,float);base_test=np.asarray(base_test,float)
    tv=np.nan_to_num(base_train[:,vol_col],nan=0.0)
    q25,q75=np.quantile(tv,[.25,.75])
    def add(x):
        v=np.nan_to_num(x[:,vol_col],nan=0.0)
        trend=np.nan_to_num(x[:,trend_col],nan=0.0)
        rel=np.nan_to_num(x[:,rel_col],nan=0.0)
        return np.c_[x,(v>=q75).astype(float),(v<=q25).astype(float),
                     (trend>0).astype(float),(trend<0).astype(float),(rel>0).astype(float)]
    return add(base_train),add(base_test)


def do_prediction_study(panels, rows, minute_audit):
    results={"protocol_hash":PROTOCOL_HASH,"label":"historical_reconstructed_development",
             "years":{},"classification":{},"regression":{},"calibration":{},"cross_stock":{},
             "feature_audit":{},"minute_audit":minute_audit}
    # Fold membership is by Taiwan trading date; all symbols remain together.
    folds=[]
    for yr in YEARS:
        dates=sorted({r["date"] for r in rows if r["date"].startswith(str(yr))})
        if not dates:continue
        start,end=dates[0],dates[-1]
        folds.append((yr,start,end))
    results["folds"]=[]
    paired_brier=defaultdict(dict)
    for yr,start,end in folds:
        tests=[r for r in rows if start<=r["date"]<=end]
        # Ten-session purge, with five-day target maturity.
        tr=[]
        for r in rows:
            p=panels[r["s"]]
            cut=next((j for j,d in enumerate(p.dates) if d>=start),p.n)
            if matured_before(r["i"],5,cut,10):tr.append(r)
        test_dates={r["date"] for r in tests}
        if not tr or not tests:continue
        results["folds"].append({"year":yr,"train_first":min(r["date"] for r in tr),"train_last_label_exit":max(panels[r["s"]].dates[r["i"]+4] for r in tr),"test_start":start,"test_end":end,"train_rows":len(tr),"test_rows":len(tests),"test_dates":len(test_dates),"purge_sessions":10})
        for h in HORIZONS:
            target=f"profit{h}"; ytr=np.array([r["y"][target] for r in tr],int); yte=np.array([r["y"][target] for r in tests],int)
            dtr=[r["date"] for r in tr];dte=[r["date"] for r in tests];wtr=weights(dtr);wte=weights(dte)
            cls_bucket=results["classification"].setdefault(str(h),defaultdict(list))
            base=float(np.average(ytr,weights=wtr));preds={"historical_prevalence":np.full(len(tests),base)}
            # Existing CORE logistic, fitted separately per security under the frozen contract.
            corepred=np.full(len(tests),np.nan)
            for s,p in panels.items():
                cut=next((j for j,d in enumerate(p.dates) if d>=start),p.n)
                stop=next((j for j,d in enumerate(p.dates) if d>end),p.n)
                try:
                    cp=conditional(p,cut,stop)
                    idx=[j for j,r in enumerate(tests) if r["s"]==s and r["i"] in cp]
                    for j in idx:corepred[j]=cp[tests[j]["i"]][str(h)]
                except (ValueError,IndexError,np.linalg.LinAlgError):pass
            preds["CORE_conditional"]=corepred
            for ab in ("E1","E2","E3","E4","E6_daily_state"):
                if ab=="E6_daily_state":
                    base_tr=matrix(tr,"E4");base_te=matrix(tests,"E4")
                    Xtr,Xte=state_matrix(base_tr,base_te)
                else:
                    Xtr=matrix(tr,ab);Xte=matrix(tests,ab)
                for model_name in (("logistic",) if ab!="E4" else ("logistic","elastic_logistic","hgb_classifier")):
                    model=make_model(model_name)
                    model.fit(Xtr,ytr,**({"logisticregression__sample_weight":wtr} if model_name=="logistic" else {"logisticregression__sample_weight":wtr} if model_name=="elastic_logistic" else {"histgradientboostingclassifier__sample_weight":wtr}))
                    preds[ab+"_"+model_name]=model.predict_proba(Xte)[:,1]
            # M2: a per-stock Platt map fitted only to a purged, later training slice
            # whose base scores were generated by an earlier training slice.
            dates_train=sorted(set(dtr)); cal_pos=max(15,int(len(dates_train)*.80))
            cal_start=dates_train[min(cal_pos,len(dates_train)-1)]
            purge_pos=max(0,dates_train.index(cal_start)-10)
            inner_end=dates_train[purge_pos] if purge_pos<len(dates_train) else cal_start
            inner=[r for r in tr if r["date"]<inner_end]
            cal=[r for r in tr if r["date"]>=cal_start]
            cal_prob_by_stock={}
            if len(inner)>=100 and len(cal)>=80:
                im=make_model("logistic")
                iy=np.array([r["y"][target] for r in inner],int);iw=weights([r["date"] for r in inner])
                im.fit(matrix(inner,"E4"),iy,logisticregression__sample_weight=iw)
                cp=im.predict_proba(matrix(cal,"E4"))[:,1]
                for s in SYMBOLS:
                    ids=[j for j,r in enumerate(cal) if r["s"]==s]
                    cy=np.array([cal[j]["y"][target] for j in ids],int)
                    if len(ids)>=40 and len(np.unique(cy))==2:
                        cal_prob_by_stock[s]=(cp[ids],cy,weights([cal[j]["date"] for j in ids]))
                final_model=make_model("logistic")
                final_model.fit(matrix(tr,"E4"),ytr,logisticregression__sample_weight=wtr)
                raw=final_model.predict_proba(matrix(tests,"E4"))[:,1]
                calibrated=raw.copy();cal_fit={}
                for s,(scores,cy,cw) in cal_prob_by_stock.items():
                    cm=LogisticRegression(C=1.0,max_iter=1000,random_state=SEED)
                    cm.fit(logit(np.clip(scores,1e-5,1-1e-5)).reshape(-1,1),cy,sample_weight=cw)
                    for j,r in enumerate(tests):
                        if r["s"]==s:calibrated[j]=cm.predict_proba([[logit(np.clip(raw[j],1e-5,1-1e-5))]])[0,1]
                    cal_fit[s]={"n":int(len(cy)),"slope":float(cm.coef_[0,0]),"intercept":float(cm.intercept_[0])}
                if cal_fit:
                    preds["M2_pooled_logistic_per_stock_platt"]=calibrated
                    results["calibration"].setdefault(f"profit{h}",[]).append({"year":yr,"calibration_start":cal_start,"purge_sessions":10,"stocks":cal_fit})
            for name,pred in preds.items():
                if not np.isfinite(pred).all():continue
                m=cls_metrics(yte,pred,wte,dte,base)
                cls_bucket[name].append({"year":yr,**m})
                results["years"].setdefault(str(yr),{}).setdefault(f"profit{h}",{})[name]=m
                if name!="CORE_conditional" and np.isfinite(corepred).all():
                    by_date=defaultdict(list)
                    for date,yy,pp,cc in zip(dte,yte,pred,corepred):
                        by_date[date].append((pp-yy)**2-(cc-yy)**2)
                    key=f"{h}:{name}"
                    dest=paired_brier[key]
                    for date,vals in by_date.items():dest[date]=float(np.mean(vals))
            # Regression of after-cost return and pre-cost direction are separate.
            reg_models={"historical_mean":None,"ridge":make_model("ridge"),"elastic":make_model("elastic"),"hgb_regressor":make_model("hgb_regressor")}
            Xtr=matrix(tr,"E4");Xte=matrix(tests,"E4")
            for rh in HORIZONS:
                rytr=np.array([r["y"][f"net{rh}"] for r in tr]);ryte=np.array([r["y"][f"net{rh}"] for r in tests])
                rb=results["regression"].setdefault(str(rh),defaultdict(list))
                for nm,model in reg_models.items():
                    if model is None: pp=np.full(len(tests),float(np.average(rytr,weights=wtr)))
                    else:
                        kw={"ridge__sample_weight":wtr} if nm=="ridge" else {"elasticnet__sample_weight":wtr} if nm=="elastic" else {"histgradientboostingregressor__sample_weight":wtr}
                        model.fit(Xtr,rytr,**kw);pp=model.predict(Xte)
                    m=reg_metrics(ryte,pp,wte);m["rank_ic"]=rank_ic(ryte,pp,dte)
                    rb[nm].append({"year":yr,**m})
                # Fixed quantile boosters; no validation-driven parameter search.
                qbucket=results.setdefault("quantile_regression",{}).setdefault(str(rh),defaultdict(list))
                qpred={}
                for q in (.10,.50,.90):
                    qmodel=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),
                        HistGradientBoostingRegressor(loss="quantile",quantile=q,max_iter=100,
                            max_leaf_nodes=7,l2_regularization=2.0,learning_rate=.05,
                            min_samples_leaf=30,random_state=SEED))
                    qmodel.fit(Xtr,rytr,histgradientboostingregressor__sample_weight=wtr)
                    qpred[str(q)]=qmodel.predict(Xte)
                qrow={"year":yr,"n":len(ryte),"pinball":{q:float(mean_pinball_loss(ryte,v,alpha=float(q),sample_weight=wte)) for q,v in qpred.items()},
                      "coverage_p10":float(np.average(ryte<=qpred["0.1"],weights=wte)),
                      "coverage_p90":float(np.average(ryte<=qpred["0.9"],weights=wte)),
                      "interval_width":float(np.average(qpred["0.9"]-qpred["0.1"],weights=wte))}
                qbucket["fixed_hgb_quantile"].append(qrow)
                # Downside risk target is the worst low versus entry price in the hold window.
                dt=f"downside{rh}";dtr=np.array([r["y"][dt] for r in tr]);dte=np.array([r["y"][dt] for r in tests])
                down_bucket=results.setdefault("downside_regression",{}).setdefault(str(rh),defaultdict(list))
                dbaseline=float(np.average(dtr,weights=wtr))
                for dmodel_name in ("historical_mean","ridge","elastic"):
                    if dmodel_name=="historical_mean":dpred=np.full(len(tests),dbaseline)
                    else:
                        dm=make_model(dmodel_name)
                        dkw={"ridge__sample_weight":wtr} if dmodel_name=="ridge" else {"elasticnet__sample_weight":wtr}
                        dm.fit(Xtr,dtr,**dkw);dpred=dm.predict(Xte)
                    down_bucket[dmodel_name].append({"year":yr,**reg_metrics(dte,dpred,wte)})
            # Direction is a separate, pre-cost target from after-cost profitability.
            dytr=np.array([r["y"][f"direction{h}"] for r in tr],int)
            dyte=np.array([r["y"][f"direction{h}"] for r in tests],int)
            dbase=float(np.average(dytr,weights=wtr)); dkey=f"direction{h}"
            db=results.setdefault("direction",{}).setdefault(dkey,defaultdict(list))
            for model_name in ("logistic","hgb_classifier"):
                model=make_model(model_name); Xtr=matrix(tr,"E4");Xte=matrix(tests,"E4")
                kw={"logisticregression__sample_weight":wtr} if model_name=="logistic" else {"histgradientboostingclassifier__sample_weight":wtr}
                model.fit(Xtr,dytr,**kw)
                dm=cls_metrics(dyte,model.predict_proba(Xte)[:,1],wte,dte,dbase)
                db[model_name].append({"year":yr,**dm})
            # Open-gap and relative-low regression use percentage targets, not price levels.
            for reg_target in ("gap","low"):
                if h!=HORIZONS[0]:continue
                gytr=np.array([r["y"][reg_target] for r in tr]);gyte=np.array([r["y"][reg_target] for r in tests])
                gkey=results.setdefault("price_range_regression",{}).setdefault(reg_target,defaultdict(list))
                Xtr=matrix(tr,"E4");Xte=matrix(tests,"E4")
                pred_by={"zero_change":np.zeros(len(tests)),"historical_mean":np.full(len(tests),float(np.average(gytr,weights=wtr)))}
                for nm in ("ridge","elastic","hgb_regressor"):
                    model=make_model(nm)
                    kw={"ridge__sample_weight":wtr} if nm=="ridge" else {"elasticnet__sample_weight":wtr} if nm=="elastic" else {"histgradientboostingregressor__sample_weight":wtr}
                    model.fit(Xtr,gytr,**kw);pred_by[nm]=model.predict(Xte)
                if reg_target=="gap":
                    # Frozen CORE gap estimate from the existing production fitting contract.
                    cored=np.full(len(tests),np.nan)
                    for s,p in panels.items():
                        cut=next((j for j,d in enumerate(p.dates) if d>=start),p.n)
                        try:
                            core_predict,_=p.fit(cut)
                            for j,r in enumerate(tests):
                                if r["s"]==s:
                                    _order,price,_prob=core_predict(r["i"])
                                    cored[j]=price/p.close[r["i"]-1]-1
                        except (ValueError,IndexError,np.linalg.LinAlgError):pass
                    if np.isfinite(cored).all():pred_by["CORE_gap"]=cored
                for nm,pred in pred_by.items():
                    if np.isfinite(pred).all():
                        gkey[nm].append({"year":yr,**reg_metrics(gyte,pred,wte)})
                if reg_target=="gap":
                    # Fixed P10/P50/P90 open-gap interval models.
                    qpred={}
                    for q in (.10,.50,.90):
                        qm=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),
                            HistGradientBoostingRegressor(loss="quantile",quantile=q,max_iter=100,
                                max_leaf_nodes=7,l2_regularization=2.0,learning_rate=.05,
                                min_samples_leaf=30,random_state=SEED))
                        qm.fit(Xtr,gytr,histgradientboostingregressor__sample_weight=wtr)
                        qpred[str(q)]=qm.predict(Xte)
                    results.setdefault("gap_quantiles",[]).append({"year":yr,"n":len(gyte),
                        "pinball":{q:float(mean_pinball_loss(gyte,v,alpha=float(q),sample_weight=wte)) for q,v in qpred.items()},
                        "coverage_p10":float(np.average(gyte<=qpred["0.1"],weights=wte)),
                        "coverage_p50":float(np.average(gyte<=qpred["0.5"],weights=wte)),
                        "coverage_p90":float(np.average(gyte<=qpred["0.9"],weights=wte)),
                        "mean_interval_width":float(np.average(qpred["0.9"]-qpred["0.1"],weights=wte))})
                    # Gap-up/down probability is independent from H3/H5 profit probability.
                    gu_tr=(gytr>0).astype(int);gu_te=(gyte>0).astype(int);gu_base=float(np.average(gu_tr,weights=wtr))
                    gb=results.setdefault("gap_direction",defaultdict(list))
                    for model_name in ("logistic","hgb_classifier"):
                        gm=make_model(model_name)
                        kw={"logisticregression__sample_weight":wtr} if model_name=="logistic" else {"histgradientboostingclassifier__sample_weight":wtr}
                        gm.fit(Xtr,gu_tr,**kw)
                        gm_metrics=cls_metrics(gu_te,gm.predict_proba(Xte)[:,1],wte,dte,gu_base)
                        gb[model_name].append({"year":yr,**gm_metrics})
            for rel_target in (f"relative_market{h}",f"relative_peer{h}"):
                tr_rel=[r for r in tr if rel_target in r["y"]]
                te_rel=[r for r in tests if rel_target in r["y"]]
                if len(tr_rel)<150 or len(te_rel)<20:continue
                rtr=np.array([r["y"][rel_target] for r in tr_rel]);rte=np.array([r["y"][rel_target] for r in te_rel])
                rwtr=weights([r["date"] for r in tr_rel]);rwte=weights([r["date"] for r in te_rel])
                rel_bucket=results.setdefault("relative_return_regression",{}).setdefault(rel_target,defaultdict(list))
                base=float(np.average(rtr,weights=rwtr));rel_bucket["historical_mean"].append({"year":yr,**reg_metrics(rte,np.full(len(te_rel),base),rwte)})
                for nm in ("ridge","elastic"):
                    rm=make_model(nm);kw={"ridge__sample_weight":wtr} if nm=="ridge" else {"elasticnet__sample_weight":wtr}
                    Xrtr=matrix(tr_rel,"E4");Xrte=matrix(te_rel,"E4")
                    kw={"ridge__sample_weight":rwtr} if nm=="ridge" else {"elasticnet__sample_weight":rwtr}
                    rm.fit(Xrtr,rtr,**kw);rp=rm.predict(Xrte)
                    rdte=[r["date"] for r in te_rel]
                    met=reg_metrics(rte,rp,rwte);met["rank_ic"]=rank_ic(rte,rp,rdte)
                    rel_bucket[nm].append({"year":yr,**met})
        # Linear feature IC and missingness diagnostics are computed from train only for each fold.
    # Summarize fold means; no fold is hidden.
    for h,bucket in results["classification"].items():
        results["classification"][h]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("auc","pr_auc","brier","brier_skill_vs_prevalence","log_loss","calibration_bias","accuracy","precision","recall")}} for name,vals in bucket.items()}
    for h,bucket in results["regression"].items():
        results["regression"][h]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("rmse","mae","r2")},"mean_rank_ic":float(np.mean([x["rank_ic"]["mean"] for x in vals if x["rank_ic"]["mean"] is not None])) if any(x["rank_ic"]["mean"] is not None for x in vals) else None} for name,vals in bucket.items()}
    # Intraday subset: same rows and monthly tests, Aug-Dec 2026. These are development only.
    if minute_audit and any(v["complete_days"] for v in minute_audit.values()):
        eligible=[r for r in rows if r["minute"] is not None and r["date"]>="2026-04-01"]
        monthly=[]
        for month in ("2026-08","2026-09","2026-10","2026-11","2026-12"):
            te=[r for r in eligible if r["date"].startswith(month)]
            if not te:continue
            start=min(r["date"] for r in te)
            # Locate each training row by per-stock session index; purge 10 sessions / mature H5.
            tr=[]
            for r in eligible:
                p=panels[r["s"]];cut=next((j for j,d in enumerate(p.dates) if d>=start),p.n)
                if r["date"]<start and matured_before(r["i"],5,cut,10):tr.append(r)
            if len(tr)<150 or len(te)<20:continue
            for h in HORIZONS:
                yt=np.array([r["y"][f"profit{h}"] for r in te],int);w=weights([r["date"] for r in te])
                Xtr=matrix(tr,"E4");Xte=matrix(te,"E4")
                Xtr5=matrix(tr,"E5");Xte5=matrix(te,"E5")
                prev=float(np.mean([r["y"][f"profit{h}"] for r in tr]))
                Xtr6,Xte6=state_matrix(Xtr5,Xte5)
                models={"E4_logistic":(make_model("logistic"),Xtr,Xte),
                        "E5_logistic":(make_model("logistic"),Xtr5,Xte5),
                        "E6_logistic":(make_model("logistic"),Xtr6,Xte6)}
                for name,(mod,a,b) in models.items():
                    yy=np.array([r["y"][f"profit{h}"] for r in tr],int);ww=weights([r["date"] for r in tr])
                    mod.fit(a,yy,logisticregression__sample_weight=ww)
                    monthly.append({"month":month,"horizon":h,"model":name,"metrics":cls_metrics(yt,mod.predict_proba(b)[:,1],w,[r["date"] for r in te],prev),"train_rows":len(tr),"test_rows":len(te),"complete_minute_dates":len({r["signal_date"] for r in te})})
        results["intraday_monthly"] = monthly
    results["paired_block_bootstrap_brier"]={key:{"mean_delta_vs_CORE":float(np.mean(list(values.values()))),"ci":block_ci(values)} for key,values in paired_brier.items()}
    results["cross_stock"]={}
    for h,bucket in results["classification"].items():
        results["cross_stock"][h]={name:bucket[name]["mean"] for name in
            ("CORE_conditional","E4_logistic","M2_pooled_logistic_per_stock_platt") if name in bucket}
    for name,bucket in results.get("direction",{}).items():
        results["direction"][name]={m:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("auc","pr_auc","brier","brier_skill_vs_prevalence","log_loss","calibration_bias","accuracy","precision","recall")}} for m,vals in bucket.items()}
    for target,bucket in results.get("price_range_regression",{}).items():
        results["price_range_regression"][target]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("rmse","mae","r2")}} for name,vals in bucket.items()}
    for target,bucket in results.get("relative_return_regression",{}).items():
        results["relative_return_regression"][target]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("rmse","mae","r2")},"mean_rank_ic":float(np.mean([x["rank_ic"]["mean"] for x in vals if x.get("rank_ic",{}).get("mean") is not None])) if any(x.get("rank_ic",{}).get("mean") is not None for x in vals) else None} for name,vals in bucket.items()}
    for h,bucket in results.get("quantile_regression",{}).items():
        results["quantile_regression"][h]={name:{"folds":vals,"mean_pinball":{q:float(np.mean([x["pinball"][q] for x in vals])) for q in ("0.1","0.5","0.9")},"mean_coverage_p10":float(np.mean([x["coverage_p10"] for x in vals])),"mean_coverage_p90":float(np.mean([x["coverage_p90"] for x in vals])),"mean_interval_width":float(np.mean([x["interval_width"] for x in vals]))} for name,vals in bucket.items()}
    for h,bucket in results.get("downside_regression",{}).items():
        results["downside_regression"][h]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("rmse","mae","r2")}} for name,vals in bucket.items()}
    results["gap_direction"]={name:{"folds":vals,"mean":{k:float(np.mean([x[k] for x in vals if x.get(k) is not None])) if any(x.get(k) is not None for x in vals) else None for k in ("auc","pr_auc","brier","brier_skill_vs_prevalence","log_loss","accuracy","precision","recall")}} for name,vals in results.get("gap_direction",{}).items()}
    return results


def feature_audit(rows):
    names={
      "f1":["ret1","ret3","ret5","ret10","ret20","ma5_dev","ma20_dev","rsi14","high20_gap","low20_pos","streak","short_reversal","ret3_vs_ret20"],
      "f2":["vol5","vol10","vol20","atr14_pct","gap_vol20","downside_vol20","upside_vol20","vol_expansion"],
      "f3":["relative_volume","foreign_volume_ratio","trust_volume_ratio","dealer_volume_ratio","foreign_5d_ratio","institution_sum","institution_direction_sum"],
      "f5":["taiex_ret1","taiex_ret5","taiex_ret20","sox_ret1","sox_ret5","sox_ret20","nasdaq_ret1","nasdaq_ret5","nasdaq_ret20","tsm_adr_ret1","tsm_adr_ret5","tsm_adr_ret20","relative_taiex5","relative_taiex20"],
      "minute":["close_approx_vwap","open5","open15","open30","open60","tail5","tail15","tail30","tail60","tail_vol15","tail_vol30","tail_vol60","high_time","low_time","intraday_vol","volume_hhi","close_range_pos","signed_volume_proxy"]}
    out={};years=(2024,2025,2026)
    for group,cols in names.items():
        vals=np.asarray([r[group] if r[group] is not None else [np.nan]*len(cols) for r in rows],float)
        out[group]={}
        for j,nm in enumerate(cols):
            x=vals[:,j];valid=np.isfinite(x)
            entry={"missing_rate":float(1-valid.mean()),"n":int(valid.sum()),"std":float(np.std(x[valid])) if valid.any() else None,"near_constant":bool(valid.any() and np.std(x[valid])<1e-8),"ic":{}}
            out[group][nm]=entry
            for target in ("gap","net3","net5"):
                year_vals=[]
                for yr in years:
                    ix=np.array([r["date"].startswith(str(yr)) for r in rows])&valid
                    yy=np.array([r["y"][target] for r in rows],float)
                    ix&=np.isfinite(yy)
                    if ix.sum()<20 or np.std(x[ix])<1e-12 or np.std(yy[ix])<1e-12:continue
                    year_vals.append({"year":yr,"pearson":float(np.corrcoef(x[ix],yy[ix])[0,1]),"spearman":float(spearmanr(x[ix],yy[ix]).statistic),"n":int(ix.sum())})
                out[group][nm]["ic"][target]={"folds":year_vals,"mean_spearman":float(np.mean([z["spearman"] for z in year_vals])) if year_vals else None,"positive_fold_fraction":float(np.mean([z["spearman"]>0 for z in year_vals])) if year_vals else None}
        pairs=[]
        for a in range(len(cols)):
            for b in range(a+1,len(cols)):
                mask=np.isfinite(vals[:,a])&np.isfinite(vals[:,b])
                if mask.sum()>=30 and np.std(vals[mask,a])>1e-10 and np.std(vals[mask,b])>1e-10:
                    corr=float(np.corrcoef(vals[mask,a],vals[mask,b])[0,1])
                    if abs(corr)>=.90:pairs.append({"feature_a":cols[a],"feature_b":cols[b],"pearson":corr,"n":int(mask.sum())})
        out[group+"_high_correlation_pairs_abs_ge_0_90"]=pairs
    return out


def audit(panels, groups, minute_audit):
    out={"label":"historical_reconstructed_development","stocks":{},"minute":minute_audit}
    for s,p in panels.items():
        rows=groups[s].get("labels",{})
        idx=sorted(rows)
        out["stocks"][s]={"daily_rows":p.n,"first_date":p.dates[0],"last_date":p.dates[-1],
            "feature_dates":len(p.x),"matured_3_5_labels":len(idx),"dividend_action_days":int(np.count_nonzero(p.div)),
            "excluded_action_days":int(np.count_nonzero(~p.ok)),
            "3d_profit_rate":float(np.mean([rows[i]["profit3"] for i in idx])) if idx else None,
            "5d_profit_rate":float(np.mean([rows[i]["profit5"] for i in idx])) if idx else None,
            "features":{"core":{"n":len(p.x),"dimensions":len(p.x[p.n])},
                "daily_feature_eligible":int(np.sum(np.isfinite(groups[s]["f1"]).all(1)&np.isfinite(groups[s]["f5"]).all(1)))}}
    out["all_daily_rows"]=sum(v["daily_rows"] for v in out["stocks"].values())
    out["matured_paired_rows"]=sum(v["matured_3_5_labels"] for v in out["stocks"].values())
    return out


def main():
    panels={s:Panel(s) for s in SYMBOLS}
    raw_minutes=minute_rows()
    minute_map,minute_audit=make_minute_features(raw_minutes,panels)
    # Raw minute records are dropped as soon as aggregate features are derived.
    del raw_minutes
    groups,_=daily_groups(panels)
    rows=build_rows(panels,groups,minute_map)
    result=do_prediction_study(panels,rows,minute_audit)
    result["feature_audit"]=feature_audit(rows)
    result["data_audit"]=audit(panels,groups,minute_audit)
    result["row_counts"]={"valid_daily_rows":len(rows),"minute_complete_rows":sum(r["minute"] is not None for r in rows),"stocks":len(SYMBOLS)}
    result["limitations"]=["All 2022-2026 observations were previously used in development; these are chronological historical replays, not independent blind tests.",
        "Minute data are limited to the local database coverage window and eligible only for complete 266-row sessions.",
        "Historical minute-low penetration is a conservative assumed-fill proxy, not proof of an actual queue fill.",
        "Financial and news features are excluded unless their historical point-in-time availability is evidenced; this pass uses price, volume, institutional and prior-close market data only."]
    out=HERE/"results.json"
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False,default=float),encoding="utf-8")
    print(json.dumps({"result":str(out),"rows":result["row_counts"],"stocks":result["data_audit"]["stocks"],"folds":result["folds"]},ensure_ascii=False,default=float))


if __name__=="__main__":main()
