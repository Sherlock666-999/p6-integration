"""Manual or scheduled prediction-only cycle. Never backfills prediction clocks."""
import argparse
import hashlib
import json
import os
from uuid import uuid4
import sqlite3
import sys
from collections import Counter
from dataclasses import replace
from datetime import datetime,time,timedelta,timezone
from decimal import Decimal
from pathlib import Path


def parse_args():
    parser=argparse.ArgumentParser()
    parser.add_argument("--symbol",default="2330")
    parser.add_argument("--phase",choices=("opening","intraday","settle"),required=True)
    parser.add_argument("--preflight",action="store_true")
    parser.add_argument("--compare-exact-q65",action="store_true",
                        help="Read-only intraday preflight comparison. Never publish the candidate.")
    parser.add_argument("--manual-intraday",action="store_true",help="Generate a current-session preview without adding a formal sample.")
    parser.add_argument("--launch-preopen",type=lambda value: datetime.strptime(value,"%Y-%m-%d").date(),
                        metavar="YYYY-MM-DD",help="Publish a current-time launch estimate for the next unopened session.")
    args=parser.parse_args()
    if args.compare_exact_q65 and (args.phase!="intraday" or not args.preflight):
        parser.error("--compare-exact-q65 requires --phase intraday --preflight")
    if args.manual_intraday and (args.phase!="intraday" or args.preflight or args.launch_preopen):
        parser.error("--manual-intraday requires --phase intraday on its own")
    if args.launch_preopen and (args.phase!="opening" or args.preflight):
        parser.error("--launch-preopen requires --phase opening without --preflight")
    if args.symbol!="2330":
        print('{"status":"provider_adapter_not_configured"}')
        raise SystemExit(0)
    return args


def check_runtime_files(root, phase):
    """Presence only. Never substitute prices, credentials, adapters or cost profiles."""
    strategy = root / "2330-t1-event-risk-20261202"
    adapters = ["prospective_v5_shadow_capture", "walkforward_event_strategy_v5"]
    if phase == "settle":
        adapters.append("prospective_v5_shadow_settlement")
    missing = [name for name in adapters
               if not any((folder / (name + ".py")).is_file() for folder in (strategy, root))]
    if phase == "intraday" and not (root / "run_predictability_audit_v1.py").is_file():
        missing.append("run_predictability_audit_v1")
    artifacts = []
    if phase != "settle":
        for suffix in ("validation-v1", "validation-v1-mapped-ticks", "empirical-v1"):
            name = f"2330-{suffix}.json"
            if not (root / "probabilistic-core-v1" / name).is_file():
                artifacts.append(name)
    if missing or artifacts:
        print(json.dumps(dict(status="blocked_runtime_dependencies", phase=phase,
                              missing_adapters=missing, missing_artifacts=artifacts)))
        raise SystemExit(2)


if __name__ == "__main__":
    cli_args = parse_args()
    check_runtime_files(Path(__file__).resolve().parent, cli_args.phase)


from train_probabilistic_core_v1 import WORK,OUT,ordinary_band,transported_net,transported_limit
sys.path.insert(0,str(WORK/"2330-t1-event-risk-20261202"))
import prospective_v5_shadow_capture as calendar
import walkforward_event_strategy_v5 as archive
from market.services.probabilistic_core import (MAPPED_CALIBRATION,InstrumentConfig,
    ObservationClock,intraday_band_block_reason,intraday_forecast,
    matches_mapped_evaluation,opening_forecast)
from market.services.probabilistic_registry import ForecastRegistry,digest
from market.services.probabilistic_evaluator import ObservedMinute,settle_forecast
from market.services.probabilistic_twse_bounds import validate_twse_dated_bounds,validate_twse_iih_bounds
from market.services.trading_costs import compute_buy_cash,compute_sell_cash,validate_cost_date
from market.services.research_price_store import ResearchPriceStore
from market.services.fugle_minute_permission import SOURCE as LIVE_MINUTE_SOURCE
from market.services.probabilistic_minute_capture import committed_minute_revisions
from market.services.research_return_evidence import ResearchReturnEvidenceStore,TWSE_TWT84U_BOUNDS_SOURCE

TW=archive.TAIPEI
SLOTS=("09:05","10:30","12:00","13:00")
FIRST_SCHEDULED_SESSION = "2026-12-07"


def clock(row):
    return ObservationClock(row.bar_end_at,row.available_at or row.first_seen_at,row.first_seen_at,row.source,row.revision)


def proof(rows,as_of):
    if not all(row.available_at is not None and clock(row).known_at(as_of) for row in rows):
        raise ValueError("Actual availability cannot be verified")
    return [list(r.row()) for r in rows]


def action_review(symbol,market,first,last,cutoff):
    return archive.Composite2330Actions(WORK/archive.entry.ACTIONS).actions_as_of(
        exchange=market,symbol=symbol,source=archive.COMPOSITE_SOURCE,
        starts_on=first,ends_on=last,prediction_at=cutoff)


def observed_minutes(config,day,cutoff):
    retained=archive.entry.groups_at(WORK,day,day,cutoff).get(day,[])
    start=datetime.combine(day,time.min,TW)
    groups=[retained]
    def as_of(path):
        if not path.is_file():
            return []
        return ResearchPriceStore(path).as_of(exchange=config.market,symbol=config.symbol,
            timeframe="1m",source=LIVE_MINUTE_SOURCE,start_at=start,
            end_at=start+timedelta(days=1),prediction_at=cutoff)

    groups.append(as_of(WORK/"v3-cached-minute-observations.sqlite3"))
    # Consume only a completed, journaled receipt already available by the
    # formal cutoff, without merging two independently revised source groups.
    core=WORK/"core-v2"/"intraday-live"
    operations=core/"operations.sqlite3"
    if operations.is_file():
        try:
            committed=committed_minute_revisions(operations,start,cutoff)
            groups.append([row for row in as_of(core/"v3-cached-minute-observations.sqlite3")
                           if row.revision in committed])
        except (OSError,ValueError,sqlite3.Error):
            pass
    return max(groups,key=lambda rows:(rows[-1].bar_end_at,len(rows)) if rows else (start,0))


def official_bounds(config,day,cutoff):
    path=WORK/"v3-return-evidence.sqlite3"
    if config.market!="TWSE" or not path.is_file():
        return None
    entries=ResearchReturnEvidenceStore(path).as_of(
        kind="session_constraint",exchange=config.market,symbol=config.symbol,
        source=TWSE_TWT84U_BOUNDS_SOURCE,starts_on=day,ends_on=day,as_of=cutoff)
    if len(entries)!=1:
        return None
    item=entries[0]
    if item.limit_down is None or item.limit_up is None or not 0<item.limit_down<item.limit_up:
        return None
    return item


def expired_minute_review(cutoff):
    """Explain an expired local review without reading account credentials."""
    path=WORK/"v3-m1-minute-permission.reviewed.json"
    try:
        document=json.loads(path.read_text(encoding="utf-8-sig"))
        expiry=datetime.fromisoformat(document["expires_at"])
        if expiry.utcoffset() is not None and expiry<=cutoff:
            return expiry.isoformat()
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return None


def retained_iih_bounds(config,day,cutoff):
    if config.market!="TWSE":
        return None
    utc_day=cutoff.astimezone(timezone.utc).strftime("%Y%m%d")
    for path in sorted(OUT.glob(f"twse-iih-public-{utc_day}T*.receipt.json"),reverse=True):
        raw_path=path.with_name(path.name.removesuffix(".receipt.json")+".json")
        try:
            if path.stat().st_size>8192 or raw_path.stat().st_size>2_000_000:
                continue
            receipt=json.loads(path.read_text(encoding="utf-8"))
            lower,upper=validate_twse_iih_bounds(raw_path.read_bytes(),receipt,symbol=config.symbol,
                                                 trade_date=day,cutoff=cutoff,tick=config.tick)
        except (OSError,ValueError,TypeError,KeyError):
            continue
        return lower,upper,receipt
    return None


def retained_dated_bounds(config,day,cutoff):
    if config.market!="TWSE":
        return None
    for path in sorted(OUT.glob(f"twse-dated-bounds-{day:%Y%m%d}-*.receipt.json"),reverse=True):
        raw_path=path.with_name(path.name.removesuffix(".receipt.json")+".json")
        try:
            if path.stat().st_size>8192 or raw_path.stat().st_size>2_000_000:
                continue
            receipt=json.loads(path.read_text(encoding="utf-8"))
            prices=validate_twse_dated_bounds(raw_path.read_bytes(),receipt,symbol=config.symbol,
                                              trade_date=day,cutoff=cutoff,tick=config.tick)
        except (OSError,ValueError,TypeError,KeyError):
            continue
        return (*prices,receipt)
    return None


def publish(model,metadata,config,kind,cutoff,slot,*,preflight=False,launch_target=None,
            manual_intraday=False,compare_exact_q65=False):
    if compare_exact_q65 and (not preflight or kind!="intraday" or manual_intraday or launch_target):
        raise ValueError("Exact q65 is a comparison-only intraday preflight")
    comparison = {}
    today=cutoff.date()
    sessions,calendar_evidence=calendar.trading_sessions(today-timedelta(days=15),today+timedelta(days=14),cutoff)
    if not sessions or (launch_target is None and today not in sessions):
        return {"status":"calendar_or_trading_session_unavailable"}
    if launch_target is not None:
        target=next((day for day in sessions if datetime.combine(day,time(9),TW)>cutoff),None)
        if target!=launch_target or sessions.index(target)==0:
            return {"status":"launch_target_is_not_next_unopened_session"}
        reference_day=sessions[sessions.index(target)-1]
    else:
        pos=sessions.index(today)
        if pos==0 or pos+1==len(sessions):
            return {"status":"adjacent_sessions_unavailable"}
        target=sessions[pos+1] if kind=="opening" else today
        reference_day=today if kind=="opening" else sessions[pos-1]
    daily=archive.entry.daily_rows(WORK,[reference_day],cutoff)
    inputs={"calendar":calendar_evidence,"daily":proof(list(daily.values()),cutoff)}
    blocked=None; result=None; market_price=None; market_price_at=None
    reference=None
    if reference_day not in daily:
        blocked="截止前缺少官方參考收盤"
    else:
        reference=daily[reference_day].close
        corporate=action_review(config.symbol,config.market,target,target,cutoff)
        actions=corporate["actions"]
        inputs["corporate_actions"]=[list(a.row()) for a in actions]
        inputs["action_coverage"]=corporate["coverage_status"]
        coverage_at=corporate.get("coverage_available_at")
        inputs["action_coverage_evidence"]={
            "source":corporate["source"],
            "available_at":coverage_at.isoformat() if isinstance(coverage_at,datetime) else coverage_at,
            "sha256":corporate.get("coverage_sha256"),
        }
        for action in actions:
            if action.announced_at is None or action.announced_at>cutoff:
                blocked="已知公司行動缺乏公告時點"
            elif action.kind=="cash_dividend":
                reference-=action.cash_per_old_share
            elif action.kind!="issuer_share_count_change":
                blocked="公司行動需要官方參考價"
    if kind=="opening":
        dated=retained_dated_bounds(config,target,cutoff)
        if dated is not None:
            lower,reference,upper,receipt=dated
            blocked=None
            inputs["official_price_band"]=dict(source="TWSE-TWT84U-dated",lower=str(lower),
                reference=str(reference),upper=str(upper),receipt=receipt)
        if not blocked:
            result=opening_forecast(reference,model["opening"])
            result["reference_conditional_on_known_actions"]=dated is None
            result["reference_action_coverage"]=inputs.get("action_coverage")
    if kind=="intraday":
        raw=observed_minutes(config,today,cutoff)
        usable=[r for r in raw if r.available_at is not None and clock(r).known_at(cutoff)
                and r.volume_shares and r.volume_shares>0]
        inputs["minutes"]=proof(usable,cutoff)
        latest=max(usable,key=lambda r:r.bar_end_at,default=None)
        if latest is None or cutoff-latest.bar_end_at>timedelta(minutes=2):
            blocked="當下沒有已完成且新鮮的分鐘行情"
            expiry=expired_minute_review(cutoff)
            if expiry is not None:
                inputs["minute_source_review_expired_at"]=expiry
                blocked+="；本機分鐘行情審查已到複查期限"
        else:
            market_price=float(latest.close)
            market_price_at=latest.bar_end_at.isoformat()
            dated=retained_dated_bounds(config,today,cutoff)
            if dated is not None:
                _,reference,_,_=dated
                blocked=None
            bounds=official_bounds(config,today,cutoff) if not blocked and dated is None else None
            iih=retained_iih_bounds(config,today,cutoff) if not blocked and dated is None and bounds is None else None
            if not blocked:
                blocked=intraday_band_block_reason(
                    action_coverage=inputs.get("action_coverage"),
                    dated_bounds=dated is not None,
                    legal_bounds=bounds is not None or iih is not None,
                )
            live_config=replace(config,price_band=None) if blocked else config
            if dated is not None:
                lower,_,upper,receipt=dated
                inputs["official_price_band"]=dict(source="TWSE-TWT84U-dated",lower=str(lower),
                    reference=str(reference),upper=str(upper),receipt=receipt)
                live_config=replace(config,price_band=lambda _: (lower,upper))
            elif bounds is not None:
                inputs["official_price_band"]=bounds.payload()
                live_config=replace(config,price_band=lambda _: (bounds.limit_down,bounds.limit_up))
            elif iih is not None:
                lower,upper,receipt=iih
                inputs["official_price_band"]=dict(source="TWSE-IIH",lower=str(lower),upper=str(upper),receipt=receipt)
                live_config=replace(config,price_band=lambda _: (lower,upper))
            result=intraday_forecast(live_config,latest.close,reference if not blocked else latest.close,
                model["intraday"][slot],lambda item,ratio,h: transported_net(item,ratio,h,config,archive.policy.BUY_PROFILE),
                scenario_limit=lambda item,ratio: transported_limit(item,ratio,config))
    if compare_exact_q65:
        pair = dict(method="q65-exact-rational-v1",status="inputs_unavailable",serving=False,
                    slot=slot,data_cutoff=cutoff.isoformat())
        if not blocked and result is not None:
            # Use the same levels and mapped tick rules. No new return calibration.
            candidate = intraday_forecast(live_config, latest.close, reference,
                model["intraday"][slot], lambda *_: None, exact_q65=True,
                scenario_limit=lambda item,ratio: transported_limit(item,ratio,config))
            keys = ("reference_buy","touch_probability","strict_penetration_probability")
            pair.update(status="compared" if all(x.get("reference_buy") is not None
                                                 for x in (result,candidate)) else "quote_unavailable",
                        baseline={key:result.get(key) for key in keys},
                        candidate={key:candidate.get(key) for key in keys})
        comparison["q65_comparison"] = pair
    generated_at=datetime.now(timezone.utc)
    if launch_target is not None and generated_at>=datetime.combine(target,time(9),TW):
        return {"status":"target_session_already_open_no_backfill"}
    if not preflight and launch_target is None and not cutoff<=generated_at<cutoff+timedelta(minutes=1):
        return {"status":"capture_window_elapsed_no_backfill","data_cutoff":cutoff.isoformat(),
                "generated_at":generated_at.isoformat()}
    record=dict(symbol=config.symbol,market=config.market,forecast_type=kind,track="prospective",
                model_version=metadata["model_sha256"],calibration_version=MAPPED_CALIBRATION,
                as_of=cutoff,generated_at=generated_at,data_cutoff=cutoff,target_session=target.isoformat(),
                data_quality_status="blocked" if blocked else "inputs_verified",
                evidence_status="insufficient_data" if blocked else "historical_estimate",
                blocked_reason=blocked,forecast=result,current_market_price=market_price,
                current_market_price_at=market_price_at,
                source_hash=digest(inputs),input_snapshot_hash=digest(inputs),input_snapshot=inputs)
    if launch_target is not None:
        if result is None or blocked:
            return {"status":"launch_blocked","blocked_reason":blocked}
        record["publication_mode"]="launch_preopen"
    if preflight:
        return dict(**comparison,status="preflight_partial" if result and blocked else "preflight_ok" if result else "preflight_blocked",blocked_reason=blocked,
                    remaining_low_quantiles=(result or {}).get("remaining_low_quantiles"),
                    opening_reference=(result or {}).get("reference"),
                    input_snapshot_hash=record["input_snapshot_hash"],action_coverage=inputs.get("action_coverage"),
                    target_session=target.isoformat(),verified_daily_rows=len(inputs["daily"]),
                    verified_minute_rows=len(inputs.get("minutes",[])),current_market_price=market_price,
                    current_market_price_at=market_price_at,
                    official_price_band_available="official_price_band" in inputs)
    if manual_intraday:
        if result is None or blocked:
            return {"status":"manual_intraday_blocked","blocked_reason":blocked}
        if generated_at.astimezone(TW).date()!=target or generated_at.astimezone(TW).time()>=time(13,30):
            return {"status":"manual_intraday_session_closed"}
        record["track"]="current_preview"
        record["publication_mode"]="manual_intraday_current"
        for field in ("as_of","generated_at","data_cutoff"):
            record[field]=record[field].astimezone(timezone.utc).isoformat()
        record["forecast_id"]=digest(record)
        target_file=OUT/"2330-manual-intraday.json"
        tmp=target_file.with_suffix(f".{uuid4().hex}.tmp")
        tmp.write_text(json.dumps(record,allow_nan=False),encoding="utf-8")
        os.replace(tmp,target_file)
        return record
    saved=ForecastRegistry(OUT/"forecasts.sqlite3").append(
        record, observe_publication=kind=="intraday" and result is not None
    )
    if kind=="opening" and config.symbol=="2330" and config.market=="TWSE":
        # V1 is already durable. A comparison failure must never unpublish it.
        from market.services.probabilistic_opening import capture_comparison
        try:
            capture_comparison(OUT,saved)
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as error:
            print("Opening comparison unavailable:", type(error).__name__, file=sys.stderr)
    return saved


def settle(config,now):
    registry=ForecastRegistry(OUT/"forecasts.sqlite3")
    first=datetime.fromisoformat(FIRST_SCHEDULED_SESSION).date()
    local_day=now.astimezone(TW).date()
    scheduled=[("intraday",time.fromisoformat(slot)) for slot in SLOTS]+[("opening",time(20))]
    gaps=[]
    while first<=local_day:
        last=min(local_day,first+timedelta(days=89),first.replace(month=12,day=31))
        sessions,_=calendar.trading_sessions(first,last,now)
        if sessions:
            gaps.extend(registry.record_unobserved_slots(config.symbol,config.market,(
                (kind,datetime.combine(day,slot,TW)) for day in sessions for kind,slot in scheduled
            ),now))
        first=last+timedelta(days=1)
    return dict(settle_registry(config,now,registry),new_unobserved_slots=gaps)


def settle_registry(config,now,registry,*,require_conditional_returns=False):
    """Reuse the validated fee, session and corporate-action policy in research."""
    local_day=now.astimezone(TW).date()
    result_count=0
    action_errors=0
    pending_evidence=Counter()
    from prospective_v5_shadow_settlement import load_protocol
    _,_,forward_buy,forward_sell=load_protocol()
    for record in registry.pending(config.symbol,config.market):
        if record["forecast"] is None:
            continue
        if require_conditional_returns and not record.get("input_snapshot",{}).get("conditional_returns_sha256"):
            continue
        target=datetime.fromisoformat(record["target_session"]).date()
        if target>local_day:
            continue
        # Only the first five exchange sessions matter. A long-pending record
        # must not exceed the calendar reader's supported query range.
        sessions,_=calendar.trading_sessions(target,min(local_day,target+timedelta(days=90)),now)
        if not sessions:
            pending_evidence["calendar_unavailable"]+=1
            continue
        days=sessions[:5]
        daily=archive.entry.daily_rows(WORK,days,now)
        proof(list(daily.values()),now)
        try:
            corporate=action_review(config.symbol,config.market,target,days[-1],now)
        except (OSError,ValueError,sqlite3.Error):
            corporate=None
            action_errors+=1
        raw=observed_minutes(config,target,now) if record["forecast_type"]=="intraday" else []
        cutoff=datetime.fromisoformat(record["data_cutoff"])
        window=[r for r in raw if r.bar_start_at>=cutoff]
        bars=[ObservedMinute(clock(r),r.bar_start_at,r.low,r.volume_shares) for r in window
              if r.available_at is not None and r.volume_shares is not None and r.volume_shares>=0]
        published=set(record.get("settlements",{}))
        times=[time(k//60,k%60) for k in range(9*60,13*60+25)]+[time(13,30)]
        expected=[datetime.combine(target,slot,TW) for slot in times
                  if datetime.combine(target,slot,TW)>=cutoff]
        full_tape=bool(expected) and [bar.start_at for bar in bars]==expected
        if record["forecast_type"]=="intraday" and "touch" not in published and not full_tape:
            pending_evidence["incomplete_remaining_minute_window"]+=1
        if record["forecast_type"]=="opening" and "opening" not in published and target not in daily:
            pending_evidence["official_open_unavailable"]+=1
        def after_cost(entry,exit,buy_day,sell_day,dividend):
            buy=compute_buy_cash(entry,1000,trade_date=buy_day,unit="board",profile=forward_buy)["cash"]
            sell=compute_sell_cash(exit,1000,trade_date=sell_day,unit="board",profile=forward_sell)["cash"]
            return (sell+dividend*1000)/buy-1
        def horizon_review(first,last):
            if corporate is None:
                return False
            try:
                validate_cost_date(first,forward_buy)
                validate_cost_date(last,forward_sell)
            except ValueError:
                pending_evidence["cost_profile_not_verified"]+=1
                return False
            try:
                complete=action_review(config.symbol,config.market,first,last,now)["coverage_status"]=="complete"
            except (OSError,ValueError,sqlite3.Error):
                complete=False
            if not complete:
                pending_evidence["corporate_action_coverage_incomplete"]+=1
            return complete
        actions=corporate["actions"] if corporate is not None else []
        settlements=settle_forecast(record,sessions=sessions,daily=daily,future_minutes=bars,
               verified_window=full_tape,corporate_actions=actions,
               actions_complete=horizon_review,
               observed_at=now,net_return=after_cost)
        for h, outcome in settlements.items():
            if h not in published:
                minute_inputs=[r for r in window if r.available_at is not None] if h!="opening" else []
                sources=dict(daily=proof(list(daily.values()),now),minutes=proof(minute_inputs,now),
                             corporate_actions=[list(a.row()) for a in actions] if h in ("3","5") else [])
                registry.settle(record["forecast_id"],h,dict(outcome,settled_at=now.isoformat(),sources_sha256=digest(sources)))
                result_count+=1
    return {"new_settlements":result_count,"action_evidence_errors":action_errors,
            "pending_evidence_checks":dict(pending_evidence)}


def main(args=None):
    if args is None:
        args = parse_args()
        check_runtime_files(WORK, args.phase)
    config=InstrumentConfig(args.symbol,"TWSE",price_band=ordinary_band)
    now=datetime.now(timezone.utc)
    if args.phase=="settle" and args.preflight:
        print(json.dumps(dict(status="preflight_dependencies_present", phase="settle",
                              settlement_verified=False)))
        return
    if args.phase=="settle":
        print(json.dumps(settle(config,now)))
        return
    local=now.astimezone(TW)
    slot=local.strftime("%H:%M")
    if not args.manual_intraday and not args.preflight and args.launch_preopen is None and ((args.phase=="opening" and slot!="20:00") or (args.phase=="intraday" and slot not in SLOTS)):
        print('{"status":"outside_capture_window_no_backfill"}')
        return
    if args.manual_intraday:
        if local.weekday()>=5 or not time(9,5)<=local.time()<time(13,30):
            print('{"status":"outside_manual_intraday_session"}')
            return
        slot=max(value for value in SLOTS if value<=local.strftime("%H:%M"))
        cutoff=local
    elif args.preflight:
        slot="20:00" if args.phase=="opening" else "10:30"
        cutoff=datetime.combine(local.date(),time.fromisoformat(slot),TW)
        if cutoff>local:
            cutoff-=timedelta(days=1)
    elif args.launch_preopen is not None:
        cutoff=local
    else:
        cutoff=local.replace(second=0,microsecond=0)
    metadata=json.loads((OUT/f"{args.symbol}-validation-v1.json").read_text(encoding="utf-8"))
    replay=json.loads((OUT/f"{args.symbol}-validation-v1-mapped-ticks.json").read_text(encoding="utf-8"))
    if not matches_mapped_evaluation(metadata,replay):
        raise ValueError("Model and evaluation version mismatch")
    model_path=OUT/f"{args.symbol}-empirical-v1.json"
    model_bytes=model_path.read_bytes()
    if hashlib.sha256(model_bytes).hexdigest()!=metadata["model_sha256"]:
        raise ValueError("Model hash mismatch")
    model=json.loads(model_bytes)
    if (not args.preflight and datetime.fromisoformat(model["trained_at"])>cutoff) or model["symbol"]!=args.symbol:
        raise ValueError("Model scope or as-of mismatch")
    output=publish(model,metadata,config,args.phase,cutoff,slot,preflight=args.preflight,
                   launch_target=args.launch_preopen,manual_intraday=args.manual_intraday,
                   compare_exact_q65=args.compare_exact_q65)
    print(json.dumps({k:v for k,v in output.items() if k!="input_snapshot"},ensure_ascii=True))


if __name__=="__main__":
    main(cli_args)
