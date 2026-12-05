"""Compare cached intraday refresh cadences on matched decisions and dates."""
import argparse
import hashlib
import json
from datetime import datetime, time, timedelta, timezone
from time import perf_counter
import tracemalloc

import numpy as np

from train_probabilistic_core_v1 import WORK, PRIOR, ordinary_band, old
from market.services.probabilistic_core import InstrumentConfig, legal_passive_price
from decimal import Decimal

SLOTS = tuple(range(5, 270, 5))
CADENCES = (5, 10, 15)
METRICS = ("mae_twd", "pinball10_twd", "pinball90_twd", "coverage80",
           "touch_brier", "penetration_brier", "reference_change_twd")
PROTOCOL = {
    "track": "historical_reconstructed_development",
    "reference": "legal passive limit at empirical remaining-low median",
    "pooling": "same or adjacent 5-minute continuous slots, square-root remaining-time scaling, equal weight per date; separate closing auction",
    "cutoff": "first 5, 10 or 15 minutes after open, then each cadence",
    "evaluation": "equal weight per date; same 09:15–13:25 snapshots; carry forecasts between updates",
    "boundary": "strictly future positive-volume bars; 13:25–13:29 simulated quotes excluded, verified 13:30 closing auction included",
    "bootstrap": "seed 2330; 1000 moving 20-date blocks sampled within each validation fold",
    "purge_sessions": 10,
}
OUT = WORK / "core-v2"


def minute_paths(adapter, cohort, sessions, daily, minutes, cash):
    paths = []
    for row in cohort:
        pos = row["pos"]
        day, prior = sessions[pos], sessions[pos-1]
        origin = datetime.combine(day, time(9), adapter.market_timezone)
        bars = {int((bar.started_at-origin).total_seconds()/60):bar for bar in minutes[day]}
        if not all(slot in bars for slot in range(265)):
            continue
        current = {m:float(bars[m-1].close) for m in SLOTS}
        auction=bars.get(270)
        if not auction or not auction.volume_lots>0 or not (
            auction.open==auction.high==auction.low==auction.close==daily[day].close
        ):
            continue
        lows=[float(auction.close),*[float(bars[m].low) if bars[m].volume_lots>0 else np.inf
                                     for m in range(264,-1,-1)]]
        low = np.minimum.accumulate(
            lows
        )[::-1]
        resolved={m:float(low[m]) for m in SLOTS}
        action = cash.get(day)
        ref = daily[prior].close-(action.cash_per_old_share if action else 0)
        paths.append((pos,day.isoformat(),ref,current,resolved))
    return paths


def distributions(train):
    by_slot = {m:np.array([(low[m]/price[m]-1)/np.sqrt(266-m)
                          for _,_,_,price,low in train]) for m in SLOTS[:-1]}
    output={}
    for m in by_slot:
        neighbors=[series for n,series in by_slot.items() if abs(m-n)<=5]
        # Every training date supplies the same number of aligned scenarios.
        distribution=np.sort(np.concatenate(neighbors)*np.sqrt(266-m))
        output[m]=(distribution,np.quantile(distribution,[.1,.5,.9]))
    auction=np.sort([low[265]/price[265]-1 for _,_,_,price,low in train])
    output[265]=(auction,np.quantile(auction,[.1,.5,.9]))
    return output


def forecast(config, ref, current, model):
    distribution,quantiles=model
    limits=(quantiles+1)*current
    level=legal_passive_price(config,Decimal(str(limits[1])),Decimal(str(current)),ref)
    if level is None:
        return None
    threshold=float(level)/current-1
    touch=np.searchsorted(distribution,threshold+1e-12,side="right")/len(distribution)
    strict=np.searchsorted(distribution,threshold-1e-12,side="left")/len(distribution)
    return limits,float(level),touch,strict


def evaluate(config, test, model, cadence):
    updates=tuple(m for m in SLOTS if m%cadence==0)
    result={}
    for _,day,ref,prices,actual in test:
        values=[]
        previous=None
        predictions={m:forecast(config,ref,prices[m],model[m]) for m in updates}
        for m in SLOTS:
            if m<15:
                continue
            active=m-m%cadence
            prediction=predictions[active]
            if prediction is None:
                continue
            (lo,mid,hi),level,touch,strict=prediction
            low=actual[m]
            values.append([abs(low-mid),max(.1*(low-lo),-.9*(low-lo)),
                           max(.9*(low-hi),-.1*(low-hi)),lo<=low<=hi,
                           (touch-(low<=level))**2,(strict-(low<level))**2,
                           abs(level-previous) if previous is not None else np.nan])
            previous=level
        result[day]=np.asarray(values,dtype=float).reshape((-1,len(METRICS)))
    return result


def summary(rows):
    if not rows:
        return {"dates":0,"paired_snapshots":0}
    means=np.asarray([np.nanmean(row,axis=0) for row in rows if len(row)])
    return {"dates":len(means),"paired_snapshots":sum(map(len,rows)),
            **{name:float(value) for name,value in zip(METRICS,np.nanmean(means,axis=0))}}


def bootstrap(folds, cadence):
    rng=np.random.default_rng(2330)
    effects=[np.array([np.nanmean(a[:,0]-b[:,0]) for a,b in zip(fold[5],fold[cadence])])
             for fold in folds if fold[5]]
    effects=[effect for effect in effects if len(effect)>=20]
    if not effects:
        return None
    samples=[]
    for _ in range(1000):
        groups=[]
        for effect in effects:
            starts=rng.integers(0,len(effect)-19,size=(len(effect)+19)//20)
            groups.append(np.concatenate([effect[i:i+20] for i in starts])[:len(effect)])
        samples.append(np.mean(np.concatenate(groups)))
    return np.quantile(samples,[.025,.975]).tolist()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--export-deployment",action="store_true")
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True)
    protocol_path=OUT/"intraday-cadence-auction-protocol.json"
    if protocol_path.exists():
        assert json.loads(protocol_path.read_text(encoding="utf-8"))==PROTOCOL
    else:
        protocol_path.write_text(json.dumps(PROTOCOL,indent=2),encoding="utf-8")
    base=json.loads(PRIOR.read_text(encoding="utf-8"))
    adapter=old.MARKET
    sessions,daily,minutes,index,_,proof=adapter.load_market(old.archive.OOS_DATA_END,datetime.now(timezone.utc))
    assert all(proof[key]==base["source_proofs"][key] for key in
               ("daily_sha256","minute_sha256","corporate_action_coverage_sha256"))
    cash,unknown=adapter.load_actions(sessions,datetime.now(timezone.utc))
    cohort=old.cohort(adapter,sessions,daily,minutes,index,cash,unknown,[])
    assert len(cohort)==base["eligible_dates"]
    config=InstrumentConfig(adapter.stock_id,"TWSE",price_band=ordinary_band)
    paths=minute_paths(adapter,cohort,sessions,daily,minutes,cash)
    if args.export_deployment:
        # Freeze the last already-evaluated fold, including its ten-session purge.
        # Holdout labels never train this deployment snapshot.
        block=base["blocks"][-1]
        cutoff=next(i for i,d in enumerate(sessions) if d.isoformat()>=block["start"])
        train=[row for row in paths if row[0]<cutoff-10]
        model=distributions(train)
        values={str(m):{"low":dist.tolist(),"quantiles":q.tolist()} for m,(dist,q) in model.items()}
        result={"schema":"core-v2-5m-empirical-v1","symbol":adapter.stock_id,"market":config.market,
                "trained_at":datetime.now(timezone.utc).isoformat(),"training_dates":len(train),
                "train_last_date":train[-1][1],"final_validation_start":block["start"],
                "protocol":PROTOCOL,"source_proofs":proof,"slots":values}
        raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        path=OUT/"intraday-5m-research-model-v1.json"
        with path.open("xb") as stream:
            stream.write(raw)
        print(json.dumps({"model_sha256":hashlib.sha256(raw).hexdigest(),"training_dates":len(train),
                          "last_training_date":train[-1][1],"slots":len(values)}))
        return
    folds=[]
    resources={cadence:{"evaluation_seconds":0,"peak_python_bytes":0} for cadence in CADENCES}
    paired_folds=[]
    for block in base["blocks"]:
        cutoff=next(i for i,d in enumerate(sessions) if d.isoformat()>=block["start"])
        train=[row for row in paths if row[0]<cutoff-10]
        test=[row for row in paths if block["start"]<=row[1]<=block["end"]]
        model=distributions(train)
        variants={}
        for cadence in CADENCES:
            tracemalloc.start()
            start=perf_counter()
            variants[cadence]=evaluate(config,test,model,cadence)
            resources[cadence]["evaluation_seconds"]+=perf_counter()-start
            resources[cadence]["peak_python_bytes"]=max(resources[cadence]["peak_python_bytes"],
                                                        tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
        paired={cadence:[] for cadence in CADENCES}
        for _,day,_,_,_ in test:
            # All legal-limit failures invalidate that day's matched comparison.
            if all(len(variants[c][day])==len(SLOTS)-2 for c in CADENCES):
                for cadence in CADENCES:
                    paired[cadence].append(variants[cadence][day])
        paired_folds.append(paired)
        folds.append({"fold":block["fold"],"training_dates":len(train),"test_dates":len(test),
                      "results":{c:summary(paired[c]) for c in CADENCES}})
    result={"protocol":PROTOCOL,"source_proofs":proof,"source_cohort_dates":len(cohort),
            "eligible_complete_dates":len(paths),"nominal_slots":len(SLOTS),
            "last_slot":"13:25","last_slot_status":"verified_auction_print_required",
            "folds":folds,"resources":resources,"network_requests":0,
            "aggregate":{c:summary([row for fold in paired_folds for row in fold[c]]) for c in CADENCES},
            "paired_mae_delta_5_minus":{c:bootstrap(paired_folds,c) for c in CADENCES[1:]}}
    (OUT/"intraday-cadence-auction-result.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(result["aggregate"]))


if __name__=="__main__":
    main()
