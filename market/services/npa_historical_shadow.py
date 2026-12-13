"""Immutable historical coefficients used only for prospective shadow measurement."""
from collections import defaultdict
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
from statistics import mean

from market.services import news_probability_adjustment as npa
from market.services import npa_evening_increment as increment
from market.services.core_research_windows import TAIPEI

PRIORITY={"preopen/H3","09:05/H3","09:05/H5","13:00/H5"}
SLOTS={"09:05","10:30","12:00","13:00"}
SCHEMA="core-npa-historical-shadow-v3"


def manifest_path(work,kind):
    return Path(work)/"npa-historical-bootstrap"/f"shadow-v3-{kind.lower()}.json"


def load_manifest(work,kind):
    path=manifest_path(work,kind)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>80_000:
            return None
        wrapper=json.loads(path.read_bytes())
        model=wrapper["model"]
        if (wrapper["sha256"]!=npa.fingerprint(model) or model["schema"]!=SCHEMA
                or model["kind"]!=kind or model["feature_contract"]!=npa.STRUCTURED_FEATURE_CONTRACT
                or model["serving"] is not False):
            return None
        npa.clock(model["frozen_at"])
        return wrapper
    except (OSError,TypeError,ValueError,KeyError):
        return None


def grouping(record,ledger):
    slot=npa.clock(record["data_cutoff"]).astimezone(TAIPEI).strftime("%H:%M")
    mode=record.get("publication_mode")
    if ledger=="preopen" and slot=="08:45" and mode=="core_v2_preopen_research_baseline":
        return "preopen"
    if ledger=="five_minute" and mode=="core_v2_5m_research" and "09:05"<=slot<="13:25":
        return "5m"
    if ledger=="core" and record["forecast_type"]=="opening" and slot=="20:00":
        return "evening"
    if ledger=="core" and record["forecast_type"]=="intraday" and slot in SLOTS:
        return slot
    return None


def calibrated_probability(base,coefficients):
    if len(coefficients)!=2 or not all(npa.finite(v) for v in coefficients):
        raise ValueError("Invalid B0 coefficients")
    if base is None or (base in (0,1) and coefficients==[0.0,1.0]):
        return base
    return npa.sigmoid(coefficients[0]+coefficients[1]*npa.logit(base))


def capture(work,ledger,record,signal,captured):
    group=grouping(record,ledger)
    if not group or record["data_quality_status"]!="inputs_verified":
        return {}
    output={}
    for kind in ("D","B0"):
        bundle=load_manifest(work,kind)
        if bundle is None:
            continue
        model=bundle["model"]
        identity=model["core_versions"].get(ledger)
        cutoff=npa.clock(record["data_cutoff"])
        if (identity!=[record["model_version"],record["calibration_version"]]
                or npa.clock(model["frozen_at"])>=cutoff):
            continue
        rows={}
        for horizon in ("3","5"):
            scope=f"{group}/H{horizon}"
            coef=model["groups"].get(scope)
            base=npa.probability(record,horizon)
            if base is None or coef is None:
                continue
            if kind=="D":
                if len(coef)!=7 or not all(npa.finite(v) for v in coef):
                    continue
                numeric=bool(signal and any(signal.macro))
                if numeric:
                    structured=npa.Signal(0.0,0.0,(),signal.input_hash,signal.macro)
                    candidate=npa.candidate_probability(base,structured,coef)
                else:
                    candidate=base
                reason="structured_news" if numeric else "fallback_core_no_structured_news"
            else:
                candidate=calibrated_probability(base,coef)
                reason="independent_core_calibration"
            rows[horizon]=dict(scope=scope,model_sha256=bundle["sha256"],generated_at=captured.isoformat(),
                core=base,shadow=candidate,reason=reason)
            if kind=="D" and numeric:
                rows[horizon]["stories"]=signal.macro_stories
        if rows:
            output[kind]=rows
    return output


def evening_capture(work,ledger,record,snapshot,captured):
    """Return G measurements only for the current, pre-registered evening forecast."""
    if (grouping(record,ledger)!="evening" or record.get("track")!="prospective"
            or (record["market"],record["symbol"])!=("TWSE","2330")
            or record["data_quality_status"]!="inputs_verified"):
        return {}
    cutoff=npa.clock(record["data_cutoff"])
    bundle=load_manifest(work,"G")
    if not bundle:
        return {}
    model=bundle["model"]
    if (model.get("increment_version")!=increment.VERSION
            or model["core_versions"].get("core")!=[record["model_version"],record["calibration_version"]]
            or not npa.clock(model["frozen_at"])<cutoff<=npa.clock(record["generated_at"])<=captured
            <cutoff+timedelta(minutes=1)):
        return {}
    if (snapshot.get("feature_contract")!=npa.STRUCTURED_FEATURE_CONTRACT
            or snapshot["coverage"]!="usable"):
        return {}
    npa.news_signal(record,snapshot)
    events=increment.releases(snapshot["macro"],cutoff)
    rows={}
    for horizon in ("3","5"):
        scope=f"evening/H{horizon}"
        params=model["groups"].get(scope)
        base=npa.probability(record,horizon)
        if base is None or params is None:
            continue
        features=increment.signal(events,params["centers"])
        candidate,terms=increment.predict(base,features,params["coefficients"])
        rows[horizon]=dict(scope=scope,model_sha256=bundle["sha256"],generated_at=captured.isoformat(),
                           core=base,shadow=candidate,stories=features.stories,log_odds=terms,
                           delta_pp=100*(candidate-base),
                           reason="structured_news" if features.active else "fallback_core_no_fresh_release")
    return rows


def metrics(observations):
    by_date=defaultdict(list)
    for day,item,outcome in observations:
        p,q=item["core"],item["shadow"]
        def loss(v):
            return -math.log(max(1e-15,v if outcome else 1-v))
        by_date[day].append(((p-outcome)**2,loss(p),p-outcome,(q-outcome)**2,loss(q),q-outcome))
    daily=[tuple(map(mean,zip(*values))) for values in by_date.values()]
    if not daily:
        return None
    return dict(zip(("core_brier","core_log_loss","core_bias","shadow_brier","shadow_log_loss","shadow_bias"),
                    map(mean,zip(*daily))))


def status(work,db=None):
    ready={}
    for kind in ("D","B0","G"):
        bundle=load_manifest(work,kind)
        if bundle:
            ready[kind]={"model_sha256":bundle["sha256"],"frozen_at":bundle["model"]["frozen_at"],
                         "scopes":len(bundle["model"]["groups"])}
    result={"serving":False,"registered":ready,"groups":[],"latest":None}
    if db is None or not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_shadow_match'"
    ).fetchone():
        return result
    aggregates={}
    for payload,sha in db.execute("""SELECT payload,sha256 FROM capture
        WHERE json_type(payload,'$.historical_shadow')='object' ORDER BY captured_at,forecast_id"""):
        item=json.loads(payload)
        if npa.fingerprint(item)!=sha:
            raise ValueError("Unverifiable historical shadow capture")
        result["latest"]={"session":item["target_session"],"captured_at":item["captured_at"],
                          "candidates":{kind:{h:{key:value for key,value in entry.items() if key!="stories"}
                              for h,entry in by_h.items()} for kind,by_h in item["historical_shadow"].items()},
                          "sources":sorted({event["source_key"] for event in item["evidence"]["macro"]
                              if any(event["story_id"] in entry.get("stories",())
                                     for group in item["historical_shadow"].values() for entry in group.values())})}
        for kind,by_horizon in item["historical_shadow"].items():
            for entry in by_horizon.values():
                key=(kind,entry["scope"],entry["model_sha256"])
                bucket=aggregates.setdefault(key,{"captured":0,"rows":[],"news_days":set(),"stories":set()})
                bucket["captured"]+=1
    for payload,sha,h,day,won in db.execute("""SELECT c.payload,c.sha256,m.horizon,m.session,m.won
        FROM historical_shadow_match m JOIN capture c USING(forecast_id)"""):
        item=json.loads(payload)
        if npa.fingerprint(item)!=sha:
            raise ValueError("Unverifiable historical shadow outcome")
        for kind,by_horizon in item["historical_shadow"].items():
            if h not in by_horizon:
                continue
            entry=by_horizon[h]
            bucket=aggregates[(kind,entry["scope"],entry["model_sha256"])]
            bucket["rows"].append((day,entry,won))
            if entry["reason"]=="structured_news":
                bucket["news_days"].add(day)
                bucket["stories"].update(entry.get("stories",()))
    result["groups"]=[dict(kind=kind,scope=scope,model_sha256=sha,priority=scope in PRIORITY,
        captured=data["captured"],mature=len(data["rows"]),days=len({row[0] for row in data["rows"]}),
        news_days=len(data["news_days"]),stories=len(data["stories"]),metrics=metrics(data["rows"]),
        news_metrics=metrics([row for row in data["rows"] if row[1]["reason"]=="structured_news"]))
        for (kind,scope,sha),data in sorted(aggregates.items())]
    return result
