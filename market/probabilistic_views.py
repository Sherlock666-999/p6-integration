import json
import math
import re
import sqlite3
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from market.services.probabilistic_registry import ForecastRegistry, digest
from market.services.stock_universe import DEFAULT_STOCK, stock_choices
from market.services.probabilistic_opening import prior_session, read_comparison
from market.services.probabilistic_core import MAPPED_CALIBRATION, MAPPED_EVALUATION, matches_mapped_evaluation


def store_root():
    return Path(getattr(settings,"PROBABILISTIC_CORE_ROOT",settings.BASE_DIR/"work"/"probabilistic-core-v1"))


def selected_model(root,symbol,market):
    path=root/f"{symbol}-validation-v1.json"
    if path.is_symlink() or not path.is_file():
        return None
    metadata=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(metadata,dict) or (metadata.get("symbol"),metadata.get("market"))!=(symbol,market):
        return None
    replay=root/f"{symbol}-validation-v1-mapped-ticks.json"
    skill=root/f"{symbol}-validation-v1-fixed-50-skill.json"
    if not replay.is_symlink() and replay.is_file() and metadata.get("model_sha256"):
        updated=json.loads(replay.read_text(encoding="utf-8"))
        if isinstance(updated,dict) and matches_mapped_evaluation(metadata,updated):
            if not skill.is_symlink() and skill.is_file():
                comparison=json.loads(skill.read_text(encoding="utf-8"))
                if isinstance(comparison,dict) and matches_mapped_evaluation(metadata,comparison):
                    return comparison
            return updated
    return metadata


def settlement_status(row):
    if row.get("forecast") is None:
        return "blocked"
    results=row.get("settlements",{})
    if "3" in results and "5" in results:
        return "settled"
    if row["forecast_type"]=="intraday" and results.get("touch",{}).get("strict_penetration") is False:
        return "no_assumed_entry"
    if row["forecast_type"]=="intraday" and results.get("touch",{}).get("price_only") is True:
        return "price_only_settled"
    return "partial" if results else "pending"


def preopen_research(symbol,market):
    if (symbol,market)!=("2330","TWSE"):
        return {"status":"instrument_unavailable"}
    path=Path(settings.BASE_DIR)/"work"/"core-v2"/"preopen.sqlite3"
    try:
        row=next(iter(ForecastRegistry(path).list(symbol,market,"opening",limit=1)),None)
    except (OSError,ValueError,sqlite3.Error):
        return {"status":"source_unavailable"}
    if not row:
        return {"status":"not_observed"}
    fields=("forecast_id","target_session","forecast","data_cutoff","generated_at","model_version",
            "blocked_reason","publication_mode","settlements","overnight_status","confirmed_news")
    return {"status":"available" if row["forecast"] else "blocked",
            "record":{field:row.get(field) for field in fields}}


def cadence_research(symbol,market):
    if (symbol,market)!=("2330","TWSE"):
        return None
    root=Path(settings.BASE_DIR)/"work"/"core-v2"
    path=root/"intraday-cadence-auction-result.json"
    latest=None
    status="waiting_for_first_session"
    try:
        registry=ForecastRegistry(root/"intraday-live"/"forecasts.sqlite3")
        latest=next(iter(registry.list(symbol,market,"intraday",limit=1)),None)
        if latest:
            status="recorded" if latest.get("forecast") else "inputs_unavailable"
    except (OSError,ValueError,sqlite3.Error):
        status="source_unavailable"
    try:
        result=json.loads(path.read_text(encoding="utf-8"))
        conditional=None
        report=root/"intraday-5m-conditional-returns-validation-v1.json"
        if report.is_file():
            try:
                candidate=json.loads(report.read_text(encoding="utf-8"))
                if candidate["schema"]=="core-v2-5m-conditional-returns-v1":
                    conditional=[{"fold":fold["fold"],"results":fold["results"]} for fold in candidate["folds"]]
            except (OSError,ValueError,TypeError,KeyError):
                pass
        return {"track":"historical_reconstructed_development","slots":result["nominal_slots"],
                "metrics":result["aggregate"],"live_status":status,
                "conditional_returns_validation":conditional,
                "latest_research":{field:latest.get(field) for field in
                                   ("nominal_slot","data_cutoff","generated_at","blocked_reason")} if latest else None}
    except (OSError,ValueError,TypeError,KeyError):
        return None


def npa_research(symbol,market):
    if (symbol,market)!=("2330","TWSE"):
        return None
    from market.services.core_v2_npa import store_path,study_status
    try:
        return study_status(store_path(Path(settings.BASE_DIR)/"work"))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return {"status":"source_unavailable"}


def npa_historical_summary(symbol,market):
    if (symbol,market)!=("2330","TWSE"):
        return None
    root=Path(settings.BASE_DIR)/"work"/"npa-historical-bootstrap"
    path=root/"evaluation-v2.json"
    if not path.exists():
        path=root/"evaluation-v1.json"
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>10_000_000:
            return None
        data=json.loads(path.read_bytes())
        if data.get("track")!="historical_reconstructed":
            return None
        result={}
        for group,value in data["groups"].items():
            if not re.fullmatch(r"(?:evening|preopen|5m|09:05|10:30|12:00|13:00)/H[35]",group):
                continue
            block=value["blocks"][-1]
            counts=block["counts"]["validation"]
            metrics={}
            for model in ("A","B","D","E"):
                score=(block.get("models",{}).get(model,{}).get("all") or {}).get("brier")
                if type(score) in {int,float} and math.isfinite(score) and 0<=score<=1:
                    metrics[model]=score
            result[group]={"status":value["status"],"days":int(counts["days"]),"news_days":int(counts["news_days"]),
                           "stories":len(counts["stories"]),"brier":metrics}
        return {"track":"historical_reconstructed","serving":False,"groups":result}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return None


def manual_intraday(root, symbol, market, now, scheduled):
    """Only surface a same-day current preview; never add it to evaluation history."""
    local=now.astimezone(ZoneInfo("Asia/Taipei"))
    if (symbol,market)!=("2330","TWSE") or not time(9,5)<=local.time()<time(13,30):
        return None
    path=root/"2330-manual-intraday.json"
    try:
        if path.is_symlink() or path.stat().st_size>2_000_000:
            return None
        record=json.loads(path.read_bytes())
        ident=record.pop("forecast_id")
        if (digest(record)!=ident or record["publication_mode"]!="manual_intraday_current"
                or record["track"]!="current_preview"
                or (record["symbol"],record["market"],record["forecast_type"])!=(symbol,market,"intraday")
                or record["target_session"]!=local.date().isoformat()
                or record["blocked_reason"] or not isinstance(record["forecast"],dict)):
            return None
        cut=datetime.fromisoformat(record["data_cutoff"])
        generated=datetime.fromisoformat(record["generated_at"])
        if (cut.utcoffset() is None or generated.utcoffset() is None or not cut<=generated<=now
                or generated.astimezone(local.tzinfo).date()!=local.date()):
            return None
        if scheduled and datetime.fromisoformat(scheduled["data_cutoff"])>=cut:
            return None
        return dict(record,forecast_id=ident)
    except (OSError,ValueError,TypeError,KeyError):
        return None


def opening_context(root, history, now):
    """Only expose dated OHLCV and a matched comparison, never raw input proofs."""
    openings = [row for row in history if row["forecast_type"] == "opening"]
    if not openings or (openings[0]["market"], openings[0]["symbol"]) != ("TWSE", "2330"):
        return {}
    result = {}
    try:
        day = prior_session(openings[0])
        result["daily"] = day
        # Match the preceding close by exchange target, never by array adjacency.
        previous = next((row for row in openings if row["target_session"] == day["trade_date"]), None)
        if previous:
            prior = prior_session(previous)
            day["previous"] = {"trade_date": prior["trade_date"], "close": prior["close"]}
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    try:
        result["comparison"] = read_comparison(root, openings[0], now)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        result["comparison"] = None
    try:
        from market.services.core_v2_npa import opening_attribution
        result["news_research"] = opening_attribution(root.parent, openings[0])
    except (OSError, ValueError, KeyError, TypeError, OverflowError, sqlite3.Error):
        result["news_research"] = None
    return result


def _record_status(record):
    if not record:
        return "not_observed"
    if record.get("blocked_reason") or not record.get("forecast"):
        return "blocked"
    if record.get("publication_mode")=="manual_intraday_current":
        return "preview"
    # A dated ledger entry is not an assertion of freshness or future availability.
    return "recorded"


@require_GET
def forecasts(request,symbol):
    symbol=symbol.upper()
    market=request.GET.get("market","TWSE").upper()
    intraday_slot=request.GET.get("intraday_slot","10:30")
    if (not re.fullmatch(r"[A-Z0-9._-]{1,12}",symbol) or market not in ("TWSE","TPEX")
            or len(request.GET.getlist("market"))>1):
        return JsonResponse({"status":"invalid_instrument"},status=400)
    if intraday_slot not in ("09:05","10:30","12:00","13:00"):
        return JsonResponse({"status":"invalid_intraday_slot"},status=400)
    summary=request.GET.get("view")=="summary"
    root=store_root()
    try:
        listed=any((symbol,market)==(row["symbol"],row["market"]) for row in stock_choices())
        # The cycle, fees, action evidence and research stores are still 2330-only.
        # A renamed artifact, even paired with a ledger row, is not a registration.
        adapter=(symbol,market)==DEFAULT_STOCK[:2]
        metadata=selected_model(root,symbol,market) if adapter else None
        registry=ForecastRegistry(root/"forecasts.sqlite3")
        history=registry.list(symbol,market,limit=40) if adapter else []
        if any((r.get("symbol"),r.get("market"),r.get("track"))!=(symbol,market,"prospective")
               for r in history):
            raise ValueError("Cross-instrument forecast")
        version=(metadata or {}).get("model_sha256")
        calibration=MAPPED_CALIBRATION if (metadata or {}).get("evaluation_version")==MAPPED_EVALUATION else None
        if not summary:
            cumulative=registry.prospective_counts(symbol,market) if adapter else None
            capture_health=registry.capture_health(symbol,market) if adapter else None
            prospective_quality=(registry.prospective_quality(symbol,market,model_version=version,
                                 calibration_version=calibration,intraday_slot=intraday_slot) if version and calibration else None)
            view_path=root/f"{symbol}-quality-v1.json"
            quality=(json.loads(view_path.read_text(encoding="utf-8"))
                     if version and not view_path.is_symlink() and view_path.is_file() else None)
            if not isinstance(quality,dict) or (quality.get("symbol"),quality.get("market"),
                                               quality.get("model_sha256"))!=(symbol,market,version):
                quality=None
    except (OSError,ValueError,sqlite3.Error):
        return JsonResponse({"symbol":symbol,"market":market,"status":"source_unavailable"},status=503)
    # Publish view fields only. Capture evidence may contain private receipt details.
    fields={"forecast_id","symbol","market","forecast_type","track","model_version","calibration_version",
            "forecast_schema_version","as_of","generated_at","data_cutoff","target_session","forecast",
            "data_quality_status","evidence_status","blocked_reason","source_hash","input_snapshot_hash",
            "settlements","data_age_seconds","current_market_price","current_market_price_at","publication_mode"}
    output=[{k:v for k,v in row.items() if k in fields} for row in history]
    for row in output:
        row["settlement_status"]=settlement_status(row)
    slots={kind:next((row for row in output if row["forecast_type"]==kind),None)
           for kind in ("opening","intraday")}
    now=datetime.now(timezone.utc)
    preview=manual_intraday(root,symbol,market,now,slots["intraday"])
    if preview:
        slots["intraday"]={k:v for k,v in preview.items() if k in fields}
    unavailable="adapter_unavailable" if listed else "outside_selection"
    capabilities={
        "listed":listed,
        "validation":("mapped" if calibration else "baseline_only" if metadata else "not_observed")
                     if adapter else unavailable,
        "opening":_record_status(slots["opening"]) if adapter else unavailable,
        "intraday":_record_status(slots["intraday"]) if adapter else unavailable,
        "news_adjustment":"research_only" if adapter else "uncalibrated" if listed else unavailable,
    }
    response={
        "capabilities":capabilities,
        "symbol":symbol,"market":market,"status":"model_unavailable" if metadata is None
            else "forecast_not_generated" if not history else "available",
        "as_of":now.isoformat(),"forecasts":slots,"history":output,
        "opening_context":opening_context(root,history,now),
        "preopen_research":preopen_research(symbol,market),
        "prospective_quality_scope":{"model_version":version,"calibration_version":calibration,
                                     "intraday_slot":intraday_slot},
    }
    if not summary:
        response.update({
            "historical_validation":metadata,"quality_chart":quality,
            "cadence_research":cadence_research(symbol,market),
            "npa_research":npa_research(symbol,market),
            "npa_historical_bootstrap":npa_historical_summary(symbol,market),
            "prospective_counts":cumulative,"capture_health":capture_health,
            "prospective_quality":prospective_quality,
            "pending_prospective_forecasts_in_history":sum(row["settlement_status"] in ("pending","partial")
                                                          for row in output),
            "mature_prospective_forecasts_in_history":sum(row["settlement_status"]=="settled"
                                                         for row in output),
        })
    return JsonResponse(response)
