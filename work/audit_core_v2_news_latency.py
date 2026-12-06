"""Read-only, aggregate audit of real collection receipts and prospective NPA use."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from statistics import median
from zoneinfo import ZoneInfo


ROOT=Path(__file__).resolve().parent
TAIPEI=ZoneInfo("Asia/Taipei")


def open_readonly(path):
    return sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)


def has_table(connection,name):
    return connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()


def clock(value):
    if not value:
        return None
    at=datetime.fromisoformat(value)
    return at if at.utcoffset() is not None else None


def recorded_use(path,start,end,as_of):
    first={}
    count=0
    if not path.is_file():
        return first,count
    with closing(open_readonly(path)) as db:
        if not has_table(db,"capture"):
            return first,count
        rows=db.execute("""SELECT captured_at,payload FROM capture
            WHERE julianday(captured_at)>=julianday(?) AND julianday(captured_at)<julianday(?)
            AND julianday(captured_at)<=julianday(?)""",
            ((start-timedelta(days=7)).isoformat(),end.isoformat(),as_of.isoformat()))
        for captured_at,body in rows:
            capture=json.loads(body)
            evidence=capture["evidence"]
            cutoff=clock(evidence["as_of"])
            captured=clock(captured_at)
            if (evidence["market"],evidence["symbol"])!=("TWSE","2330") or not cutoff or not captured:
                continue
            if not cutoff<=captured<=as_of or captured-cutoff>=timedelta(minutes=1):
                continue
            count+=start<=cutoff<end
            if evidence["coverage"]!="usable" or capture.get("features") is None:
                continue
            stories=set(capture["features"]["stories"])
            for row in (*evidence["events"],*evidence.get("macro",())):
                confirmed=clock(row.get("confirmed_at"))
                if row["story_id"] in stories and confirmed and confirmed<=cutoff:
                    key=(row["source_key"],row["input_hash"])
                    first[key]=min(first.get(key,cutoff),cutoff)
    return first,count


def stats(values):
    return {"count":len(values),"median_seconds":round(median(values),3) if values else None,
            "maximum_seconds":round(max(values),3) if values else None,
            "within_5_minutes":sum(value<=300 for value in values)}


def audit(work,day,as_of):
    start=datetime.combine(day,time(),TAIPEI)
    end=start+timedelta(days=1)
    if start>as_of:
        return {"date":day.isoformat(),"status":"session_not_reached","sources":{}}
    npa,captures=recorded_use(work/"core-v2"/"npa-study.sqlite3",start,end,as_of)
    runs=defaultdict(Counter)
    metrics=defaultdict(lambda:defaultdict(list))
    confirmed_counts=Counter()
    cache=work/"news-intelligence-v1.sqlite3"
    with closing(open_readonly(cache)) as db:
        for source,status,count in db.execute("""SELECT source,status,COUNT(*) FROM source_run
            WHERE julianday(started_at)>=julianday(?) AND julianday(started_at)<julianday(?)
            AND julianday(finished_at)<=julianday(?) GROUP BY source,status""",
            (start.isoformat(),end.isoformat(),as_of.isoformat())):
            runs[source][status]=count
        if has_table(db,"publication_receipt"):
            rows=db.execute("""SELECT source,published_at,received_at,available_at,input_hash,
                confirmed_at,payload FROM event_revision JOIN publication_receipt ON revision_id=id
                WHERE julianday(confirmed_at)>=julianday(?) AND julianday(confirmed_at)<julianday(?)
                AND julianday(confirmed_at)<=julianday(?) AND market='TWSE' AND symbol='2330'
                AND json_extract(payload,'$.research_eligible')=1""",
                ((start-timedelta(days=7)).isoformat(),end.isoformat(),as_of.isoformat()))
            for source,publication,receipt,analysis,identity,confirmation,body in rows:
                received,analyzed,confirmed=map(clock,(receipt,analysis,confirmation))
                if not received or not analyzed or not confirmed or not received<=analyzed<=confirmed:
                    continue
                first_used=npa.get((source,identity))
                measured_confirmation=start<=confirmed<end
                measured_use=first_used and start<=first_used<end and confirmed<=first_used
                if not measured_confirmation and not measured_use:
                    continue
                facts=json.loads(body).get("facts") or {}
                observed=metrics[source]
                published=clock(publication)
                accepted=clock(facts.get("sec_accepted_at")) if source.startswith("edgar-") else None
                if measured_confirmation:
                    confirmed_counts[source]+=1
                    observed["received_to_confirmed"].append((confirmed-received).total_seconds())
                    if accepted and accepted<=received:
                        observed["sec_acceptance_to_confirmed"].append((confirmed-accepted).total_seconds())
                    if published and published<=received:
                        observed["published_to_confirmed"].append((confirmed-published).total_seconds())
                if measured_use and published and published<=received:
                    observed["published_to_first_npa_use"].append((first_used-published).total_seconds())
                if measured_use:
                    observed["confirmed_to_first_npa_use"].append((first_used-confirmed).total_seconds())
    names=("received_to_confirmed","sec_acceptance_to_confirmed","published_to_confirmed",
           "confirmed_to_first_npa_use","published_to_first_npa_use")
    sources={key:{"completed_checks":dict(runs[key]),"confirmed_research_revisions":confirmed_counts[key],
                  "latency":{name:stats(metrics[key][name]) for name in names}}
             for key in sorted(runs.keys()|confirmed_counts.keys()|metrics.keys())}
    return {"date":day.isoformat(),"status":"observed" if sources else "no_completed_checks",
            "prospective_captures":captures,"sources":sources}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date",type=date.fromisoformat,default=datetime.now(TAIPEI).date())
    args=parser.parse_args()
    print(json.dumps(audit(ROOT,args.date,datetime.now(timezone.utc)),indent=2))
