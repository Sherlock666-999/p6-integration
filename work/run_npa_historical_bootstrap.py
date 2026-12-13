"""Evaluate private historical NPA evidence without accessing the live forecast ledger."""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter
from zoneinfo import ZoneInfo

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.services import news_probability_adjustment as npa
from market.services.fed_policy_facts import METRIC
import numpy as np

ROOT=WORK/"npa-historical-bootstrap"
PROTOCOL=WORK.parent/"docs/v3/TWSTOCK_CORE_V2_NPA_HISTORICAL_PROTOCOL_V1.md"
TW=ZoneInfo("Asia/Taipei")
BLOCKS=(("2024-03-01","2024-07-31"),("2024-08-01","2024-12-31"),
        ("2025-01-01","2025-08-29"),("2025-09-01","2026-11-09"))
DELAYS=(0,5,15,30)


@dataclass(frozen=True)
class Pair:
    session: str
    exit_session: str
    base: float
    outcome: int
    slot: str


def next_fed_availability(published,sessions,extra_minutes):
    if published.utcoffset() is None:
        raise ValueError("Explicit timezone required")
    floor=published
    if extra_minutes:
        nominal=next_fed_availability(published,sessions,0)
        if nominal is None:
            return None
        floor=nominal+timedelta(minutes=extra_minutes)
    first=bisect_left(sessions,floor.astimezone(TW).date())
    for day in sessions[first:]:
        for starts,ends in ((time(8,30),time(8,45)),(time(19,50),time(20,10))):
            dispatch=datetime.combine(day,starts,TW)
            end=datetime.combine(day,ends,TW)
            while dispatch<end:
                confirmed=max(dispatch+timedelta(minutes=1),floor)
                if published<=dispatch and confirmed<end:
                    return confirmed
                dispatch+=timedelta(minutes=15)
    return None


def prepare_events(items,sessions,delay):
    events=[]
    for item in items:
        if (item["track"]!="historical_reconstructed" or item["precision"]!="minute"
                or (item["market"],item["symbol"])!=("TWSE","2330")):
            raise ValueError("Invalid archive scope")
        released=datetime.fromisoformat(item["published_at"])
        available=next_fed_availability(released,sessions,delay)
        if available:
            events.append((available,released,item["facts"]["value"],item["story_id"]))
    return sorted(events)


def signal_at(cutoff,events,excluded=frozenset()):
    for confirmed,published,value,story in reversed(events):
        if confirmed>cutoff:
            continue
        if story in excluded:
            return npa.Signal(0,0,(),"excluded_historical_story",(0.0,)*4)
        scaled=npa.release_value(METRIC,value,published,cutoff,npa.STRUCTURED_RELEASE_SCALES)
        if scaled:
            macro=tuple(scaled if key==METRIC else 0.0 for key in npa.STRUCTURED_RELEASE_SCALES)
            return npa.Signal(0,0,(story,),story,macro)
        break
    return npa.Signal(0,0,(),"no_historical_feature",(0.0,)*4)


@dataclass(frozen=True)
class Scored:
    pair: Pair
    signal: npa.Signal

    @property
    def base(self):
        return self.pair.base

    @property
    def outcome(self):
        return self.pair.outcome

    @property
    def session(self):
        return self.pair.session


def observations(rows,events,excluded=frozenset()):
    return [Scored(r,signal_at(datetime.fromisoformat(r.slot),events,excluded)) for r in rows]


def counts(rows):
    active=[row for row in rows if row.signal.active]
    return dict(pairs=len(rows),days=len({r.session for r in rows}),news_days=len({r.session for r in active}),
                stories=sorted({story for r in active for story in r.signal.stories}),
                outcomes=sorted({r.outcome for r in active}))


def enough(count,training):
    days,news,stories=(60,20,12) if training else (30,10,6)
    return (count["days"]>=days and count["news_days"]>=news
            and len(count["stories"])>=stories and count["outcomes"]==[0,1])


def probability(row,coefficients):
    if coefficients is None:
        return row.base
    return npa.candidate_probability(row.base,row.signal,coefficients)


def loss(p,y):
    return (p-y)**2,-math.log(max(p if y else 1-p,1e-15))


def score(rows,coefficients):
    per_day=defaultdict(list)
    for row in rows:
        p=probability(row,coefficients)
        per_day[row.session].append((*loss(p,row.outcome),p-row.outcome))
    if not per_day:
        return None
    daily=[tuple(map(mean,zip(*items))) for items in per_day.values()]
    by_bin={}
    weights=npa.weights(rows)
    for row,weight in zip(rows,weights):
        p=probability(row,coefficients)
        bucket=by_bin.setdefault(min(int(p*10),9),[0,0.0,0.0,0.0])
        bucket[0]+=1
        bucket[1]+=weight
        bucket[2]+=weight*p
        bucket[3]+=weight*row.outcome
    return dict(brier=mean(x[0] for x in daily),log_loss=mean(x[1] for x in daily),
                bias=mean(x[2] for x in daily),
                calibration={k:dict(rows=v[0],predicted=v[2]/v[1],observed=v[3]/v[1]) for k,v in by_bin.items()})


def difference_ci(rows,challenger,base,validation_sessions,active_only):
    grouped=defaultdict(list)
    for row in rows:
        if not active_only or row.signal.active:
            y=row.outcome
            grouped[row.session].append((probability(row,challenger)-y)**2-(probability(row,base)-y)**2)
    sample=np.array([mean(grouped[day]) if grouped[day] else np.nan for day in validation_sessions])
    block=20
    if len(sample)<block or np.isfinite(sample).sum()<10:
        return None
    rng=np.random.default_rng(2330)
    res=[]
    for i in range(1000):
        starts=rng.integers(0,len(sample)-block+1,size=math.ceil(len(sample)/block))
        draws=sample[(starts[:,None]+np.arange(block)).ravel()[:len(sample)]]
        if np.isfinite(draws).any():
            res.append(float(np.nanmean(draws)))
    return dict(lower=float(np.quantile(res,.0125)),upper=float(np.quantile(res,.9875))) if len(res)>=950 else None


def evaluate(rows,period,trading_dates,event_cases):
    start,end=period
    boundary=bisect_left(trading_dates,start)
    days=[day for day in trading_dates if start<=day<=end]
    train_end=trading_dates[max(0,boundary-10)]
    history=[r for r in rows if r.session<train_end and r.exit_session<start]
    holdout=[r for r in rows if start<=r.session<=end and r.exit_session<=end]
    primary=event_cases[0]
    valid=observations(holdout,primary)
    train=observations(history,primary,frozenset(counts(valid)["stories"]))
    tc,vc=counts(train),counts(valid)
    count_summary=dict(training=tc,validation=vc,training_end_before=train_end)
    scores={name:{"all":score(valid,None),"news":score([r for r in valid if r.signal.active],None)}
            for name in ("A",)}
    report=dict(period=period,counts=count_summary,metrics=scores,coefficients=None,clears_block=False)
    if not enough(tc,True) or not enough(vc,False):
        return dict(report,status="insufficient_history")

    active=[r for r in train if r.signal.active]
    baseline=npa.estimate(active,news=False)
    challenger=npa.estimate(active,news=True,include_macro=True)
    candidates={"A":None,"B":baseline,"C":None,"D":challenger,"E":challenger}
    active_valid=[r for r in valid if r.signal.active]
    for name,coef in candidates.items():
        scores[name]={"all":score(valid,coef),"news":score(active_valid,coef)}
    comparisons={key:{sub:difference_ci(valid,challenger,candidates[key],days,sub=="news")
                      for sub in ("all","news")} for key in ("A","B")}
    improved=all(scores["E"][sub][metric]<scores[key][sub][metric]
                 for key in ("A","B") for sub in ("all","news") for metric in ("brier","log_loss"))
    uncertainty=all(interval is not None and interval["upper"]<0
                    for comp in comparisons.values() for interval in comp.values())
    influence=defaultdict(float)
    for row in active_valid:
        for story in row.signal.stories:
            influence[story]+=abs(loss(probability(row,challenger),row.outcome)[0]-loss(row.base,row.outcome)[0])
    worst=max(influence,key=influence.get)
    perturbations={str(delay):observations(holdout,event_cases[delay]) for delay in (5,15,30)}
    perturbations.update(missing_source=observations(holdout,()),remove_largest=observations(holdout,primary,{worst}))
    sensitivity={}
    for case,pairs in perturbations.items():
        sensitivity[case]={key:score(pairs,coef) for key,coef in candidates.items() if key in {"A","B","E"}}
    robust=all(all(value["E"][metric]<=value[key][metric] for metric in ("brier","log_loss") for key in ("A","B"))
               for value in sensitivity.values())
    return dict(report,status="passes_block" if improved and uncertainty and robust else "historical_no_increment",
                estimates=challenger,comparisons=comparisons,sensitivity=sensitivity,
                clears_block=improved and uncertainty and robust)


def main():
    start=perf_counter()
    f=ROOT/"evaluation-v1.json"
    if f.exists():
        raise SystemExit("Historical evaluation already exists.")
    replay_raw=(ROOT/"core-replay-v1.json").read_bytes()
    evidence_raw=(ROOT/"fed-v2.json").read_bytes()
    replay=json.loads(replay_raw)
    archive=json.loads(evidence_raw)
    trading_dates=replay["sessions"]
    sessions=tuple(map(date.fromisoformat,trading_dates))
    cases={d:prepare_events(archive["events"],sessions,d) for d in DELAYS}
    groups=defaultdict(list)
    for row in replay["rows"]:
        if (row["track"]!="historical_reconstructed" or row["market"]!="TWSE" or row["symbol"]!="2330"
                or row["train_last_position"]>=row["position"]-9):
            raise ValueError("Invalid retrospective fold scope")
        groups[f"{row['group']}/H{row['horizon']}"].append(
            Pair(row["session"],row["exit_session"],row["p0"],row["label"],row["slot"]))
    result={}
    for key,pairs in groups.items():
        blocks=[evaluate(pairs,period,trading_dates,cases) for period in BLOCKS]
        passes=blocks[-1]["clears_block"] and sum(item["clears_block"] for item in blocks[:-1])>=2
        result[key]=dict(blocks=blocks,coefficients=blocks[-1].get("estimates") if passes else None,
                         status="historical_trial_ready" if passes else blocks[-1]["status"] if not blocks[-1]["clears_block"]
                         else "historical_no_increment")
        print(key,result[key]["status"],blocks[-1]["counts"],flush=True)
    output=dict(track="historical_reconstructed",recorded_at=datetime.now(TW).isoformat(),
                protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),core_sha256=sha256(replay_raw).hexdigest(),
                evidence_sha256=sha256(evidence_raw).hexdigest(),coverage=replay["counts"],groups=result,
                seconds=perf_counter()-start,
                readiness_scope="Fed structured facts only; unsupported history remains absent")
    with f.open("x",encoding="utf-8") as handle:
        json.dump(output,handle,indent=2,allow_nan=False)


if __name__=="__main__":
    if sys.argv[1:]==["--multisource"]:
        from npa_historical_multisource import main as evaluate_multisource
        evaluate_multisource()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Usage: run_npa_historical_bootstrap.py [--multisource]")
