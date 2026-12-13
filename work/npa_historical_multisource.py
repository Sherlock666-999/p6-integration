"""Point-in-time, offline comparison of existing CORE odds and reviewed sources."""
from bisect import bisect_left,bisect_right
from collections import defaultdict
from datetime import date,datetime,time,timedelta
from hashlib import sha256
import json
import math
from statistics import mean
import re
from time import perf_counter

import numpy as np

from run_npa_historical_bootstrap import BLOCKS, ROOT, TW, WORK, Pair, Scored, counts, enough, loss, score
from market.services import news_probability_adjustment as npa
from market.services.fed_policy_facts import METRIC as FED_METRIC

PROTOCOL=WORK.parent/"docs/v3/TWSTOCK_CORE_V2_NPA_HISTORICAL_PROTOCOL_V2.md"
DELAYS=(0,5,15,30)
RIGHTS={
    "fed-fomc-target":"https://www.federalreserve.gov/disclaimer.htm",
    "sec-tsm-monthly-revenue":"https://www.sec.gov/about/webmaster-frequently-asked-questions",
    "alfred-CPIAUCSL":"https://www.bls.gov/bls/linksite.htm",
    "alfred-PAYEMS":"https://www.bls.gov/bls/linksite.htm",
    "twse-announcements":"https://data.gov.tw/license",
    "tpex-announcements":"https://data.gov.tw/license",
}


def fed_adapter(row):
    return dict(track=row["track"],source_key="fed-fomc-target",event_id=row["event_id"],
        story_id=row["story_id"],market=row["market"],symbol=row["symbol"],event_type="structured",
        reference_period=row["published_at"][:10],published_at=row["published_at"],public_upper_bound=None,
        actual_retrieved_at=row["actual_fetched_at"],revision_id=row["vintage"],source_url=row["document"],
        source_sha256=row["source_sha256"],financial_facts=row["facts"],research_eligible=True,
        rights_evidence=row["license"],feature_contract_version=npa.STRUCTURED_FEATURE_CONTRACT)


def next_observation(released,sessions,source,delay):
    earliest=released
    if delay:
        original=next_observation(released,sessions,source,0)
        if original is None:
            return None
        earliest=original+timedelta(minutes=delay)
    first=bisect_left(sessions,earliest.astimezone(TW).date())
    for day in sessions[first:]:
        slots=[(datetime.combine(day,time(8,30),TW),datetime.combine(day,time(8,45),TW))]
        if source=="fed-fomc-target":
            slots.extend((datetime.combine(day,time(19,minute),TW),datetime.combine(day,time(20,10),TW))
                         for minute in (50,))
            slots.append((datetime.combine(day,time(20,5),TW),datetime.combine(day,time(20,10),TW)))
        for dispatch,end in slots:
            available=max(dispatch+timedelta(minutes=1),earliest)
            if dispatch>=released and available<end:
                return available
    return None


class Archive:
    def __init__(self,events,sessions):
        self.events=tuple(events)
        self.sessions=sessions
        self.cache={}

    def timed(self,delay,excluded_source=None):
        key=(delay,excluded_source)
        if key in self.cache:
            return self.cache[key]
        rows=[]
        for row in self.events:
            source=row["source_key"]
            withdrawn=row.get("claim_status") in npa.WITHDRAWN
            if source==excluded_source or not (row["research_eligible"] or withdrawn):
                continue
            release=npa.clock(row["published_at"] or row["public_upper_bound"])
            if (row["track"]!="historical_reconstructed" or (row["market"],row["symbol"])!=("TWSE","2330")
                    or row["feature_contract_version"]!=npa.STRUCTURED_FEATURE_CONTRACT
                    or RIGHTS.get(source)!=row["rights_evidence"]
                    or not re.fullmatch(r"[0-9a-f]{64}",row["source_sha256"])
                    or not row["event_id"] or not row["story_id"] or not row["revision_id"] or not row["reference_period"]
                    or release>npa.clock(row["actual_retrieved_at"])):
                raise ValueError("unverified historical evidence")
            if row["event_type"]=="directional" and (not row["published_at"]
                    or source not in {"twse-announcements","tpex-announcements"}):
                raise ValueError("unsupported directional evidence")
            at=next_observation(release,self.sessions,source,delay)
            if at:
                rows.append((at,{**row,"historical_simulated_available_at":at.isoformat()}))
        rows.sort(key=lambda item:item[0])
        result=([item[0] for item in rows],[item[1] for item in rows])
        self.cache[key]=result
        return result

    def observe(self,rows,group,*,delay=0,excluded_source=None,excluded=frozenset(),kind="full"):
        times,events=self.timed(delay,excluded_source)
        forecast="opening" if group.split("/")[0] in {"evening","preopen"} else "intraday"
        result=[]
        for pair in rows:
            cutoff=npa.clock(pair.slot)
            low=bisect_left(times,cutoff-timedelta(days=7))
            high=bisect_right(times,cutoff)
            macro,directions={},[]
            for event in events[low:high]:
                if event["event_type"]=="directional" and event["story_id"] not in excluded and kind!="numeric":
                    facts=event["financial_facts"]
                    directions.append({**event,**{key:facts.get(key) for key in (
                        "direction_score","identity_verified","novel_information","evidence_strength",
                        "relation","materiality")}})
                elif event["event_type"]=="structured" and kind!="directional":
                    financial=event["financial_facts"]
                    metric=financial["metric"]
                    if metric in npa.STRUCTURED_RELEASE_SCALES:
                        macro[metric]={**event,"metric":metric,
                            "value":financial["value"] if (event["story_id"] not in excluded
                                and event.get("claim_status") not in npa.WITHDRAWN) else 0.0}
            signal=npa.historical_signal(dict(market="TWSE",symbol="2330",data_cutoff=pair.slot,forecast_type=forecast),
                dict(schema="npa-historical-evidence-v2",market="TWSE",symbol="2330",
                     feature_contract=npa.STRUCTURED_FEATURE_CONTRACT,events=directions,macro=list(macro.values())))
            result.append(Scored(pair,signal))
        return result


def difference_ci(rows,candidate,baseline,days):
    if len(days)<20:
        return None
    values=defaultdict(list)
    for row,p,q in zip(rows,candidate,baseline,strict=True):
        values[row.session].append((p-row.outcome)**2-(q-row.outcome)**2)
    data=np.array([mean(values[day]) if values[day] else np.nan for day in days])
    weights=~np.isnan(data)
    data=np.nan_to_num(data)
    rng=np.random.default_rng(2330)
    starts=rng.integers(0,len(days)-19,size=(10_000,math.ceil(len(days)/20)))
    pick=(starts[:,:,None]+np.arange(20)).reshape(10_000,-1)[:,:len(days)]
    denominators=weights[pick].sum(axis=1)
    admissible=denominators>0
    samples=data[pick].sum(axis=1)[admissible]/denominators[admissible]
    if len(samples)<9500:
        return None
    alpha=.05/28/2
    return [float(np.quantile(samples,alpha)),float(np.quantile(samples,1-alpha))]


def evaluate(rows,group,period,dates,archive,*,sensitivity=False):
    start,end=period
    boundary=bisect_left(dates,start)
    floor=dates[max(0,boundary-10)]
    train=[p for p in rows if p.session<floor and p.exit_session<start]
    test=[p for p in rows if start<=p.session<=end and p.exit_session<=end]
    days=[d for d in dates if start<=d<=end]
    spaces={"B":"full","C":"directional","D":"numeric","E":"full"}
    fit={}
    assessments={}
    full=archive.observe(test,group)
    active=[i for i,r in enumerate(full) if r.signal.active]
    results={"A":{"status":"baseline","all":score(full,None),"news":score([full[i] for i in active],None)}}
    directions=any(row["event_type"]=="directional" and row["research_eligible"] for row in archive.events)
    structural=any(row["event_type"]=="structured" and row["research_eligible"] for row in archive.events)
    for name,kind in spaces.items():
        if (name in {"C","E"} and not directions) or (name in {"D","E"} and not structural):
            results[name]={"status":"missing_required_feature","coefficients":None}
            continue
        valid=full if kind=="full" else archive.observe(test,group,kind=kind)
        vc=counts(valid)
        history=archive.observe(train,group,kind=kind,excluded=frozenset(vc["stories"]))
        tc=counts(history)
        results[name]={"status":"insufficient_history","training":tc,"validation":vc,"coefficients":None}
        if not enough(tc,True) or not enough(vc,False):
            continue
        coef=npa.estimate([row for row in history if row.signal.active],news=name!="B",include_macro=name in {"D","E"})
        fit[name]=coef
        assessments[name]=valid
        results[name].update(status="estimated_research",coefficients=coef,
            all=score(valid,coef),news=score([valid[i] for i in active],coef))
    primary_name="E" if "E" in fit else "D"
    primary=results[primary_name]
    comparisons={}
    clears=False
    if primary_name in fit and "B" in fit and active:
        primary_prob=[npa.candidate_probability(r.base,r.signal,fit[primary_name]) for r in assessments[primary_name]]
        recalibrated=[npa.candidate_probability(r.base,r.signal,fit["B"]) for r in assessments["B"]]
        for name,baseline in (("A",[r.base for r in full]),("B",recalibrated)):
            comparisons[name]={"all":difference_ci(full,primary_prob,baseline,days),
                "news":difference_ci([full[i] for i in active],[primary_prob[i] for i in active],
                                     [baseline[i] for i in active],days)}
        improved=all(primary[sub][metric]<results[model][sub][metric] for sub in ("all","news")
                     for metric in ("brier","log_loss") for model in ("A","B"))
        clears=improved and all(ci is not None and ci[1]<0 for pair in comparisons.values() for ci in pair.values())
    sensitivity_results={}
    if sensitivity and primary_name in fit:
        influence=defaultdict(float)
        for row in assessments[primary_name]:
            for story in row.signal.stories:
                influence[story]+=abs(loss(npa.candidate_probability(row.base,row.signal,fit[primary_name]),row.outcome)[0]
                                      -loss(row.base,row.outcome)[0])
        cases={f"delay_{delay}":{"delay":delay} for delay in DELAYS[1:]}
        cases.update({f"without_{source}":{"excluded_source":source} for source in sorted({e["source_key"] for e in archive.events})})
        if influence:
            cases["without_largest_story"]={"excluded":{max(influence,key=influence.get)}}
        for label,kwargs in cases.items():
            sample=archive.observe(test,group,kind=spaces[primary_name],**kwargs)
            baseline=archive.observe(test,group,**kwargs) if "B" in fit else sample
            sensitivity_results[label]={"candidate":score(sample,fit[primary_name]),"A":score(sample,None),
                "B":score(baseline,fit["B"]) if "B" in fit else None,"counts":counts(sample)}
        clears=clears and all(entry["candidate"]["brier"]<=entry[base]["brier"]
            for entry in sensitivity_results.values() for base in ("A","B") if entry[base])
    return dict(period=period,counts={"validation":counts(full)},models=results,comparisons=comparisons,
                assessed=primary_name,passes=clears and primary_name=="E",sensitivity=sensitivity_results)


def load_archive(dates):
    events=[]
    receipts={}
    for filename in ("fed-v2.json","sec-revenue-v2.json","alfred-macro-v2.json","directional-v2.json"):
        path=ROOT/filename
        if not path.is_file():
            continue
        body=path.read_bytes()
        evidence=json.loads(body)["events"]
        events.extend(map(fed_adapter,evidence) if filename=="fed-v2.json" else evidence)
        receipts[filename]={"sha256":sha256(body).hexdigest(),"events":len(evidence)}
    archive=Archive(events,tuple(map(date.fromisoformat,dates)))
    return archive,receipts


def save_normalized(archive,receipts):
    destination=ROOT/"normalized-events-v2.json"
    if destination.exists():
        return
    _,rows=archive.timed(0)
    with destination.open("x",encoding="utf-8") as out:
        json.dump(dict(track="historical_reconstructed",source_receipts=receipts,events=rows),
                  out,indent=2,allow_nan=False)


def main():
    start=perf_counter()
    target=ROOT/"evaluation-v2.json"
    if target.exists():
        raise SystemExit("V2 already recorded; keep original evidence.")
    raw=(ROOT/"core-replay-v1.json").read_bytes()
    v1=json.loads((ROOT/"evaluation-v1.json").read_bytes())
    if sha256(raw).hexdigest()!=v1["core_sha256"]:
        raise ValueError("Original 28,972 CORE pairs changed")
    replay=json.loads(raw)
    dates=replay["sessions"]
    archive,receipts=load_archive(dates)
    save_normalized(archive,receipts)
    groups=defaultdict(list)
    for row in replay["rows"]:
        if (row["track"]!="historical_reconstructed" or (row["market"],row["symbol"])!=("TWSE","2330")
                or not 0<=row["p0"]<=1 or row["entry_price"]<=0 or row["label"]!=int(row["net"]>0)
                or row["train_last_position"]>=row["position"]-9):
            raise ValueError("Invalid existing replay")
        groups[f"{row['group']}/H{row['horizon']}"].append(
            Pair(row["session"],row["exit_session"],row["p0"],row["label"],row["slot"]))
    result={}
    for key,pairs in groups.items():
        blocks=[evaluate(pairs,key,period,dates,archive,sensitivity=i==3) for i,period in enumerate(BLOCKS)]
        passes=blocks[-1]["passes"] and sum(block["passes"] for block in blocks[:-1])>=2
        status="historical_trial_ready" if passes else "historical_trial_not_validated"
        result[key]=dict(status=status,blocks=blocks,before=v1["groups"][key]["blocks"][-1]["counts"]["validation"])
        print(key,status,{name:item["status"] for name,item in blocks[-1]["models"].items()},flush=True)
    with target.open("x",encoding="utf-8") as stream:
        json.dump(dict(track="historical_reconstructed",groups=result,source_receipts=receipts,
            protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),core_sha256=v1["core_sha256"],
            seconds=perf_counter()-start),stream,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
