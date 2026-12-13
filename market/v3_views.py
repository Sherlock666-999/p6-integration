"""Independent V3 status contract. Existing v1 endpoints retain their semantics."""

from datetime import datetime
from pathlib import Path
import sqlite3

from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone

from market.middleware import error_response
from market.models import Instrument
from market.services.v3_status import (ResearchStatusUnavailable, archive_coverage, prediction_history, prediction_overview, prediction_status, registry_status)
from market.services.research_public_feeds import ResearchPublicFeedStore, official_input_readiness
from market.views import _json, _method, _symbol_error


def _options(request, allowed):
    failed = _method(request,"GET")
    if failed is not None:
        return None,failed
    if set(request.GET)-set(allowed)-{"as_of"} or any(len(values)!=1 for _,values in request.GET.lists()):
        return None,error_response("INVALID_QUERY","查詢參數不支援或重複。",400)
    now = timezone.now()
    raw = request.GET.get("as_of")
    if raw is None:
        return now,None
    try:
        value = datetime.fromisoformat(raw)
        if value.utcoffset() is None or value>now:
            raise ValueError()
        return value,None
    except (ValueError,TypeError):
        return None,error_response("INVALID_AS_OF","as_of須為含時區且不晚於現在的時間。",400)


def _unavailable():
    return error_response("RESEARCH_STATUS_UNAVAILABLE","研究資料目前無法驗證，暫不提供預測。",503)


def model_status(request):
    as_of,failed = _options(request,())
    if failed is not None:
        return failed
    try:
        return _json(registry_status(settings.V3_RESEARCH_ROOT,as_of=as_of))
    except ResearchStatusUnavailable:
        return _unavailable()


def historical_experiment(request,symbol):
    as_of,failed=_options(request,('horizon','limit','probability_method'))
    if failed is not None:return failed
    if symbol!='2330':return error_response('EXPERIMENT_NOT_FOUND','僅提供2330已保存研究實驗。',404)
    try:
        horizon=request.GET.get('horizon','3d');raw_limit=request.GET.get('limit','200')
        if horizon not in ('3d','5d') or not raw_limit.isascii() or not raw_limit.isdecimal():
            return error_response('INVALID_QUERY','請使用3d或5d，limit為1至200。',400)
        limit=int(raw_limit)
        if not 1<=limit<=200:return error_response('INVALID_QUERY','limit為1至200。',400)
        from market.services.research_2330_results import historical_experiment as retained
        method=request.GET.get('probability_method','platt')
        if method not in ('platt','raw_probability'):
            return error_response('INVALID_QUERY','probability_method需為platt或raw_probability。',400)
        return _json(retained(settings.V3_RESEARCH_ROOT,horizon=int(horizon[0]),limit=limit,as_of=as_of,probability_method=method))
    except (sqlite3.Error,ValueError,KeyError,TypeError,OSError):
        return _unavailable()


def research_observations(request,symbol):
    as_of,failed=_options(request,('horizon',))
    if failed is not None:return failed
    if symbol!='2330':return error_response('EXPERIMENT_NOT_FOUND','目前研究範圍為2330。',404)
    horizon=request.GET.get('horizon','3d')
    if horizon not in ('3d','5d'):return error_response('INVALID_QUERY','期限須為3d或5d。',400)
    try:
        from market.services.research_observation_status import observation_status
        return _json(observation_status(settings.V3_RESEARCH_ROOT,horizon=int(horizon[0]),as_of=as_of))
    except (sqlite3.Error,ValueError,KeyError,TypeError,OSError):return _unavailable()


def data_coverage(request):
    as_of,failed = _options(request,())
    if failed is not None:
        return failed
    path = Path(settings.V3_RESEARCH_ROOT)/"v3-public-official-feeds.sqlite3"
    try:
        result = official_input_readiness(ResearchPublicFeedStore(path),prediction_at=as_of) if path.is_file() else None
        return _json({"status":"partial","public_official_inputs":result,"servable":False,
                      "research_archives":archive_coverage(settings.V3_RESEARCH_ROOT,as_of=as_of),
                      "scope":"獨立研究庫版本列數，不是可用樣本數；未涵蓋正式產品快取或全部歷史股票。"})
    except (sqlite3.Error,ValueError,KeyError,TypeError):
        return _unavailable()


def stock_status(request,symbol,kind="short_term"):
    as_of,failed = _options(request,("market",) if kind=="overview" else ("market","horizon"))
    if failed is not None:
        return failed
    invalid = _symbol_error(symbol)
    if invalid is not None:
        return invalid
    market = request.GET.get("market", "TWSE").upper()
    if market not in {"TWSE","TPEX"}:
        return error_response("INVALID_MARKET","market僅接受TWSE或TPEX。",400)
    horizons = {"long_term":("6m","12m"),"next_limit":("1d",)}.get(kind,("3d","5d"))
    horizon = request.GET.get("horizon",horizons[0])
    if horizon not in horizons:
        return error_response("INVALID_HORIZON","預測期間不適用此端點。",400)
    try:
        query = Instrument.objects.filter(symbol=symbol,exchange=market,active=True,asset_type=Instrument.AssetType.ORDINARY_STOCK)
        instrument = query.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND","找不到可用的普通股標的。",404)
        if kind=="overview":
            report = prediction_overview(settings.V3_RESEARCH_ROOT, instrument=instrument, as_of=as_of)
            if ((market, symbol) == ("TWSE", "2330") and "as_of" not in request.GET
                    and getattr(settings, "INTRADAY_READ_ONLY_CACHE", False)):
                from market.services.fugle_minute_permission import minute_permission_status
                from market.services.research_2330_schedule_status import read_fixed_schedule

                report["evening_schedule"] = read_fixed_schedule(settings.BASE_DIR, as_of=as_of)
                report["minute_permissions"] = minute_permission_status(
                    Path(settings.BASE_DIR) / "work", getattr(settings, "FUGLE_API_KEY", ""), as_of=as_of)
            return _json(report)
        if kind == "history":
            records = prediction_history(settings.V3_RESEARCH_ROOT,exchange=instrument.exchange,symbol=symbol,
                                         horizon=int(horizon[0]),as_of=as_of)
            return _json({"symbol":symbol,"exchange":instrument.exchange,"horizon":horizon,"results":records,
                          "status":"research_only","servable":False})
        return _json(prediction_status(settings.V3_RESEARCH_ROOT,instrument=instrument,horizon=horizon,kind=kind,as_of=as_of))
    except DatabaseError:
        return error_response("DATABASE_UNAVAILABLE","資料庫目前無法使用，請稍後再試。",503)
    except ResearchStatusUnavailable:
        return _unavailable()
