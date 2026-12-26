"""One-pass expanding walk-forward P0-P3 replay using local daily paths."""
from __future__ import annotations
import json, sys, math
from pathlib import Path
from collections import defaultdict
import numpy as np
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from engine import Panel,grid,floor_tick,buy,sell
from sources import STOCKS
from validate import metrics as old_metrics
from run import block_ci,matured_before

YEARS=(2024,2025,2026);HORIZONS=(3,5); LAMBDA=.5

def strict_penetrates(low,limit):
    return np.asarray(low)<np.asarray(limit)

def cvar95(loss,w):
    loss=np.maximum(np.asarray(loss,float),0);w=np.asarray(w,float)
    if w.sum()<=0:return 0.0
    w=w/w.sum();idx=np.argsort(-loss);left=.05;total=0.0
    for j in idx:
        take=min(left,w[j]);total+=take*loss[j];left-=take
        if left<=1e-12:break
    return total/.05 if left<.05 else float(np.sum(w*loss))

def training_distribution(p,ids,i):
    X=np.asarray([p.x[j] for j in ids],float); query=np.asarray(p.x[i],float)
    mu=X.mean(0);sd=np.maximum(X.std(0),1e-7)
    z=np.clip((X-mu)/sd,-3,3);q=np.clip((query-mu)/sd,-3,3)
    kernel=np.exp(-np.mean((z-q)**2,axis=1))
    w=.5/len(ids)+.5*kernel/max(kernel.sum(),1e-12)
    return w

def evaluate_actions(p,ids,i,h):
    ref=float(p.close[i-1]);prices=grid(ref,ref*.90)
    hist_ref=p.close[ids]
    mapped=floor_tick(prices[:,None]/ref*hist_ref[None,:])
    floor=floor_tick(hist_ref*.90)
    mapped=np.maximum(mapped,floor[None,:])
    hit=strict_penetrates(p.lo[ids][None,:],mapped)
    entry=np.minimum(p.op[ids][None,:],mapped)
    cash=np.array([p.payout(int(j),h) for j in ids])[None,:]
    net=cash/buy(entry)-1
    w=training_distribution(p,ids,i)
    p_hit=hit@w
    joint=(hit*(net>0))@w
    ev=(hit*net)@w
    mean=np.divide(ev,p_hit,out=np.zeros_like(ev),where=p_hit>1e-12)
    tail=np.array([cvar95(np.maximum(0,-net[k]),w*hit[k]) if hit[k].any() else 0.0 for k in range(len(prices))])
    utility=ev-LAMBDA*p_hit*tail
    choices={
        "P1":(joint,lambda v:v>0),
        "P2":(ev,lambda v:v>0),
        "P3":(utility,lambda v:v>0),
    }
    out={}
    for name,(score,gate) in choices.items():
        k=int(np.argmax(score))
        if gate(score[k]):
            out[name]={"price":float(prices[k]),"pred_penetration":float(p_hit[k]),
                "pred_joint_profit":float(joint[k]),"pred_ev_per_order":float(ev[k]),
                "pred_net_if_hit":float(mean[k]),"pred_cvar95_if_hit":float(tail[k]),
                "utility":float(utility[k]),"objective":float(score[k])}
        else:out[name]=None
    actual_hit=strict_penetrates(p.lo[i],prices)
    out["_diagnostic"]={"discount_bps":(1-prices/ref)*10000,
                        "predicted_penetration":p_hit,
                        "actual_strict_penetration":actual_hit.astype(float)}
    return out

def portfolio_run(p,orders,start,end,h,open_entry=False):
    cash=1e7;nav=[cash];daily=[];trades=[];offers=0;offer_prob=[];position=None;held_days=0
    for i in range(start,end):
        day=p.dates[i]
        if position is not None and i>position["entry_i"]:
            cash+=1000*p.div[i]
        if position is not None and i==position["exit_i"]:
            cash+=sell(p.close[i]);trades.append({"date":p.dates[position["entry_i"]],"net":p.payout(position["entry_i"],h)/position["cost"]-1,"entry_cost":position["cost"],"exit_i":i})
            position=None
        if position is None and i in orders and i+h<=end and p.ok[i:i+h].all():
            o=orders[i];offers+=1
            hit=open_entry or bool(strict_penetrates(p.lo[i],o["price"]))
            offer_prob.append((float(o.get("pred_penetration",1.0)),float(hit)))
            if hit:
                px=float(p.op[i] if open_entry else min(p.op[i],o["price"]))
                cost=float(buy(px))
                if cost<=cash:
                    cash-=cost;position={"entry_i":i,"exit_i":i+h-1,"cost":cost}
                    held_days+=h
        marked=cash+(1000*p.close[i] if position is not None else 0)
        nav.append(marked)
        daily.append((day,marked/nav[-2]-1))
    v=np.asarray(nav,float);dr=np.asarray([x[1] for x in daily],float)
    dd=float((1-v/np.maximum.accumulate(v)).max()) if len(v) else 0.0
    avg=float(np.mean(dr)) if len(dr) else 0.0;sd=float(np.std(dr,ddof=1)) if len(dr)>1 else 0.0
    down=float(np.sqrt(np.mean(np.minimum(dr,0)**2))) if len(dr) else 0.0
    growth=(v[-1]/v[0])**(252/max(1,len(dr)))-1 if len(dr) else 0.0
    bench=[]
    for k,(d,_) in enumerate(daily,1):
        prev_i=start+k-2
        prev_day=p.dates[prev_i] if prev_i>=0 else d
        bench.append(p.mkt[d]/p.mkt[prev_day]-1 if d in p.mkt and prev_day in p.mkt and p.mkt[prev_day] else 0.0)
    bench=np.asarray(bench,float)
    alpha=float(np.linalg.lstsq(np.c_[np.ones(len(bench)),bench],dr,rcond=None)[0][0]*252) if len(bench)>1 else None
    rr=np.array([t["net"] for t in trades],float)
    pf=float(rr[rr>0].sum()/(-rr[rr<0].sum())) if np.any(rr<0) else None
    cost_sensitivity={}
    for bps in (0,5,10,20):
        adj=rr-bps/10000
        cost_sensitivity[str(bps)]={"extra_cost_bps_round_trip":bps,"mean_net_per_fill":float(adj.mean()) if len(adj) else None,
            "win_rate":float(np.mean(adj>0)) if len(adj) else None,
            "profit_factor":float(adj[adj>0].sum()/(-adj[adj<0].sum())) if np.any(adj<0) else None}
    # Bootstrap the date-clustered per-opportunity return series, retaining
    # no-fill and no-trade dates as zero outcomes instead of dropping them.
    ev_dates={d:0.0 for d,_ in daily}
    for t in trades:ev_dates[t["date"]]=float(t["net"])
    op=np.asarray(offer_prob,float) if offer_prob else np.empty((0,2))
    return {"offers":offers,"assumed_fills":len(rr),"penetration_rate":len(rr)/offers if offers else None,
        "win_rate":float(np.mean(rr>0)) if len(rr) else None,"mean_profit":float(rr[rr>0].mean()) if np.any(rr>0) else None,
        "mean_loss":float(rr[rr<0].mean()) if np.any(rr<0) else None,"worst_trade":float(rr.min()) if len(rr) else None,
        "best_trade":float(rr.max()) if len(rr) else None,"ev_per_fill":float(rr.mean()) if len(rr) else None,
        "ev_per_order":float(rr.sum()/offers) if offers else None,"profit_factor":pf,"sharpe":math.sqrt(252)*avg/sd if sd>0 else None,
        "sortino":math.sqrt(252)*avg/down if down>0 else None,"calmar":growth/dd if dd>0 else None,"mdd":dd,
        "cvar5_daily":float(np.mean(np.sort(dr)[:max(1,int(math.ceil(.05*len(dr))))])) if len(dr) else None,
        "alpha":alpha,"daily_mean":avg,"daily_vol":sd,"capital_days":held_days,
        "head5_trade_share":float(np.sort(np.maximum(rr,0))[-5:].sum()/np.maximum(rr,0).sum()) if len(rr) and np.maximum(rr,0).sum()>0 else None,
        "ev_block_bootstrap_20d_daily_signal":block_ci(ev_dates),"cost_sensitivity":cost_sensitivity,
        "offered_order_penetration_calibration":{"n":len(op),"predicted_mean":float(op[:,0].mean()) if len(op) else None,
            "observed_strict_penetration":float(op[:,1].mean()) if len(op) else None,
            "brier":float(np.mean((op[:,0]-op[:,1])**2)) if len(op) else None},
        "non_overlapping":True,"label":"historical_reconstructed_development"}

def run_one(s):
    p=Panel(s);all_orders={h:{k:{} for k in ("P0","P1","P2","P3","OPEN")} for h in HORIZONS}
    penetration_rows={h:[] for h in HORIZONS}
    fold_meta=[]
    for yr in YEARS:
        start=next((i for i,d in enumerate(p.dates) if d.startswith(str(yr))),None)
        if start is None:continue
        stop=next((i for i,d in enumerate(p.dates) if d>str(yr)+"-12-31"),p.n)
        ids=np.array([i for i in p.trainable if matured_before(i,5,start,10) and p.div[i]==0],dtype=int)
        test=[i for i in range(start,stop) if i in p.x and i+5<=p.n and p.ok[i:i+5].all() and p.div[i]==0]
        if len(ids)<200:continue
        core_predict,_=p.fit(start)
        fold_meta.append({"year":yr,"train_n":len(ids),"train_last_label_exit":p.dates[int(ids[-1])+4],"test_n":len(test),"test_first":p.dates[start],"test_last":p.dates[stop-1],"purge_sessions":10})
        for i in test:
            try: core_order,_,_=core_predict(i)
            except (ValueError,IndexError,np.linalg.LinAlgError):core_order=None
            for h in HORIZONS:
                if core_order:
                    co=core_order[str(h)];ev=float(co["mean"]*core_order["penetration"])
                    if ev>0:all_orders[h]["P0"][i]={"price":core_order["price"],"pred_penetration":core_order["penetration"],"pred_ev_per_order":ev}
                pred=evaluate_actions(p,ids,i,h)
                for name,o in pred.items():
                    if name=="_diagnostic":
                        penetration_rows[h].append((p.dates[i],o))
                        continue
                    if o is not None:all_orders[h][name][i]=o
                all_orders[h]["OPEN"][i]={"price":float(p.op[i]),"pred_penetration":1.0,"pred_ev_per_order":None}
    all_results={"training_and_test_blocks":fold_meta,"stocks":s,"horizons":{}}
    for h in HORIZONS:
        out={}
        # Candidate prices on a date are one dependent scenario family, not
        # separate market samples. First average within date and discount band.
        band_edges=(50,100,200,300,500,700,1000)
        band_names=("0-50","50-100","100-200","200-300","300-500","500-700","700-1000","1000+")
        per_date=defaultdict(lambda:defaultdict(list))
        for day,diag in penetration_rows[h]:
            for dis,pred,actual in zip(diag["discount_bps"],diag["predicted_penetration"],diag["actual_strict_penetration"]):
                idx=int(np.digitize(dis,band_edges));per_date[band_names[idx]][day].append((float(pred),float(actual)))
        calibration={}
        for band,byday in per_date.items():
            vals=[]
            for day,pairs in byday.items():
                a=np.asarray(pairs,float);vals.append((float(a[:,0].mean()),float(a[:,1].mean()),float(np.mean((a[:,0]-a[:,1])**2))))
            a=np.asarray(vals,float)
            calibration[band]={"dates":len(vals),"candidate_actions":sum(len(x) for x in byday.values()),
                "mean_predicted_penetration":float(a[:,0].mean()),"observed_strict_penetration":float(a[:,1].mean()),
                "date_equal_brier":float(a[:,2].mean())}
        out["penetration_probability_by_discount_band"]=calibration
        out["NO_TRADE"]={"offers":0,"assumed_fills":0,"penetration_rate":None,"win_rate":None,"ev_per_fill":None,"ev_per_order":0.0,"sharpe":None,"sortino":None,"calmar":None,"mdd":0.0,"alpha":0.0,"capital_days":0,"selection_count":0,"label":"cash_baseline_not_hedge_evidence"}
        for name,book in all_orders[h].items():
            out[name]=portfolio_run(p,book,next(i for i,d in enumerate(p.dates) if d.startswith("2024")),p.n,h,open_entry=name=="OPEN") if fold_meta else {}
            if name!="OPEN" and book:
                out[name]["mean_predicted_penetration"] = float(np.mean([o["pred_penetration"] for o in book.values()]))
                out[name]["mean_predicted_ev_per_order"] = float(np.mean([o.get("pred_ev_per_order",0) for o in book.values()]))
            out[name]["selection_count"]=len(book)
        all_results["horizons"][str(h)]=out
    return all_results

def main():
    out={"protocol_hash":__import__("hashlib").sha256((HERE/"protocol.md").read_bytes()).hexdigest(),"label":"historical_reconstructed_development","risk_lambda":LAMBDA,"stocks":{}}
    for s in STOCKS:
        out["stocks"][s]=run_one(s)
        print(s,{h:{k:v.get("assumed_fills") for k,v in z.items()} for h,z in out["stocks"][s]["horizons"].items()},flush=True)
    (HERE/"strategy-results.json").write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False,default=float),encoding="utf-8")
    print("saved",HERE/"strategy-results.json")
if __name__=="__main__":main()
