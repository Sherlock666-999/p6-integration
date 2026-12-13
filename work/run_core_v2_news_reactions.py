"""Export a research snapshot into a local journal using real observation clocks."""
import argparse
from datetime import datetime,time,timezone
from functools import lru_cache
import json

from run_core_v2_preopen import NEWS,ROOT,TW,WORK,archive
from run_probabilistic_core_cycle import observed_minutes
from market.services.core_news_reactions import pair_event
from market.services.news_intelligence import research_snapshot
from market.services.probabilistic_core import InstrumentConfig
from market.services.probabilistic_registry import digest
from market.services.core_research_windows import trading_session

CONFIG=InstrumentConfig("2330","TWSE")


def build(now):
    if not NEWS.is_file():
        return {"status":"news_cache_missing","events":[]}
    strict=research_snapshot(NEWS,CONFIG.market,CONFIG.symbol,now,days=7,confirmed=True)
    legacy=research_snapshot(NEWS,CONFIG.market,CONFIG.symbol,now,days=7)
    for_snapshot=[]
    for event in strict["events"]:
        day=datetime.fromisoformat(event["received_at"]).astimezone(TW).date()
        local_cutoff=min(now,datetime.combine(day,time(23,59,59),TW))
        try:
            session=trading_session(WORK/"v3-calendar-observations.sqlite3",local_cutoff)
        except ValueError:
            session="calendar_unavailable"
        if session!="open":
            for_snapshot.append({"event_id":event["event_id"],"status":session,"labels":None})
            continue

        @lru_cache(maxsize=5)
        def observed(cutoff):
            return observed_minutes(CONFIG,day,cutoff)

        daily=archive.entry.daily_rows(WORK,[day],now)
        row=pair_event(event,observed(now),outcome_as_of=now,
                       observed_minutes_at=observed,official_close=daily.get(day))
        row["source_key"]=event["source_key"]
        for_snapshot.append(row)

    paired=sum(row["status"]=="paired" for row in for_snapshot)
    return {"schema":"core-v2-news-market-reaction-v1","mode":"strict_passive_observation",
            "observed_at":now.isoformat(),"symbol":CONFIG.symbol,"market":CONFIG.market,
            "events":for_snapshot,"confirmed_events":len(strict["events"]),"legacy_events":len(legacy["events"]),
            "paired_events":paired,"status":"paired" if paired else "insufficient_matched_point_in_time_observations",
            "news_coefficient":None,"additional_api_requests":0,
            "matched_price_baseline":"frozen 08:45 price baseline on dates with the same observed targets",
            "matched_news_candidate":"disabled pending confirmed, legally retained observations and prespecified validation"}


def main():
    args=argparse.ArgumentParser()
    args.add_argument("--write",action="store_true")
    options=args.parse_args()
    now=datetime.now(timezone.utc)
    local=now.astimezone(TW)
    if options.write and not (local.strftime("%H:%M")=="20:07" and
            trading_session(WORK/"v3-calendar-observations.sqlite3",now)=="open"):
        print('{"status":"outside_evening_research_window"}')
        return
    output=build(now)
    if options.write:
        output["snapshot_sha256"]=digest(output)
        folder=ROOT/"news-reactions"
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/f"{local.date().isoformat()}-observed.json"
        try:
            with path.open("x",encoding="utf-8") as stream:
                json.dump(output,stream,ensure_ascii=False,indent=2)
        except FileExistsError:
            print('{"status":"already_written"}')
            return
    print(json.dumps(output,ensure_ascii=True))


if __name__=="__main__":
    main()
