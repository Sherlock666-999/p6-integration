"""Paired calendar-block uncertainty, equal session weight, isolated replay only."""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np
from blind_replay import digest, encode, MODES, ROOT

PRIMARY = (("B0-S","A"),("D","A"),("D","B"))


def blocks(n):
    if n < 20:
        return None
    rng = np.random.default_rng(2330)
    starts = rng.integers(0,n-19,size=(10000,(n+19)//20))
    indices = (starts[:,:,None]+np.arange(20)).reshape(10000,-1)[:,:n]
    result = np.zeros((10000,n),dtype=np.float64)
    np.add.at(result,(np.arange(10000)[:,None],indices),1)
    return result


def ci(weights, values):
    if weights is None:
        return None
    denom = weights @ np.isfinite(values).astype(float)
    ok = denom>0
    if ok.sum()<9500:
        return None
    alpha = .05/42/2
    return np.quantile((weights@np.nan_to_num(values))[ok]/denom[ok],[alpha,1-alpha]).tolist()


def daily(rows, values, days):
    by = defaultdict(list)
    for row,x in zip(rows,values,strict=True):
        by[row["session"]].append(x)
    return np.array([np.mean(by[d]) if d in by else np.nan for d in days])


def summarize(rows,days,b):
    status = Counter(r["status"] for r in rows)
    hits = status["strict"]+status["no_entry"]
    valid = [r for r in rows if r["net"] is not None and r["p"]["A"] is not None]
    active = {r["session"] for r in valid if r["stories"]}
    stories = defaultdict(set)
    for r in valid:
        for s in r["stories"]:
            stories[s].add(r["session"])
    dates = Counter(r["session"] for r in valid)
    news = np.array([bool(r["stories"]) for r in valid], dtype=bool)
    up = np.array([r["regime"]=="up" for r in valid])
    w = np.array([1/dates[r["session"]] for r in valid])
    net = np.array([r["net"] for r in valid])
    y = (net>0).astype(float)
    out = dict(rows=len(rows), quoted=sum(r["price"] is not None for r in rows),
               pairs=len(valid),days=len(dates),news=len(active),events=len(stories),status=dict(status),
               repeated_stories=sum(len(v)>1 for v in stories.values()),
               penetration=status["strict"]/hits if hits else None,eligible=False,
               overlapping_days=sum(d in dates and any(t in dates for t in days[max(0,i-int(rows[0]["group"][-1])+1):i])
                                    for i,d in enumerate(days)),
               returns=dict(mean=float(np.average(net,weights=w)) if valid else None,
                            daily_quantiles=np.nanquantile(daily(valid,net,days),[.05,.5,.95]).tolist() if valid else None),
               models={},intervals={},gaps=dict(days=max(0,30-len(dates)),news=max(0,10-len(active)),
                                               events=max(0,6-len(stories)),classes=len(set(y))<2,
                                               news_classes=len(set(y[news]))<2))
    errors = {}
    common = set.intersection(*(set(r["p"]) for r in valid)) if valid else set()
    for model in sorted(common):
        p = np.array([r["p"][model] for r in valid])
        if not np.all((p>=0)&(p<=1)):
            raise ValueError("Invalid probability")
        errors[model] = (p-y)**2
        loss = -np.log(np.maximum(np.where(y,p,1-p),1e-15))
        def metrics(mask):
            if not mask.any():
                return None
            # Reweight within each subset. One news slot on a busy date
            # has the same date weight as one on a quiet date.
            subset = [row["session"] for row, use in zip(valid, mask) if use]
            counts = Counter(subset)
            weights = [1 / counts[day] for day in subset]
            def avg(x):
                return float(np.average(x[mask], weights=weights))
            return dict(n=int(mask.sum()),predicted=avg(p),observed=avg(y),bias=avg(p-y),
                        brier=avg(errors[model]),logloss=avg(loss))
        result = metrics(p>=0)
        result.update(over=float(w@np.maximum(p-y,0)/w.sum()),under=float(w@np.maximum(y-p,0)/w.sum()),
                      bins=[metrics(np.minimum((p*10).astype(int),9)==j) for j in range(10)],
                      below=metrics(p<.5),above=metrics(p>=.5),news=metrics(news),quiet=metrics(~news),
                      up=metrics(up),flat_down=metrics(~up))
        out["models"][model] = result
    for model,item in out["models"].items():
        item["delta"] = item["brier"]-out["models"]["A"]["brier"]
    for key,base in PRIMARY:
        if key in errors and base in errors:
            diff = errors[key]-errors[base]
            for suffix,mask in [("",w>0),("-news",news)]:
                values = daily([r for r,v in zip(valid,mask) if v],diff[mask],days)
                out["intervals"][key+"/"+base+suffix] = ci(b,values)
    check = [r for r in rows if r["audit"] and r["strict"] is not None]
    if check:
        error = [(r["audit"][0]-r["strict"])**2 for r in check]
        fixed = [(r["audit"][1]-r["aligned_hit"])**2 for r in check]
        out["alignment"] = dict(n=len(check), changed=sum(r["audit"][2]!=r["price"] for r in check),
            original=float(np.nanmean(daily(check,error,days))), corrected=float(np.nanmean(daily(check,fixed,days))),
            interval=ci(b,daily(check,np.subtract(fixed,error),days)))
    return out


def main(folder):
    meta = json.loads((folder/"complete.json").read_bytes())
    days = meta["days"]
    b = blocks(len(days))
    report = dict(meta=meta)
    raw = json.loads((ROOT/"core-replay-v1.json").read_bytes())["rows"]
    for mode in MODES:
        groups = defaultdict(list)
        with closing(sqlite3.connect((folder/(mode+".sqlite3")).resolve().as_uri()+"?mode=ro",uri=True)) as db:
            freezes = {}
            for key,body in db.execute("SELECT hash,body FROM freeze"):
                item = json.loads(body)
                if digest(item)!=key:
                    raise ValueError("Model hash")
                freezes[key] = dict(start=item["start"],before=item["before"],core=item["core"],
                                    first=min(v["first"] for v in item["calibration"].values()),
                                    last=max(v["last"] for v in item["calibration"].values()))
            for key,body,s in db.execute("SELECT hash,f.body,s.body FROM forecast f LEFT JOIN settlement s USING(id)"):
                item = json.loads(body)
                if digest(item)!=key or item["freeze"] not in freezes:
                    raise ValueError("Prediction hash")
                item.update(json.loads(s) if s else dict(net=None,status="pending",strict=None))
                groups[item["group"]].append(item)
        if len(groups)!=14 or sum(map(len,groups.values()))!=len(days)*118:
            raise ValueError("Missing slots")
        results = {k:summarize(v,days,b) for k,v in groups.items()}
        report[mode] = dict(groups=results,freezes=freezes)
        print(mode,len(freezes),sum(v["pairs"] for v in results.values()),results["5m/H3"].get("alignment"))
    # Separate descriptive reference only: the source spans more dates and
    # need not share the same entries. Do not infer a paired improvement.
    report["original_scope"] = "unpaired_all_original_sessions"
    originals = defaultdict(list)
    for r in raw:
        if r["label"]!=int(r["net"]>0) or r["train_last_position"]>=r["position"]-10:
            raise ValueError("Original label or purge")
        originals[r["group"]+"/H"+str(r["horizon"])].append(r)
    report["original"] = {g:dict(n=len(v),days=len({r["session"] for r in v}),
        brier=float(np.nanmean(daily(v,[(r["p0"]-r["label"])**2 for r in v],sorted({r["session"] for r in v})))))
        for g,v in originals.items()}
    (folder/"metrics.json").write_text(encode(report),encoding="utf8")


if __name__=="__main__":
    main(Path(sys.argv[1]))
