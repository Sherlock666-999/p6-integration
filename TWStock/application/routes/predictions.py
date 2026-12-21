"""Read existing estimates without fitting or writing any forecast."""
from datetime import datetime
import json
from pathlib import Path
from flask import Blueprint, request, abort
from .market import lookup,limit
from ..db import query
from ..services.daily_context import comparison
from ..services.opening import current
from ..services.quant_review import read_report, status as news_status
from .. import TAIPEI

bp=Blueprint("forecasts",__name__)
REPORT=json.loads((Path(__file__).parents[1]/"services/summary.json").read_text(encoding="utf8"))
SLOTS=("09:05","10:30","12:00","13:00")


def snapshot(row):
    kind="opening" if row["session_type"]=="overnight" else "intraday"
    f=json.loads(row["payload"]) if isinstance(row["payload"],str) else row["payload"]
    return dict(symbol=row["stock_id"],market="TWSE",target_session=row["target_date"],
        forecast_type=kind,as_of=row["as_of"],data_cutoff=row["as_of"],generated_at=row["generated_at"],
        track="saved_result",forecast=f,forecast_id=f'{kind}-{row["as_of"].isoformat()}',
        evidence_status=f["evidence_status"],blocked_reason=None,model_version=row["source"],
        calibration_version="empirical-mapped-ticks-v1",settlements=[],settlement_status="not_included",
        note=row["summary"])


def records(symbol,cutoff=None):
    sql="SELECT * FROM predictions WHERE stock_id=%s"
    args=(symbol,)
    if cutoff:
        sql+=" AND generated_at <= %s"
        args+=(cutoff.replace(tzinfo=None),)
    return [snapshot(r) for r in query(sql+" ORDER BY as_of DESC LIMIT 40",args)]


@bp.get("/api/v4/forecasts/<symbol>/")
def forecasts(symbol):
    info,_ = lookup(symbol)
    slot=request.args.get("intraday_slot","10:30")
    if slot not in SLOTS:
        abort(400,description=("INVALID_INTRADAY_SLOT","不支援這個盤中時點。"))
    history=records(symbol)
    latest={k:next((r for r in history if r["forecast_type"]==k),None) for k in ("opening","intraday")}
    data=dict(**info,status="available" if history else "unavailable",history=history,forecasts=latest,
              as_of=history[0]["generated_at"] if history else None,opening_context={},
              preopen_research=None,prospective_quality_scope=dict(intraday_slot=slot))
    # Keep the saved CORE record intact, including its own generation time.
    saved = latest["opening"]
    latest["opening"] = current(saved)
    if latest["opening"] is not saved:
        data["as_of"] = latest["opening"]["generated_at"]
        data["opening_context"] = dict(source="market_open_snapshot",
            returns_model=saved["model_version"], forward_verified=False, news_applied=False)
    study = comparison(symbol, saved)
    if study:
        review = read_report(symbol, saved)
        data["news_status"] = {h: news_status(review, h) for h in ("3", "5")}
        data["daily_comparison_available"] = True
        data["decision_review"] = study["review"]
    if request.args.get("view")!="summary":
        if study:
            data["daily_comparison"] = dict(study, quant=review) if review else study
        data.update(historical_validation=None,npa_historical_bootstrap=None,prospective_counts=None,
                    quality_chart=None,cadence_research=None,npa_research=None,prospective_quality=None,
                    capture_health=None)
        if symbol==REPORT["historical_validation"]["symbol"] and history:
            data.update({k:v for k,v in REPORT.items() if k!="as_of"},quality_as_of=REPORT["as_of"])
            counts=REPORT["prospective_counts"]
            data.update(pending_prospective_forecasts_in_history=counts["pending"],
                        mature_prospective_forecasts_in_history=counts["settled"])
    return data


@bp.get("/api/v3/model-status/",defaults={"kind":"model-status","symbol":None})
@bp.get("/api/v3/data-coverage/",defaults={"kind":"data-coverage","symbol":None})
@bp.get("/api/v3/<kind>/<symbol>/")
def research(kind,symbol):
    types={"predictions":"short_term","next-limit":"next_limit","intraday-entry":"intraday",
           "long-term":"long_term","prediction-history":"history","overview":"overview",
           "experiments":"experiments","research-observations":"observations"}
    allowed={"as_of"}
    if symbol:
        if kind not in types: abort(404)
        if kind not in ("experiments","research-observations"): allowed.add("market")
        if kind!="overview":allowed.add("horizon")
        if kind=="experiments":allowed.update(("probability_method","limit"))
    if set(request.args)-allowed or any(len(v)!=1 for _,v in request.args.lists()):
        abort(400,description=("INVALID_QUERY","查詢參數不支援或重複。"))
    now=datetime.now(TAIPEI)
    try:
        cutoff=datetime.fromisoformat(request.args["as_of"]) if "as_of" in request.args else now
        if cutoff.utcoffset() is None or cutoff>now: raise ValueError()
        cutoff=cutoff.astimezone(TAIPEI)
    except ValueError:
        abort(400,description=("INVALID_AS_OF","查詢時間須含時區且不晚於現在。"))
    if kind=="model-status":
        return dict(status="research_only",as_of=cutoff,models=[],registered_artifacts=None,
                    published_models=[],predictive_edge_verified=False,site_recommendation_enabled=False,
                    control_ledger=None,note="未附 V3 私人模型。CORE 結果見 AI 智慧分析。")
    if kind=="data-coverage":
        tables=("daily_prices","minute_prices","predictions","news")
        counts={k:query("SELECT COUNT(*) AS n FROM "+k)[0]["n"] for k in tables} if "as_of" not in request.args else None
        return dict(status="partial",public_official_inputs=None,scope="展示庫實際筆數，非訓練樣本。",
                    research_archives=None,counts=counts,servable=False)
    info,stock=lookup(symbol)
    horizons={"next-limit":["1d"],"long-term":["6m","12m"]}.get(kind,["3d","5d"])
    h=request.args.get("horizon",horizons[0])
    if h not in horizons:abort(400,description=("INVALID_HORIZON","持有期不適用。"))
    entry=dict(symbol=symbol,exchange=info["market"],horizon=h,servable=False)
    if kind in ("experiments","research-observations"):
        if symbol!="2330":abort(404)
        if request.args.get("probability_method","platt") not in ("platt","raw_probability"):abort(400)
        limit(200,200)
        if kind=="experiments":
            return dict(**entry,research_only=True,status="archive_not_included",predictive_edge_verified=False,
                        artifact_sha256=None,summary=None,total_results=0,results=[])
        return dict(**entry,research_only=True,historical_replay=None,prospective=None,entry_research=None,
                    first_natural_mature_result_status=None,first_natural_prediction_status=None,
                    first_prospective_mature_result_status=None,first_prospective_prediction_status=None,
                    inspection_limit_per_archive=None,natural_trigger_provenance=None,
                    intraday_bootstrap=None,runtime_status="archive_not_included",limitations=["不散布私人帳本。"])
    if kind=="overview":
        return dict(symbol=symbol,exchange=info["market"],name=stock["name"],as_of=cutoff,products=[],
                    model_status="research_only",servable=False,evening_cycle=None,evening_schedule=None,
                    minute_permissions=None)
    if kind=="prediction-history":
        return dict(**entry,results=[],status="archive_not_included")
    if kind=="long-term":
        entry.update(research_candidate=dict(status="archive_not_included",version=None,
                    trained_at=None,training_samples=None,nonoverlapping_windows=None,fit_calls=None,
                    independent_oos_samples=None,servable=False,historical_diagnostic=None),
                    research_input=dict(status="archive_not_included",feature_version=None,
                    snapshot_at=None,recorded_at=None))
    return dict(**entry,name=stock["name"],product=types[kind],prediction_at=None,evaluated_at=cutoff,
                data_as_of=None,status="research_only",validation_status="unverified",confidence="待驗證",
                model_version=None,probability=None,expected_net_return=None,downside_risk=None,recommendation=None,
                limit_price=None,limit_range=None,missing=["no_approved_serving_model"],reason="舊策略僅供研究。")
