"""Capture an isolated 08:45 opening baseline from locally observed evidence."""
import argparse
import hashlib
import json
from datetime import date,datetime,time,timedelta,timezone

from run_probabilistic_core_cycle import (
    TW, WORK, OUT as V1, calendar, archive, action_review, proof,
    retained_dated_bounds, ordinary_band, settle_registry,
)
import django
django.setup()

from market.services.news_intelligence import research_snapshot
from market.services.probabilistic_core import InstrumentConfig, MAPPED_CALIBRATION, opening_forecast
from market.services.probabilistic_registry import ForecastRegistry, digest
from market.services.core_research_windows import trading_session
from market.services.core_v2_npa import try_capture_forecast
from core_v2_overnight import snapshot

ROOT=WORK/"core-v2"
NEWS=WORK/"news-intelligence-v1.sqlite3"
SLOT=time(8,45)


def build_inputs(config,cutoff,target):
    sessions,calendar_evidence=calendar.trading_sessions(target-timedelta(days=15),target,cutoff)
    if target not in sessions or not sessions.index(target):
        return {},None,"calendar_or_reference_session_unavailable"
    prior=sessions[sessions.index(target)-1]
    daily=archive.entry.daily_rows(WORK,[prior],cutoff)
    overseas=snapshot(target,cutoff)
    inputs={"calendar":calendar_evidence,"daily":proof(list(daily.values()),cutoff),
            "overnight_market":overseas,
            "overnight_status":("captured_for_internal_research" if any(overseas.values())
                                else "no_recent_licensed_capture_before_cutoff")}
    inputs["news"]=research_snapshot(NEWS,config.market,config.symbol,cutoff,confirmed=True) if NEWS.is_file() else None
    calendar_snapshot=ROOT/"event-calendar-reviewed.json"
    if calendar_snapshot.is_file():
        schedule=json.loads(calendar_snapshot.read_text(encoding="utf-8-sig"))
        if datetime.fromisoformat(schedule["observed_no_later_than"])<=cutoff:
            inputs["scheduled_event_context"]=schedule
    dated=retained_dated_bounds(config,target,cutoff)
    if dated:
        lower,reference,upper,receipt=dated
        inputs["official_reference"]=dict(lower=str(lower),reference=str(reference),upper=str(upper),receipt=receipt)
        return inputs,reference,None
    if prior not in daily:
        return inputs,None,"reference_close_unavailable"
    reference=daily[prior].close
    corporate=action_review(config.symbol,config.market,target,target,cutoff)
    inputs["company_actions"]=[list(action.row()) for action in corporate["actions"]]
    inputs["company_action_coverage"]=corporate["coverage_status"]
    for action in corporate["actions"]:
        if not action.announced_at or action.announced_at>cutoff:
            return inputs,None,"action_timing_unavailable"
        if action.kind=="cash_dividend":
            reference-=action.cash_per_old_share
        elif action.kind!="issuer_share_count_change":
            return inputs,None,"official_reference_required_for_action"
    return inputs,reference,None


def preopen(config,cutoff,*,inspect_target=None):
    target=inspect_target or cutoff.astimezone(TW).date()
    inputs,reference,blocked=build_inputs(config,cutoff,target)
    model_bytes=(V1/f"{config.symbol}-empirical-v1.json").read_bytes()
    metadata=json.loads((V1/f"{config.symbol}-validation-v1.json").read_text(encoding="utf-8"))
    model_hash=hashlib.sha256(model_bytes).hexdigest()
    model=json.loads(model_bytes)
    if model_hash!=metadata["model_sha256"] or model["symbol"]!=config.symbol:
        raise ValueError("Frozen V1 model integrity mismatch")
    if datetime.fromisoformat(model["trained_at"])>cutoff:
        reference,blocked=None,"model_not_available_at_cutoff"
    baseline=opening_forecast(reference,model["opening"]) if reference is not None else None
    if baseline:
        baseline.update(reference_conditional_on_known_actions="official_reference" not in inputs,
                        reference_action_coverage=inputs.get("company_action_coverage"))
    summary=dict(status="baseline_ready" if baseline else "blocked",blocked_reason=blocked,
                 target_session=target.isoformat(),opening=baseline,
                 overnight_status=inputs.get("overnight_status"),adjusted_price=None,
                 confirmed_news=len((inputs.get("news") or {}).get("events",[])))
    if inspect_target:
        return dict(summary,mode="read_only_preflight",observed_at=cutoff.isoformat(),forecast_written=False)
    generated=datetime.now(timezone.utc)
    if not cutoff<=generated<cutoff+timedelta(minutes=1):
        return {"status":"capture_window_elapsed_no_backfill"}
    saved=ForecastRegistry(ROOT/"preopen.sqlite3").append(dict(
        symbol=config.symbol,market=config.market,forecast_type="opening",track="prospective",
        target_session=cutoff.date().isoformat(),publication_mode="core_v2_preopen_research_baseline",
        data_cutoff=cutoff,as_of=cutoff,generated_at=generated,model_version=model_hash,
        calibration_version=MAPPED_CALIBRATION,data_quality_status="blocked" if blocked else "inputs_verified",
        evidence_status="insufficient_data" if blocked else "historical_estimate",forecast=baseline,
        blocked_reason=blocked,input_snapshot=inputs,input_snapshot_hash=digest(inputs),source_hash=digest(inputs),
        overnight_status=inputs.get("overnight_status"),confirmed_news=summary["confirmed_news"],
        adjustment_status="unestimated_insufficient_matched_PIT",
    ))
    npa_status=try_capture_forecast(WORK,"preopen",saved)
    return dict(status="baseline_ready" if saved["forecast"] else "blocked",forecast_id=saved["forecast_id"],
                npa_status=npa_status,
                generated_at=saved["generated_at"],target_session=saved["target_session"])


def settle_opening(config,now):
    research=ForecastRegistry(ROOT/"preopen.sqlite3")
    rows=research.list(config.symbol,config.market,"opening",limit=90)
    if not rows:
        return {"status":"no_observed_preopen_forecasts","settled":0}
    formal=ForecastRegistry(V1/"forecasts.sqlite3").list(config.symbol,config.market,"opening",limit=90)
    evening={r["target_session"]:r for r in formal if r.get("forecast") and r.get("publication_mode")!="launch_preopen"
             and datetime.fromisoformat(r["data_cutoff"]).astimezone(TW).time()==time(20)}
    unsettled={date.fromisoformat(r["target_session"]):r for r in rows if r.get("forecast")
               and not r.get("settlements",{}).get("opening")}
    daily=archive.entry.daily_rows(WORK,list(unsettled),now) if unsettled else {}
    count=0
    for day,r in unsettled.items():
        if day not in daily or datetime.combine(day,time(13,30),TW)>now:
            continue
        actual=float(daily[day].open)
        estimated=r["forecast"]["predicted_open"]
        interval=r["forecast"]["opening_price_quantiles"]
        counterpart=evening.get(day.isoformat())
        evidence_sha256=digest(proof([daily[day]],now))
        research.settle(r["forecast_id"],"opening",dict(actual_open=actual,absolute_error=abs(actual-estimated),
            interval_hit=interval["p10"]<=actual<=interval["p90"],observed_at=now.isoformat(),
            evidence_sha256=evidence_sha256,settled_at=now.isoformat(),sources_sha256=evidence_sha256,
            matched_evening_forecast_id=counterpart["forecast_id"] if counterpart else None,
            matched_evening_absolute_error=abs(actual-counterpart["forecast"]["predicted_open"]) if counterpart else None))
        count+=1
    return {"status":"settlement_checked","settled":count,"return_settlement":settle_registry(config,now,research)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--inspect-target", type=date.fromisoformat,
                        help="Read-only future session check using the actual clock; no forecast is saved.")
    parser.add_argument("--settle",action="store_true")
    args=parser.parse_args()
    now=datetime.now(TW)
    cutoff=datetime.combine(now.date(),SLOT,TW)
    config=InstrumentConfig("2330","TWSE",price_band=ordinary_band)
    if args.settle:
        result=settle_opening(config,now) if now.strftime("%H:%M")=="20:07" and trading_session(
            WORK/"v3-calendar-observations.sqlite3",now)=="open" else {"status":"outside_settlement_window"}
    elif args.inspect_target:
        if datetime.combine(args.inspect_target,time(9),TW)<=now:
            parser.error("Inspection target must still be unopened")
        result=preopen(config,now,inspect_target=args.inspect_target)
    elif not cutoff<=now<cutoff+timedelta(minutes=1):
        result={"status":"outside_preopen_window_no_backfill"}
    else:
        session=trading_session(WORK/"v3-calendar-observations.sqlite3",now)
        if session!="open":
            result={"status":session,"forecast_written":False}
        else:
            result=preopen(config,cutoff)
    print(json.dumps(result,ensure_ascii=True))


if __name__=="__main__":
    main()
