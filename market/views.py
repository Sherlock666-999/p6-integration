import re
import sqlite3
from datetime import timezone as datetime_timezone
from decimal import Decimal
from django.conf import settings
from django.db import DatabaseError, connection
from django.db.models import Case, IntegerField, Max, Min, Q, When
from django.http import JsonResponse

from market.middleware import error_response
from market.models import (
    DailyPrice, Instrument, IntradayQuoteCache, MarketFundamentalSyncState, QuoteCache,
)
from market.providers.open_data import OpenDataProvider
from market.services.intraday import get_intraday_quote
from market.services.historical import get_fugle_history
from market.services.holding_analysis import holding_payload
from market.services.intraday_series import intraday_series_payload
from market.services.next_day_range import next_session_range_payload
from market.services.stock_evaluations import cached_entry_payload, cached_evaluation_payload
from market.services.stock_universe import stock_choices
from market.services.market_data import refresh_if_needed, retry_after_seconds

_SYMBOL = re.compile(r"^[A-Za-z0-9._-]{1,12}$")


def _json(data, status=200, headers=None):
    response = JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})
    for name, value in (headers or {}).items():
        response[name] = value
    return response


def _method(request, expected):
    if request.method != expected:
        return error_response(
            "METHOD_NOT_ALLOWED", "不支援此 HTTP 方法。", 405,
            headers={"Allow": expected},
        )
    return None


def _db_error():
    return error_response("DATABASE_UNAVAILABLE", "資料庫目前無法使用，請稍後再試。", 503)


def _symbol_error(symbol):
    if not _SYMBOL.fullmatch(symbol):
        return error_response("INVALID_SYMBOL", "股票代碼格式錯誤。", 400)
    return None


def _aware_iso(value):
    if value is None:
        return None
    return value.astimezone(datetime_timezone.utc).isoformat().replace("+00:00", "Z")


def instruments(request):
    failed = _method(request, "GET")
    if failed:
        return failed
    raw_query = request.GET.get("q", "")
    if len(raw_query) > 50:
        return error_response("INVALID_QUERY", "q 最多 50 個字元。", 400, field_errors={"q": "最多 50 個字元。"})
    query = raw_query.strip()
    if not query:
        return _json({"results": [], "count": 0})
    try:
        rows = list(
            Instrument.objects.filter(active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK)
            .filter(Q(symbol__istartswith=query) | Q(name__icontains=query))
            .annotate(
                match_order=Case(
                    When(symbol__iexact=query, then=0),
                    When(symbol__istartswith=query, then=1),
                    default=2,
                    output_field=IntegerField(),
                )
            )
            .order_by("match_order", "symbol", "exchange")[:20]
        )
    except DatabaseError:
        return _db_error()
    results = [
        {"symbol": row.symbol, "name": row.name, "exchange": row.exchange, "asset_type": row.asset_type}
        for row in rows
    ]
    return _json({"results": results, "count": len(results)})


def intraday_hot_stocks(request):
    failed = _method(request, "GET")
    if failed:
        return failed
    scopes = request.GET.getlist("scope")
    if scopes and scopes != ["selected"]:
        return error_response("INVALID_SCOPE", "不支援的排行範圍。", 400)
    instruments = Q(instrument__exchange=Instrument.Exchange.TWSE)
    if scopes:
        instruments = Q()
        for stock in stock_choices():
            instruments |= Q(instrument__symbol=stock["symbol"], instrument__exchange=stock["market"])
    provider = OpenDataProvider()
    try:
        refresh_result = refresh_if_needed(provider=provider)
        eligible = DailyPrice.objects.filter(
            instruments, source=provider.name,
            instrument__active=True,
            instrument__asset_type=Instrument.AssetType.ORDINARY_STOCK,
            volume_shares__isnull=False,
        )
        rank_date = eligible.aggregate(value=Max("trade_date"))["value"]
        rows = list(
            eligible.filter(trade_date=rank_date)
            .select_related("instrument")
            .order_by("-volume_shares", "instrument__symbol", "instrument__exchange")[:5]
        ) if rank_date else []
    except DatabaseError:
        return _db_error()
    headers = {"Retry-After": str(refresh_result.retry_after_seconds)} if refresh_result.retry_after_seconds else None
    return _json({
        "count": len(rows),
        "rank_date": rank_date.isoformat() if rank_date else None,
        "ranking_basis": "volume_shares",
        "source": provider.name,
        "refresh_status": refresh_result.status,
        "retry_after_seconds": refresh_result.retry_after_seconds,
        "refresh_error_code": refresh_result.error_code,
        "results": [
            {
                "symbol": row.instrument.symbol,
                "name": row.instrument.name,
                "exchange": row.instrument.exchange,
                "volume_shares": row.volume_shares,
                "close": format(row.close, ".4f") if row.close is not None else None,
            }
            for row in rows
        ],
    }, headers=headers)


def _quote_instrument(symbol, market):
    if market is None:
        market = next((row["market"] for row in stock_choices() if row["symbol"] == symbol), None)
    identity = {"exchange": market} if market else {}
    return Instrument.objects.filter(
        symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK, **identity
    ).order_by("exchange").first()


def quote(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    markets = request.GET.getlist("market")
    market = markets[0].strip().upper() if markets else None
    if markets and (len(markets) > 1 or market not in {"TWSE", "TPEX"}):
        return error_response("INVALID_MARKET", "請指定一個上市或上櫃市場。", 400)
    try:
        instrument = _quote_instrument(symbol, market)
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        provider = OpenDataProvider()
        refresh_if_needed(provider=provider)
        cached = QuoteCache.objects.filter(
            instrument=instrument, source=provider.name, data_mode=provider.data_mode
        ).first()
    except DatabaseError:
        return _db_error()
    if cached is None or cached.price is None or cached.status == QuoteCache.Status.UNAVAILABLE:
        try:
            wait = retry_after_seconds(provider=provider)
        except DatabaseError:
            return _db_error()
        headers = {"Retry-After": str(wait)} if wait else None
        return error_response("QUOTE_UNAVAILABLE", "目前沒有可用的盤後報價。", 503, headers=headers)
    return _json({
        "symbol": instrument.symbol,
        "price": format(cached.price.quantize(Decimal("0.01")), ".2f"),
        "trade_date": cached.trade_date.isoformat() if cached.trade_date else None,
        "last_trade_at": _aware_iso(cached.last_trade_at),
        "provider_asof": _aware_iso(cached.provider_asof),
        "fetched_at": _aware_iso(cached.fetched_at),
        "source": cached.source,
        "data_mode": cached.data_mode,
        "market_state": cached.market_state,
        "service_status": cached.status,
        "last_error_code": cached.last_error_code,
    })


def intraday_quote(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    markets = request.GET.getlist("market")
    market = markets[0].strip().upper() if markets else None
    if markets and (len(markets) > 1 or market not in {"TWSE", "TPEX"}):
        return error_response("INVALID_MARKET", "請指定一個上市或上櫃市場。", 400)
    try:
        instrument = _quote_instrument(symbol, market)
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        result = get_intraday_quote(instrument)
    except DatabaseError:
        return _db_error()

    if result.cache is None:
        code = result.error_code or "INTRADAY_UNAVAILABLE"
        messages = {
            "INTRADAY_PROVIDER_DISABLED": "即時行情功能尚未啟用。",
            "API_KEY_NOT_CONFIGURED": "即時行情尚未設定後端 API 金鑰。",
            "PUBLIC_DISPLAY_NOT_AUTHORIZED": "目前未授權顯示即時行情。",
        }
        headers = {"Retry-After": str(result.retry_after_seconds)} if result.retry_after_seconds else None
        return error_response(code, messages.get(code, "目前無法取得即時行情；請查看來源狀態。"), 503, headers=headers)

    cached = result.cache
    headers = {"Retry-After": str(result.retry_after_seconds)} if result.retry_after_seconds else None
    payload = {
        "symbol": instrument.symbol,
        "price": format(cached.last_trade_price, ".2f") if cached.last_trade_price is not None else None,
        "trade_date": cached.trade_date.isoformat() if cached.trade_date else None,
        "provider_date": cached.provider_date.isoformat() if cached.provider_date else None,
        "last_trade_at": _aware_iso(cached.last_trade_at),
        "provider_asof": _aware_iso(cached.provider_asof),
        "fetched_at": _aware_iso(cached.fetched_at),
        "expires_at": _aware_iso(cached.expires_at),
        "source": cached.source,
        "data_mode": cached.data_mode,
        "status": cached.status,
        "refresh_status": result.status,
        "market_state": cached.market_state,
        "is_trial": cached.is_trial,
        "is_close": cached.is_close,
        "is_delayed_close": cached.is_delayed_close,
        "last_error_code": cached.last_error_code,
        "retry_after_seconds": result.retry_after_seconds,
    }
    return _json(payload, headers=headers)


def intraday_analysis(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    market = request.GET.get("market", "").strip().upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 僅接受 TWSE 或 TPEX。", 400)
    try:
        rows = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        if market:
            rows = rows.filter(exchange=market)
        instrument = rows.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        return _json(cached_entry_payload(instrument))
    except DatabaseError:
        return _db_error()


def intraday_candles(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    market = request.GET.get("market", "").strip().upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 僅接受 TWSE 或 TPEX。", 400)
    try:
        instruments = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        if market:
            instruments = instruments.filter(exchange=market)
        instrument = instruments.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        return _json(intraday_series_payload(instrument))
    except DatabaseError:
        return _db_error()


def holdings(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    market = request.GET.get("market", "").strip().upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 僅接受 TWSE 或 TPEX。", 400)
    try:
        instruments = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        if market:
            instruments = instruments.filter(exchange=market)
        instrument = instruments.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        payload = holding_payload(instrument)
        sync = MarketFundamentalSyncState.objects.filter(exchange=instrument.exchange).first()
        payload["fundamental_sync"] = {
            "status": sync.status if sync else "waiting",
            "last_success_at": sync.last_success_at.isoformat() if sync and sync.last_success_at else None,
            "next_attempt_at": sync.next_attempt_at.isoformat() if sync and sync.next_attempt_at else None,
            "error_code": sync.last_error_code if sync and sync.last_error_code else None,
        }
        return _json(payload)
    except DatabaseError:
        return _db_error()


def next_range(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    market = request.GET.get("market", "").strip().upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 僅接受 TWSE 或 TPEX。", 400)
    try:
        rows = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        if market:
            rows = rows.filter(exchange=market)
        instrument = rows.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        return _json(next_session_range_payload(instrument))
    except DatabaseError:
        return _db_error()


def history(request, symbol):
    failed = _method(request, "GET")
    if failed:
        return failed
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    raw_limit = request.GET.get("limit", "60")
    if len(raw_limit) > 3 or not raw_limit.isascii() or not raw_limit.isdecimal() or not 1 <= int(raw_limit) <= 500:
        return error_response("INVALID_LIMIT", "limit 必須是 1–500 的整數。", 400, field_errors={"limit": "必須是 1–500 的整數。"})
    market = request.GET.get("market", "").strip().upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 僅接受 TWSE 或 TPEX。", 400)
    try:
        instruments = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK
        )
        if market:
            instruments = instruments.filter(exchange=market)
        instrument = instruments.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        historical = get_fugle_history(instrument, limit=int(raw_limit))
        if historical is None:
            history_rows = DailyPrice.objects.filter(instrument=instrument)
            coverage = history_rows.aggregate(
                available_start_date=Min("trade_date"),
                available_end_date=Max("trade_date"),
            )
            available_count = history_rows.count()
            available_start_date = coverage["available_start_date"]
            available_end_date = coverage["available_end_date"]
            newest = list(history_rows.order_by("-trade_date")[: int(raw_limit)])
            newest.reverse()
            rows = newest
            source = rows[-1].source if rows else "OpenDataProvider"
            status = "ok" if rows else "empty"
            refresh_status = "cached" if rows else "no_data"
            error_code = None
            fetched_at = rows[-1].fetched_at if rows else None
            expires_at = None
            data_mode = "after_hours"
            retry_after_seconds = None
        else:
            rows = historical.candles
            source = historical.source
            available_count = historical.series.row_count if historical.series is not None else len(rows)
            available_start_date = historical.series.data_start if historical.series is not None else (rows[0].trade_date if rows else None)
            available_end_date = historical.series.data_end if historical.series is not None else (rows[-1].trade_date if rows else None)
            status = historical.series.status if historical.series is not None else "unavailable"
            refresh_status = historical.refresh_status
            error_code = historical.error_code
            fetched_at = historical.series.fetched_at if historical.series is not None else None
            expires_at = historical.series.expires_at if historical.series is not None else None
            data_mode = "historical"
            retry_after_seconds = historical.retry_after_seconds
    except DatabaseError:
        return _db_error()
    payload = {
        "symbol": instrument.symbol,
        "market": instrument.exchange,
        "count": len(rows),
        "start_date": rows[0].trade_date.isoformat() if rows else None,
        "end_date": rows[-1].trade_date.isoformat() if rows else None,
        "available_count": available_count,
        "available_start_date": available_start_date.isoformat() if available_start_date else None,
        "available_end_date": available_end_date.isoformat() if available_end_date else None,
        "source": source,
        "data_mode": data_mode,
        "status": status,
        "refresh_status": refresh_status,
        "last_error_code": error_code,
        "retry_after_seconds": retry_after_seconds,
        "fetched_at": fetched_at.isoformat() if fetched_at else None,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "results": [
            {
                "trade_date": row.trade_date.isoformat(),
                "open": format(row.open, ".2f") if row.open is not None else None,
                "high": format(row.high, ".2f") if row.high is not None else None,
                "low": format(row.low, ".2f") if row.low is not None else None,
                "close": format(row.close, ".2f") if row.close is not None else None,
                "volume_shares": row.volume_shares,
                "source": row.source if hasattr(row, "source") else source,
            }
            for row in rows
        ],
    }
    headers = {"Retry-After": str(retry_after_seconds)} if retry_after_seconds else None
    return _json(payload, headers=headers)


def global_news(request):
    failed = _method(request, "GET")
    if failed:
        return failed
    symbol = request.GET.get("symbol", "").strip()
    invalid = _symbol_error(symbol)
    if invalid:
        return invalid
    raw_limit = request.GET.get("limit", "30")
    if not raw_limit.isdecimal() or not 1 <= int(raw_limit) <= 60:
        return error_response("INVALID_LIMIT", "limit 必須介於 1 到 60。", 400)
    market = request.GET.get("market", "").upper()
    if market and market not in {Instrument.Exchange.TWSE, Instrument.Exchange.TPEX}:
        return error_response("INVALID_MARKET", "market 必須是 TWSE 或 TPEX。", 400)
    try:
        instrument_query = Instrument.objects.filter(
            symbol=symbol, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK
        )
        if market:
            instrument_query = instrument_query.filter(exchange=market)
        instrument = instrument_query.order_by("exchange").first()
        if instrument is None:
            return error_response("INSTRUMENT_NOT_FOUND", "找不到可用的普通股標的。", 404)
        payload = cached_evaluation_payload(instrument, int(raw_limit))
    except DatabaseError:
        return _db_error()
    payload["instrument_name"] = instrument.name
    cache=getattr(settings,"NEWS_INTELLIGENCE_CACHE",None)
    if cache is not None:
        from market.services.news_intelligence import read_snapshot
        try:
            payload["news_intelligence"]=read_snapshot(cache,instrument.exchange,instrument.symbol,int(raw_limit))
        except (OSError,ValueError,sqlite3.Error):
            payload["news_intelligence"]={"status":"cache_unavailable","events":[]}
        from market.services.news_intelligence_sources import COMPANY_ALIASES
        if (instrument.exchange,instrument.symbol) in COMPANY_ALIASES:
            from market.services.core_v2_npa import live_weights
            from market.services.news_intelligence import utc_now
            try:
                payload["news_intelligence"]["weights"]=live_weights(cache,instrument.exchange,instrument.symbol,utc_now())
            except (OSError,ValueError,KeyError,TypeError,OverflowError,sqlite3.Error):
                payload["news_intelligence"]["weights"]={"coverage":"unavailable","applied_to_core":False}
    return _json(payload)


def healthz(request):
    failed = _method(request, "GET")
    return failed or _json({"status": "ok"})


def readyz(request):
    failed = _method(request, "GET")
    if failed:
        return failed
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return _db_error()
    return _json({"status": "ready"})


def csrf_failure(request, reason=""):
    return error_response("CSRF_FAILED", "CSRF 驗證失敗，請重新取得 token。", 403)


def not_found(request, exception=None):
    return error_response("NOT_FOUND", "找不到此 API 路徑。", 404)


def bad_request(request, exception=None):
    return error_response("INVALID_REQUEST", "請求格式錯誤。", 400)


def server_error(request):
    return error_response("INTERNAL_ERROR", "伺服器暫時無法處理請求。", 500)
