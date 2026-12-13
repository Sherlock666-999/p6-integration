"""Isolated out-of-fold CORE observations with actual economic labels."""
from collections import Counter
from datetime import datetime, time, timezone
from decimal import Decimal
import hashlib
import json
from time import perf_counter

import run_core_v2_intraday as cadence
from train_probabilistic_core_v1 import (
    WORK, PRIOR, InstrumentConfig, historical_buy_cash, historical_sale_cash,
    intraday_forecast, make_sets, research_adapter, opening_forecast, ordinary_band,
    transported_limit, transported_net,
)

DEST=WORK/"npa-historical-bootstrap"/"core-replay-v1.json"


def main():
    if DEST.exists():
        raise SystemExit("Historical replay already exists.")
    old=research_adapter()
    started=perf_counter()
    now=datetime.now(timezone.utc)
    baseline=json.loads(PRIOR.read_bytes())
    adapter=old.MARKET
    sessions,daily,minutes,index,_,proof=adapter.load_market(old.archive.OOS_DATA_END,now)
    for key in ("calendar_sha256","daily_sha256","minute_sha256","corporate_action_coverage_sha256"):
        if proof[key]!=baseline["source_proofs"][key]:
            raise ValueError(f"Existing market evidence changed: {key}")
    cash,unknown=adapter.load_actions(sessions,now)
    cohort=old.cohort(adapter,sessions,daily,minutes,index,cash,unknown,[])
    if len(cohort)!=baseline["eligible_dates"]:
        raise ValueError("Existing market cohort changed")
    config=InstrumentConfig(adapter.stock_id,"TWSE",price_band=ordinary_band)
    buy,sell=old.archive.policy.BUY_PROFILE,old.archive.PROFILE
    opening,intraday=make_sets(config,adapter,cohort,sessions,daily,minutes,cash,buy,sell)
    research_paths={}
    paths=cadence.minute_paths(adapter,cohort,sessions,daily,minutes,cash,research_paths=research_paths)
    by_day={key:{row["pos"]:row for row in records} for key,records in {"opening":opening,**intraday}.items()}
    five_by_pos={row[0]:row for row in paths}
    rows=[]
    coverage=Counter()

    def record(group,position,cutoff,price,probabilities,outcomes,training_last):
        coverage[group,"quoted"]+=price is not None
        if price is None:
            return
        coverage[group,"entered"]+=any(outcome is not None for outcome in outcomes.values())
        for horizon,net in outcomes.items():
            if net is None:
                continue
            coverage[group,f"mature_{horizon}"]+=1
            p=probabilities[horizon]["win_probability"]
            if p is None:
                continue
            rows.append(dict(track="historical_reconstructed",market="TWSE",symbol=config.symbol,group=group,
                horizon=int(horizon),slot=cutoff.isoformat(),position=position,
                session=sessions[position].isoformat(),exit_session=sessions[position+int(horizon)-1].isoformat(),
                train_last_position=training_last,entry_price=float(price),p0=p,label=int(net>0),net=float(net)))

    for start in range(100,len(cohort),50):
        test_positions=[entry["pos"] for entry in cohort[start:start+50]
                        if sessions[entry["pos"]].isoformat()<="2026-11-09"]
        if not test_positions:
            break
        floor=test_positions[0]-10
        training={key:[row for row in by_pos.values() if row["pos"]<floor] for key,by_pos in by_day.items()}
        five_train=[row for row in paths if row[0]<floor]
        five_model=cadence.distributions(five_train)
        curves=cadence.fit_return_curves(config,five_train,research_paths,sessions,daily,cash,buy,sell)
        for pos in test_positions:
            day=sessions[pos]
            opening_row=by_day["opening"].get(pos)
            if opening_row:
                forecast=opening_forecast(Decimal(opening_row["reference"]),training["opening"])
                for group,stamp in (("evening",datetime.combine(sessions[pos-1],time(20),adapter.market_timezone)),
                                    ("preopen",datetime.combine(day,time(8,45),adapter.market_timezone))):
                    coverage[group,"forecasts"]+=1
                    record(group,pos,stamp,daily[day].open,forecast["returns"],opening_row["returns"],
                           training["opening"][-1]["pos"])
            for slot in intraday:
                row=by_day[slot].get(pos)
                if not row:
                    continue
                coverage[slot,"forecasts"]+=1
                current,reference=Decimal(row["current"]),Decimal(row["reference"])
                def net(item,ratio,h):
                    return transported_net(item,ratio,h,config,buy)
                forecast=intraday_forecast(config,current,reference,training[slot],net,
                      scenario_limit=lambda item,ratio:transported_limit(item,ratio,config))
                limit=forecast["reference_buy"]
                outcomes={str(h):net(row,Decimal(str(limit))/current-1,h) if limit is not None else None for h in (3,5)}
                if limit is not None and Decimal(row["low"])<Decimal(str(limit)):
                    coverage[slot,"strict"]+=1
                record(slot,pos,datetime.combine(day,time.fromisoformat(slot),adapter.market_timezone),limit,
                       forecast["returns"],outcomes,training[slot][-1]["pos"])
            data=five_by_pos.get(pos)
            if not data:
                continue
            _,key,reference,current,_=data
            labels,future=research_paths[key]
            sales=historical_sale_cash(pos,labels,sessions,daily,cash,sell)
            from datetime import timedelta
            start_at=datetime.combine(day,time(9),adapter.market_timezone)
            for m in cadence.SLOTS:
                group="5m"
                coverage[group,"forecasts"]+=1
                value=cadence.forecast(config,reference,current[m],five_model[m])
                if not value:
                    continue
                coverage[group,"quoted"]+=1
                if future[m]>=value[1]:
                    continue
                coverage[group,"quoted"]-=1
                coverage[group,"strict"]+=1
                limit=Decimal(str(value[1]))
                cost=historical_buy_cash(day,limit,buy)
                record(group,pos,start_at+timedelta(minutes=m,seconds=24),limit,
                       cadence.conditionals(curves[m],limit,current[m]),
                       {h:amount/cost-1 for h,amount in sales.items()},five_train[-1][0])
        print(f"Replayed {sessions[test_positions[0]]}–{sessions[test_positions[-1]]}; labels={len(rows)}",flush=True)
    summed={key:{state:count for (name,state),count in coverage.items() if name==key}
            for key in sorted({key for key,state in coverage})}
    payload=dict(track="historical_reconstructed",strict_pit=False,proof=proof,source_sha256=hashlib.sha256(PRIOR.read_bytes()).hexdigest(),
                 sessions=[d.isoformat() for d in sessions],cohort_days=len(cohort),five_minute_days=len(paths),
                 counts=summed,rows=rows,requests=0,seconds=perf_counter()-started)
    DEST.parent.mkdir(parents=True,exist_ok=True)
    with DEST.open("x",encoding="utf-8") as f:
        json.dump(payload,f,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    print(json.dumps({k:v for k,v in payload.items() if k not in {"proof","sessions","rows"}}))


if __name__=="__main__":
    main()
