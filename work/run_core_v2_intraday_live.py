"""Independent TWSE 2330 minute observation and five-minute research runner."""
import argparse
from contextlib import closing
from dataclasses import replace
from datetime import datetime,time,timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from time import sleep

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))

from market.services.core_research_windows import TAIPEI, trading_session
from market.services.core_v2_five_minute_returns import VERSION as RETURN_VERSION, conditionals

ROOT=WORK/"core-v2"/"intraday-live"
MODEL=WORK/"core-v2"/"intraday-5m-research-model-v1.json"
MODEL_SHA256="abc4986543d172473e33ae1d2fd60448a584fe071c1227608b7c5f5a32b82df0"
RETURN_MODEL=WORK/"core-v2"/"intraday-5m-conditional-returns-v1.json"
RETURN_VALIDATION=WORK/"core-v2"/"intraday-5m-conditional-returns-validation-v1.json"
CALENDAR=WORK/"v3-calendar-observations.sqlite3"
GRANT=WORK/"v3-m1-minute-permission.reviewed.json"
SOURCE_CACHE="v3-cached-minute-observations.sqlite3"
PROTECTED=frozenset((time(9,4),time(10,29),time(11,59),time(12,59)))
MODEL_SLOTS=tuple(range(5,270,5))
FORECAST_SECOND=24
DEADLINE_SECOND=50
LOCK="intraday-live.lock"


def phases(at):
    local=at.astimezone(TAIPEI)
    if local.weekday()>=5 or not time(9)<=local.time()<time(13,30):
        return None,None,None
    minute=local.replace(second=0,microsecond=0)
    num=local.hour*60+local.minute-540
    action=None
    if 1<=num<=265 and 4<=local.second<16 and minute.time() not in PROTECTED:
        action="capture"
    elif num in MODEL_SLOTS and FORECAST_SECOND<=local.second<DEADLINE_SECOND:
        action="forecast"
    return minute,num,action


def load_model():
    raw=MODEL.read_bytes()
    model=json.loads(raw)
    if (hashlib.sha256(raw).hexdigest()!=MODEL_SHA256 or model["schema"]!="core-v2-5m-empirical-v1"
        or (model["market"],model["symbol"])!=("TWSE","2330")
        or sorted(map(int,model["slots"]))!=list(MODEL_SLOTS)):
        raise ValueError("Research model integrity mismatch")
    return model


def load_return_model(price_model):
    try:
        raw=RETURN_MODEL.read_bytes()
        result=json.loads(raw)
        validation=json.loads(RETURN_VALIDATION.read_bytes())
        digest=hashlib.sha256(raw).hexdigest()
        date=datetime.fromisoformat(result["trained_at"])
        if (date.utcoffset() is None or result["schema"]!=RETURN_VERSION or validation["schema"]!=RETURN_VERSION
                or validation["model_sha256"]!=digest or len(validation["folds"])!=3
                or result["price_sha256"]!=MODEL_SHA256 or result["source_proofs"]!=price_model["source_proofs"]
                or result["train_last_date"]!=price_model["train_last_date"]
                or result["training_dates"]!=price_model["training_dates"]
                or sorted(map(int,result["slots"]))!=list(MODEL_SLOTS)):
            return None
        return digest,result
    except (OSError,ValueError,KeyError,TypeError):
        return None


class Journal:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS operation(
                kind TEXT NOT NULL, minute TEXT NOT NULL, started_at TEXT NOT NULL,
                finished_at TEXT, status TEXT, requested INTEGER, revision TEXT,
                PRIMARY KEY(kind,minute))""")
            db.execute("CREATE INDEX IF NOT EXISTS capture_revision ON operation(revision,finished_at)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=2)

    def start(self,kind,minute,now):
        with closing(self.connect()) as db, db:
            return bool(db.execute("INSERT OR IGNORE INTO operation(kind,minute,started_at) VALUES(?,?,?)",
                                   (kind,minute.isoformat(),now.isoformat())).rowcount)

    def finish(self,kind,minute,status,now,*,requested=False,revision=None):
        with closing(self.connect()) as db, db:
            db.execute("""UPDATE operation SET finished_at=?,status=?,requested=?,revision=?
                WHERE kind=? AND minute=? AND finished_at IS NULL""",
                (now.isoformat(),status,int(requested),revision,kind,minute.isoformat()))

    def committed(self,revision,cutoff):
        with closing(self.connect()) as db:
            return db.execute("SELECT 1 FROM operation WHERE revision=? AND finished_at<=? LIMIT 1",
                              (revision,cutoff.isoformat())).fetchone() is not None


def capture_minute(root,minute,clock):
    from django.conf import settings
    from django.test.utils import override_settings
    from market.providers.intraday import IntradayProviderError
    from market.providers.minute_candles import FugleMinuteCandleProvider
    from market.services.fugle_minute_permission import reviewed_minute_permission
    from market.services.fugle_readonly_control import configured_control
    from market.services.research_minute_source import ResearchMinuteSourceStore
    now=clock()
    try:
        grant=reviewed_minute_permission(settings.FUGLE_API_KEY,GRANT,now=now,scope="m1")
        control=configured_control(settings.FUGLE_API_KEY)
        if not control or not control.path.is_file():
            return "shared_control_unavailable",False,None
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return "permission_or_ledger_unavailable",False,None
    if phases(clock())!=(minute,minute.hour*60+minute.minute-540,"capture"):
        return "capture_window_elapsed",False,None
    requested=False
    try:
        with override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=GRANT):
            receipt=FugleMinuteCandleProvider(settings.FUGLE_API_KEY,timeout=5).fetch_intraday_receipt()
        requested=True
        if receipt.received_at.astimezone(TAIPEI).date()!=minute.date():
            return "capture_session_mismatch",True,None
        cache=root/SOURCE_CACHE
        # Preserve the complete licensed receipt. Index just the recent window
        # on repeat requests to avoid rewriting the entire session every minute.
        start=minute-timedelta(minutes=4) if cache.is_file() else None
        result=ResearchMinuteSourceStore(cache).ingest(receipt,permission_sha256=grant["sha256"],index_from=start)
        if result.get("market_date")!=minute.date().isoformat():
            return "provider_session_unavailable",True,None
        return result["status"],True,result["response_sha256"]
    except IntradayProviderError as error:
        return error.code,bool(getattr(error,"fugle_request_attempted",False)),None
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        return "invalid_or_unavailable_minute_receipt",requested,None


def latest_bar(root,journal,minute,cutoff):
    from market.services.fugle_minute_permission import SOURCE
    from market.services.research_price_store import ResearchPriceStore
    cache=root/SOURCE_CACHE
    if not cache.is_file():
        return None
    rows=ResearchPriceStore(cache).as_of(exchange="TWSE",symbol="2330",timeframe="1m",source=SOURCE,
        start_at=minute-timedelta(minutes=3),end_at=minute,prediction_at=cutoff)
    return next((row for row in reversed(rows) if row.bar_end_at<=minute and (row.volume_shares or 0)>0 and
                 minute-row.bar_end_at<=timedelta(minutes=1) and journal.committed(row.revision,cutoff)),None)


def estimate(model,num,row,config,reference):
    from bisect import bisect_left,bisect_right
    from market.services.probabilistic_core import legal_passive_price
    summary=model["slots"][str(num)]
    price=float(row.close)
    forecast={"remaining_low_quantiles":{name:price*(1+value) for name,value in
              zip(("p10","p50","p90"),summary["quantiles"])},
              "reference_buy":None,"touch_probability":None,"strict_penetration_probability":None,
              "returns":None,"samples":model["training_dates"]}
    if reference is None:
        return forecast
    limit=legal_passive_price(config,Decimal(str(forecast["remaining_low_quantiles"]["p50"])),row.close,reference)
    if limit is None:
        return forecast
    low=summary["low"]
    threshold=float(limit/row.close-1)
    forecast.update(reference_buy=float(limit),touch_probability=bisect_right(low,threshold+1e-12)/len(low),
                    strict_penetration_probability=bisect_left(low,threshold-1e-12)/len(low))
    return forecast


def legal_band(config,day,cutoff):
    from run_probabilistic_core_cycle import (
        action_review,archive,calendar,official_bounds,proof,retained_dated_bounds,retained_iih_bounds,
    )
    dated=retained_dated_bounds(config,day,cutoff)
    if dated:
        lower,reference,upper,receipt=dated
        return lower,reference,upper,{"kind":"dated_official","receipt":receipt}
    official=official_bounds(config,day,cutoff)
    iih=None if official else retained_iih_bounds(config,day,cutoff)
    if not official and not iih:
        return None
    actions=action_review(config.symbol,config.market,day,day,cutoff)
    if actions["coverage_status"]!="complete":
        return None
    sessions,calendar_evidence=calendar.trading_sessions(day-timedelta(days=15),day,cutoff)
    if day not in sessions or not sessions.index(day):
        return None
    prior=sessions[sessions.index(day)-1]
    daily=archive.entry.daily_rows(WORK,[prior],cutoff)
    if prior not in daily:
        return None
    reference=daily[prior].close
    for action in actions["actions"]:
        if action.announced_at is None or action.announced_at>cutoff:
            return None
        if action.kind=="cash_dividend":
            reference-=action.cash_per_old_share
        elif action.kind!="issuer_share_count_change":
            return None
    lower,upper,receipt=(official.limit_down,official.limit_up,official.payload()) if official else iih
    if not lower<=reference<=upper:
        return None
    return lower,reference,upper,{"kind":"official_band_with_corporate_reference","receipt":receipt,
        "reference_daily":proof(list(daily.values()),cutoff),"calendar":calendar_evidence,
        "corporate_rows":[list(action.row()) for action in actions["actions"]],
        "corporate_coverage_sha256":actions.get("coverage_sha256")}


def forecast_slot(root,journal,model,minute,num,clock,*,return_model=None):
    from market.services.news_intelligence import research_snapshot
    from market.services.probabilistic_core import InstrumentConfig
    from market.services.probabilistic_registry import ForecastRegistry,digest
    from market.services.core_v2_npa import try_capture_forecast
    cutoff=minute.replace(second=FORECAST_SECOND)
    opened=datetime.fromisoformat(model["trained_at"])<=cutoff
    row=latest_bar(root,journal,minute,cutoff) if opened else None
    config=InstrumentConfig("2330","TWSE")
    band=legal_band(config,minute.date(),cutoff) if row else None
    inputs={"bar":list(row.row()) if row else None,"official_band":None,"confirmed_news":None}
    if band:
        lower,reference,upper,receipt=band
        inputs["official_band"]={"range":[str(lower),str(reference),str(upper)],"receipt":receipt}
        config=replace(config,price_band=lambda _:(lower,upper))
    else:
        reference=None
    cache=WORK/"news-intelligence-v1.sqlite3"
    if cache.is_file():
        # Independent completion-qualified context; it has no price coefficient.
        try:
            news=research_snapshot(cache,"TWSE","2330",cutoff,days=1,confirmed=True)
            inputs["confirmed_news"]={"hash":digest(news),"coverage":news["coverage"],
                                      "events":news["eligible_events"]}
        except (OSError,ValueError,sqlite3.Error):
            pass
    forecast=estimate(model,num,row,config,reference) if row else None
    version=MODEL_SHA256
    if forecast and forecast["reference_buy"] is not None and return_model:
        return_hash,conditional=return_model
        if datetime.fromisoformat(conditional["trained_at"])<=cutoff:
            try:
                forecast["returns"]=conditionals(conditional["slots"][str(num)],forecast["reference_buy"],row.close)
                version=digest({"price_sha256":MODEL_SHA256,"conditional_returns_sha256":return_hash})
                inputs["conditional_returns_sha256"]=return_hash
            except (ValueError,TypeError,KeyError,ArithmeticError):
                forecast["returns"]=None
    reason=("model_not_available_at_cutoff" if not opened else
            "fresh_committed_minute_missing" if not row else "official_legal_band_missing" if not band else None)
    generated=clock()
    if generated>=minute.replace(second=DEADLINE_SECOND):
        return "forecast_deadline_elapsed"
    registry=ForecastRegistry(root/"forecasts.sqlite3")
    saved=registry.append(dict(symbol="2330",market="TWSE",forecast_type="intraday",
        track="prospective",target_session=minute.date().isoformat(),nominal_slot=minute.isoformat(),
        publication_mode="core_v2_5m_research", data_cutoff=cutoff,as_of=cutoff,generated_at=generated,
        model_version=version,calibration_version=model["schema"],input_snapshot=inputs,
        input_snapshot_hash=digest(inputs),source_hash=digest(inputs),forecast=forecast,
        data_quality_status="partial" if reason and forecast else "blocked" if reason else "inputs_verified",
        evidence_status="insufficient_data" if not forecast else "historical_estimate",
        blocked_reason=reason,current_market_price=float(row.close) if row else None,
        current_market_price_at=row.bar_end_at.isoformat() if row else None))
    try_capture_forecast(WORK,"five_minute",saved)
    return saved["blocked_reason"] or "saved_research_forecast"


def run(clock):
    from market.services.news_intelligence import WorkerBusy,worker_lock
    from django.conf import settings
    if not settings.INTRADAY_READ_ONLY_CACHE:
        raise ValueError("Read-only Django settings required")
    now=clock()
    day=now.date()
    if not phases(now)[0] or trading_session(CALENDAR,now)!="open":
        return {"status":"outside_verified_session","requests":0}
    model=load_model()
    return_model=load_return_model(model)
    ROOT.mkdir(parents=True,exist_ok=True)
    try:
        with worker_lock(ROOT/LOCK):
            journal=Journal(ROOT/"operations.sqlite3")
            from market.services.probabilistic_core import InstrumentConfig
            from market.services.probabilistic_twse_bounds import capture_twse_dated_bounds
            day_key=now.replace(hour=9,minute=0,second=0,microsecond=0)
            if journal.start("official_bounds",day_key,now):
                try:
                    outcome=capture_twse_dated_bounds(
                        WORK/"probabilistic-core-v1",day=day,
                        tick=InstrumentConfig("2330","TWSE").tick,clock=clock)
                except (OSError,ValueError,TypeError,KeyError):
                    outcome="official_bounds_unavailable"
                journal.finish("official_bounds",day_key,outcome,clock(),
                               requested=outcome!="official_bounds_already_present")
            handled=None
            while not (ROOT/"disabled").exists():
                now=clock()
                minute,num,action=phases(now)
                if minute is None or now.date()!=day:
                    break
                if action and (minute,action)!=handled:
                    handled=minute,action
                    if journal.start(action,minute,now):
                        if action=="capture":
                            outcome,requested,revision=capture_minute(ROOT,minute,clock)
                        else:
                            requested,revision=False,None
                            try:
                                outcome=forecast_slot(ROOT,journal,model,minute,num,clock,return_model=return_model)
                            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                                outcome="forecast_inputs_unavailable"
                        journal.finish(action,minute,outcome,clock(),requested=requested,revision=revision)
                sleep(1.0)
    except WorkerBusy:
        return {"status":"worker_already_running","requests":0}
    return {"status":"session_finished"}


def preflight(now):
    from django.conf import settings
    from market.services.fugle_minute_permission import reviewed_minute_permission
    from market.services.fugle_readonly_control import configured_control
    model=load_model()
    return_model=load_return_model(model)
    grant=reviewed_minute_permission(settings.FUGLE_API_KEY,GRANT,now=now,scope="m1")
    control=configured_control(settings.FUGLE_API_KEY)
    with closing(sqlite3.connect(control.path.as_uri()+"?mode=ro",uri=True)) as db:
        scope,policy=db.execute("SELECT account,policy FROM control").fetchone()
    if scope!=control.account or policy!=control.policy:
        raise ValueError("Shared control scope mismatch")
    return {"status":"ready", "model_sha256":MODEL_SHA256,"training_dates":model["training_dates"],
            "conditional_returns_sha256":return_model[0] if return_model else None,
            "research_slots":len(model["slots"]),"grant_expires_at":grant["expires_at"].isoformat(),
            "account_shared_quota":json.loads(policy),"requests":0}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    import django
    django.setup()
    clock=lambda:datetime.now(TAIPEI)
    if args.check:
        result=preflight(clock())
    else:
        result=run(clock)
    print(json.dumps(result,ensure_ascii=True))


if __name__=="__main__":
    main()
