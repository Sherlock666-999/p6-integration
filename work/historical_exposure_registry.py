"""Inventory research exposure and licensed local coverage without reading prices."""
from contextlib import closing
from datetime import date,timedelta
import json
from pathlib import Path
import sqlite3

from npa_historical_multisource import ROOT,WORK


def coverage(work):
    result={}
    for name in ("v3-historical-minute-backfill.sqlite3","v3-cached-minute-observations.sqlite3",
                 "v3-cached-price-observations.sqlite3"):
        path=work/name
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
            rows=conn.execute("""SELECT timeframe,source,date(bar_start_at,'+8 hours'),count(DISTINCT bar_start_at)
                FROM research_price_bar WHERE exchange='TWSE' AND symbol='2330'
                GROUP BY timeframe,source,date(bar_start_at,'+8 hours') ORDER BY 3""").fetchall()
        result[name]=[{"timeframe":freq,"source":source,"date":day,"bars":n} for freq,source,day,n in rows]
    return result


def build(work,replay,model):
    footprints=[
        {"name":"早期 TEJ／CORE 開發及人工覆核","first":"2021-01-04","last":"2026-11-20",
         "uses":["warmup","training","evaluation","manual_inspection"],"evidence":"work/v3_finalize_history_backfill.py"},
        {"name":"CORE 原模型","first":model["opening"][0]["date"],"last":model["last_label_date"],
         "uses":["training","outcome"],"evidence":"work/probabilistic-core-v1/2330-empirical-v1.json"},
        {"name":"CORE 與五分鐘回放","first":replay["sessions"][0],"last":replay["sessions"][-1],
         "uses":["training","evaluation","design"],"evidence":"work/npa_historical_core_replay.py"},
        {"name":"NPA V1／V2／V3 含 B0","first":min(row["session"] for row in replay["rows"]),
         "last":"2026-11-09","uses":["training","evaluation","model_selection","manual_inspection"],
         "evidence":"work/npa-historical-bootstrap/{evaluation-v1,evaluation-v2,information-v3}.json"},
        {"name":"近期服務、截止與來源修復","first":"2026-11-23","last":"2026-12-11",
         "uses":["operational_review_possible"],"evidence":"8505984, 25d3d47；未存完整逐日人工曝險名單"}
    ]
    footprints.append(dict(name="NPA 晚間 G 與開盤比較",first="2023-05-23",last="2026-11-20",uses=["development","review"],evidence="evening-increment-v4.json, 2330-opening-ohlc-neighbours-v1.json"))
    sample=coverage(work)
    later=sorted({row["date"] for archive in sample.values() for row in archive
                  if row["date"]>model["last_label_date"]})
    recent_minute=sorted({row["date"] for archive in sample.values() for row in archive
                          if row["timeframe"]=="1m" and row["date"]>model["last_label_date"]})
    full_candidates=sorted({row["date"] for archive in sample.values() for row in archive
                            if row["timeframe"]=="1m" and row["bars"]>=266
                            and row["date"]>model["last_label_date"]})
    # Coverage and independence are separate. Even every date in this candidate
    # ceiling falls short, before any coverage, purge or maturity exclusions.
    return dict(schema="historical-exposure-registry-v1",stock="TWSE:2330",footprints=footprints,
        coverage=sample,recent_candidate_dates=later,recent_minute_dates=recent_minute,
        recent_complete_candidate_dates=full_candidates,independent_certified_dates=[],
        recent_ceiling_deficit=max(0,30-len(later)),minimum_mature_validation_days=30,
        original_rows=len(replay["rows"]),selected_track="known_historical_replay",
        true_forward_separate=True)


def main():
    replay=json.loads((ROOT/"core-replay-v1.json").read_bytes())
    model=json.loads((WORK/"probabilistic-core-v1"/"2330-empirical-v1.json").read_bytes())
    result=build(WORK,replay,model)
    target=WORK/"historical-blind-replay-v1"
    target.mkdir(exist_ok=True)
    import hashlib
    key=hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()[:12]
    with (target/f"historical_exposure_registry-{key}.json").open("x",encoding="utf-8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps({key:value for key,value in result.items() if key not in {"coverage","footprints"}}))


if __name__=="__main__":
    main()
