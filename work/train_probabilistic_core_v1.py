"""Build empirical opening and intraday models on the existing development dates."""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date,datetime,time,timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from statistics import mean,median

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.services.probabilistic_core import (InstrumentConfig, opening_forecast, intraday_forecast,
                                                 legal_passive_price, is_future_minute)


def research_adapter():
    """Only full offline runs need the private evidence and fee adapter."""
    try:
        import run_predictability_audit_v1 as old
    except ModuleNotFoundError as error:
        if error.name != "run_predictability_audit_v1":
            raise
        raise RuntimeError("Missing local research adapter: run_predictability_audit_v1") from None
    return old


CHECKPOINTS=("09:05","10:30","12:00","13:00")
PRIOR=WORK/"predictability-audit-v1-7cd1f4678c02/result.json"
OUT=WORK/"probabilistic-core-v1"


def ordinary_band(reference):
    return reference*Decimal(".9"),reference*Decimal("1.1")


@lru_cache(maxsize=160000)
def historical_buy_cash(entry,price,buy_profile):
    return float(research_adapter().v1.compute_buy_cash(price,1000,trade_date=entry,unit="board",profile=buy_profile)["cash"])


def transported_limit(row, relative_limit, config):
    current=Decimal(row["current"])
    return legal_passive_price(config,current*(Decimal(1)+Decimal(str(relative_limit))),current,
                               Decimal(row["reference"]))


def transported_net(row, relative_limit, horizon, config, buy_profile):
    amount=row["sell_cash"].get(str(horizon))
    if amount is None:
        return None
    price=transported_limit(row,relative_limit,config)
    if price is None or Decimal(row["low"])>=price:
        return None
    return amount/historical_buy_cash(date.fromisoformat(row["entry_date"]),price,buy_profile)-1


def historical_sale_cash(entry_index, labels, sessions, daily, cash, sell_profile):
    result={}
    for horizon in (3,5):
        if f"net_h{horizon}" not in labels:
            continue
        span=sessions[entry_index:entry_index+horizon]
        entitled=sum((cash[day].cash_per_old_share for day in span[1:] if day in cash), Decimal(0))
        exit_date=span[-1]
        proceeds=research_adapter().v1.compute_sell_cash(daily[exit_date].close,1000,trade_date=exit_date,
                                          unit="board",profile=sell_profile)["cash"]
        result[str(horizon)]=float(proceeds+1000*entitled)
    return result


def make_sets(config,adapter,data,sessions,daily,minutes,cash,buy_profile,sell_profile):
    opening=[]; intraday=defaultdict(list)
    for d in data:
        i=d["pos"]; entry=sessions[i]; signal=sessions[i-1]
        action=cash.get(entry)
        reference=daily[signal].close-(action.cash_per_old_share if action else 0)
        labels=d["labels"]
        if labels["open_gap"] is not None:
            opening.append(dict(pos=i,date=entry.isoformat(),gap=labels["open_gap"],reference=str(reference),
                                returns={str(h):labels.get(f"net_h{h}") for h in (3,5)}))
        bars=minutes[entry]
        sell=historical_sale_cash(i,labels,sessions,daily,cash,sell_profile)
        for slot in CHECKPOINTS:
            cutoff=datetime.combine(entry,time.fromisoformat(slot),adapter.market_timezone)
            held=[b for b in bars if is_future_minute(b.started_at,cutoff) and b.volume_lots>0]
            previous=[b for b in bars if b.started_at<cutoff]
            if not held or not previous:
                continue
            current=previous[-1].close
            low=min(b.low for b in held)
            intraday[slot].append(dict(pos=i,date=entry.isoformat(),entry_date=entry.isoformat(),
                                      current=str(current),reference=str(reference),low=str(low),
                                      relative_low=float(low/current-1),sell_cash=sell))
    return opening,dict(intraday)


def binary_quality(pairs):
    from run_predictability_audit_v1 import binary_metrics
    from math import log
    if not pairs:
        return {"samples":0}
    prob, label=zip(*pairs)
    metrics=binary_metrics(label,prob)
    metrics["samples"]=len(pairs)
    # Fixed before observing validation outcomes, evaluated on the same pairs.
    metrics["brier_baseline_fixed_50"]=.25
    metrics["brier_skill_vs_fixed_50"]=1-metrics["brier"]/.25
    metrics["log_loss"]=-mean(y*log(max(1e-8,p))+(1-y)*log(max(1e-8,1-p)) for p,y in pairs)
    rate=mean(label)
    baseline=rate*(1-rate)
    metrics["brier_skill_vs_test_climatology"]=1-metrics["brier"]/baseline if baseline else None
    return metrics


def price_quality(rows):
    if not rows:
        return {"samples":0}
    errors=[abs(y-q["p50"]) for y,q in rows]
    return {"samples":len(rows),"mae":mean(errors),"median_ae":median(errors),
            "coverage80":mean(q["p10"]<=y<=q["p90"] for y,q in rows),
            "width80":mean(q["p90"]-q["p10"] for y,q in rows),
            "pinball":{k:mean(max(a*(y-q[k]),(a-1)*(y-q[k])) for y,q in rows)
                       for k,a in (("p10",.1),("p50",.5),("p90",.9))}}


def validate(config,opening,intraday,boundaries,buy_profile):
    records=[]
    for f in boundaries:
        start,end=f["start"],f["end"]
        cutoff=next(r["pos"] for r in opening if r["date"]>=start)
        for task,rows in {"opening":opening,**intraday}.items():
            train=[r for r in rows if r["pos"]<cutoff-10]
            test=[r for r in rows if start<=r["date"]<=end]
            assert train and max(r["pos"]+4 for r in train)<cutoff
            price=[]; touch=[]; probs=defaultdict(list); downside=defaultdict(list)
            for r in test:
                if task=="opening":
                    forecast=opening_forecast(Decimal(r["reference"]),train)
                    price.append((r["gap"],forecast["opening_gap_quantiles"]))
                    realized=r["returns"]
                else:
                    predictor=lambda item,ratio,h: transported_net(item,ratio,h,config,buy_profile)
                    forecast=intraday_forecast(config,Decimal(r["current"]),Decimal(r["reference"]),train,predictor,
                        scenario_limit=lambda item,ratio: transported_limit(item,ratio,config))
                    level=forecast["reference_buy"]
                    # Evaluate observed touch separately from strict assumed entry.
                    if level is None:
                        continue
                    touch.append((forecast["touch_probability"],int(Decimal(r["low"])<=Decimal(str(level)))))
                    price.append((float(r["low"]),forecast["remaining_low_quantiles"]))
                    realized={str(h):predictor(r,Decimal(str(level))/Decimal(r["current"])-1,h) for h in (3,5)}
                for h in ("3","5"):
                    outcome=realized.get(h)
                    dist=forecast["returns"][h]
                    if outcome is not None and dist["win_probability"] is not None:
                        probs[h].append((dist["win_probability"],int(outcome>0)))
                        downside[h].append(abs(max(0,-outcome)-dist["downside"]))
            records.append(dict(fold=f["fold"],task=task,training_dates=len(train),validation_dates=len(test),
                                price=price_quality(price),touch=binary_quality(touch),
                                wins={h:binary_quality(probs[h]) for h in ("3","5")},
                                downside_mae={h:mean(downside[h]) if downside[h] else None for h in ("3","5")}))
            print("validated",f["fold"],task,len(train),len(test),flush=True)
    return records


def build_opening_comparison():
    """Use the original labelled dates and verified T-1 OHLC, without refitting V1."""
    from market.services.probabilistic_opening import VERSION, features, compare_folds
    from market.services.probabilistic_registry import digest

    old=research_adapter()
    raw=(OUT/"2330-empirical-v1.json").read_bytes()
    base=json.loads(raw)
    version=hashlib.sha256(raw).hexdigest()
    if version!=json.loads((OUT/"2330-validation-v1.json").read_bytes())["model_sha256"]:
        raise ValueError("Unverified base model")
    a=old.archive
    now=datetime.now(timezone.utc)
    last=date.fromisoformat(base["last_label_date"])
    sessions,sources=a.reviewed_sessions(WORK,a.WARMUP_START,last,now)
    daily={}
    for start,end in a.date_windows(a.WARMUP_START,last,365):
        daily.update(a.entry.daily_rows(WORK,[d for d in sessions if start<=d<=end],now))
    if (a.sha([sources,[d.isoformat() for d in sessions]])!=base["source_proofs"]["calendar_sha256"]
            or a.sha([list(daily[d].row()) for d in sessions])!=base["source_proofs"]["daily_sha256"]):
        raise ValueError("Original development calendar or daily archive changed")
    rows=[]
    for item in base["opening"]:
        i=item["pos"]
        if i<1 or sessions[i].isoformat()!=item["date"] or abs(
                float(daily[sessions[i]].open/Decimal(item["reference"])-1)-item["gap"])>1e-12:
            raise ValueError("Opening label does not match official session")
        prior=daily[sessions[i-1]]
        rows.append(dict(pos=i,date=item["date"],gap=item["gap"],
                         x=features((prior.open,prior.high,prior.low,prior.close))))
    folds=compare_folds(rows,json.loads(PRIOR.read_bytes())["blocks"])
    artifact=dict(version=VERSION,base_sha256=version,rows=rows,folds=folds,
                  track="historical_reconstructed_development",last_label_date=base["last_label_date"])
    path=OUT/f"2330-{VERSION}.json"
    if path.exists():
        existing=json.loads(path.read_bytes())
        if existing["sha256"]!=digest(existing["model"]) or digest(artifact)!=digest(
                {k:v for k,v in existing["model"].items() if k!="created_at"}):
            raise ValueError("Existing comparison differs, use a new version")
    else:
        artifact["created_at"]=datetime.now(timezone.utc).isoformat()
        with path.open("x",encoding="utf-8") as f:
            json.dump(dict(model=artifact,sha256=digest(artifact)),f,allow_nan=False)
    print(json.dumps(folds))


def main():
    old=research_adapter()
    v1=old.v1
    OUT.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc)
    adapter=old.MARKET
    baseline=json.loads(PRIOR.read_text(encoding="utf-8"))
    config=InstrumentConfig(adapter.stock_id,"TWSE",price_band=ordinary_band)
    sessions,daily,minutes,index,_,proof=adapter.load_market(old.archive.OOS_DATA_END,now)
    assert all(proof[k]==baseline["source_proofs"][k] for k in ("daily_sha256","minute_sha256","corporate_action_coverage_sha256"))
    cash,unknown=adapter.load_actions(sessions,now)
    cohort=old.cohort(adapter,sessions,daily,minutes,index,cash,unknown,[])
    assert len(cohort)==baseline["eligible_dates"]
    buy_profile=old.archive.policy.BUY_PROFILE
    sell_profile=old.archive.PROFILE
    opening,intraday=make_sets(config,adapter,cohort,sessions,daily,minutes,cash,buy_profile,sell_profile)
    metrics=validate(config,opening,intraday,baseline["blocks"],buy_profile)
    samples={"opening":len(opening),**{key:len(values) for key,values in intraday.items()}}
    snapshot=dict(symbol=config.symbol,market=config.market,model="empirical-date-distribution-v1",
                  track="historical_reconstructed_development",strict_pit=False,trained_at=datetime.now(timezone.utc).isoformat(),
                  source_hash=proof["minute_sha256"],source_proofs=proof,last_label_date=sessions[-1].isoformat(),
                  checkpoints=CHECKPOINTS,samples=samples,opening=opening,intraday=intraday)
    model=OUT/"2330-empirical-v1.json"
    v1.save_json(model,snapshot)
    v1.save_json(OUT/"2330-validation-v1.json",dict(symbol=config.symbol,market=config.market,model_version=snapshot["model"],
                 model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),cohort=len(cohort),samples=samples,
                 track=snapshot["track"],opening_price_unit="relative_return",intraday_price_unit="TWD",
                 bootstrap_independence="date groups and existing forward folds; all historical development",
                 prospective_mature=0,folds=metrics))
    print("Saved",samples,flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["--build-opening-comparison"]:
        build_opening_comparison()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Expected --build-opening-comparison or no arguments")
