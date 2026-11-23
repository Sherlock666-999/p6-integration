"""MySQL cache and background refresh for complete Fugle one-minute bars."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from market.models import (
    Instrument, InstitutionalFlowDaily, MarketIndexMinuteCandle, MinuteCandle,
    MinuteCandleSubscription, MinuteCandleSyncState, ProviderControl, StockEvaluation,
)
from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.services.composite_entry_model import RULES_VERSION as COMPOSITE_RULES_VERSION
from market.services.market_data import _bulk_create_upsert
from market.services.intraday_entry_model import (
    MinuteBar, RULES_VERSION, classify_completed_bars, minute_bar_completed_by,
    walk_forward_backtest,
)


TAIPEI = ZoneInfo("Asia/Taipei")
ACTIVE_PROVIDER = FugleMinuteCandleProvider.name
ACCOUNT_PROVIDER = "FugleRestProvider"
HISTORY_DAYS = 90
ACTIVE_SECONDS = 180
LIVE_REFRESH_SECONDS = 20
HISTORY_REFRESH_SECONDS = 12 * 60 * 60


def request_minute_refresh(instrument, *, now=None):
    now = now or timezone.now()
    if not instrument.active or instrument.asset_type != Instrument.AssetType.ORDINARY_STOCK:
        return False
    with transaction.atomic():
        MinuteCandleSubscription.objects.filter(active_until__lte=now).delete()
        row = MinuteCandleSubscription.objects.select_for_update().filter(instrument=instrument).first()
        if row is None:
            active = MinuteCandleSubscription.objects.filter(active_until__gt=now).count()
            if active >= settings.INTRADAY_MAX_ACTIVE_SYMBOLS:
                return False
            MinuteCandleSubscription.objects.create(
                instrument=instrument,
                active_until=now + timedelta(seconds=ACTIVE_SECONDS), last_seen_at=now,
            )
        else:
            row.active_until = now + timedelta(seconds=ACTIVE_SECONDS)
            row.last_seen_at = now
            row.save(update_fields=["active_until", "last_seen_at"])
    return True


def _provider():
    if settings.INTRADAY_QUOTE_MODE != "fugle":
        return None, "INTRADAY_PROVIDER_DISABLED"
    if not settings.FUGLE_API_KEY:
        return None, "API_KEY_NOT_CONFIGURED"
    if not settings.DEBUG and (
        not settings.INTRADAY_PUBLIC_REALTIME_AUTHORIZED
        or not settings.HISTORICAL_PUBLIC_DATA_AUTHORIZED
    ):
        return None, "PUBLIC_DISPLAY_NOT_AUTHORIZED"
    return FugleMinuteCandleProvider(settings.FUGLE_API_KEY, timeout=settings.INTRADAY_TIMEOUT_SECONDS), None


def _reserve_vendor_request(now):
    """Share Fugle's existing 45/minute budget and 2-second spacing with quote/history."""
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=ACCOUNT_PROVIDER)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        now_utc = now.astimezone(ZoneInfo("UTC"))
        window_start = now_utc.replace(second=0, microsecond=0)
        if control.window_started_at != window_start:
            control.window_started_at = window_start
            control.requests_in_window = 0
        if control.requests_in_window >= settings.INTRADAY_MAX_REQUESTS_PER_MINUTE:
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return False
        if control.next_request_at and control.next_request_at > now:
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return False
        if control.backoff_until and control.backoff_until > now:
            return False
        control.requests_in_window += 1
        control.next_request_at = now + timedelta(seconds=settings.INTRADAY_MIN_REQUEST_INTERVAL_SECONDS)
        control.save(update_fields=["window_started_at", "requests_in_window", "next_request_at", "updated_at"])
        return True


def _bar_records(instrument, rows, fetched_at):
    complete = [row for row in rows if minute_bar_completed_by(row.started_at, fetched_at)]
    if not complete:
        return 0
    objects = [MinuteCandle(
        instrument=instrument, started_at=row.started_at, trade_date=row.started_at.astimezone(TAIPEI).date(),
        open=row.open, high=row.high, low=row.low, close=row.close,
        volume_lots=row.volume_lots, source=ACTIVE_PROVIDER, completed=True,
    ) for row in complete]
    _bulk_create_upsert(
        MinuteCandle.objects, objects,
        unique_fields=["instrument", "started_at"],
        update_fields=["trade_date", "open", "high", "low", "close", "volume_lots", "source", "completed"],
    )
    return len(objects)


def _record_failure(state, code, now, retry_seconds=30):
    retry_at = now + timedelta(seconds=max(10, retry_seconds))
    with transaction.atomic():
        if code.startswith("UPSTREAM_"):
            control, _ = ProviderControl.objects.get_or_create(provider=ACCOUNT_PROVIDER)
            control = ProviderControl.objects.select_for_update().get(pk=control.pk)
            control.failure_count += 1
            control.last_error_code = code
            if control.backoff_until is None or retry_at > control.backoff_until:
                control.backoff_until = retry_at
            control.save(update_fields=["failure_count", "last_error_code", "backoff_until", "updated_at"])
        state = MinuteCandleSyncState.objects.select_for_update().get(pk=state.pk)
        state.status = MinuteCandleSyncState.Status.PARTIAL if state.row_count else MinuteCandleSyncState.Status.FAILED
        state.last_error_code = code
        state.next_attempt_at = retry_at
        state.save(update_fields=["status", "last_error_code", "next_attempt_at", "updated_at"])


def _latest_trade_date(local_now):
    if local_now.time() < time(9, 0):
        end = local_now.date() - timedelta(days=1)
    elif local_now.time() >= time(16, 30):
        end = local_now.date()
    else:
        end = local_now.date() - timedelta(days=1)
    return end


def _in_session(local_now):
    return local_now.weekday() < 5 and time(9, 0) <= local_now.time() <= time(13, 31)


def _refresh_symbol(instrument, *, provider, now):
    state, _ = MinuteCandleSyncState.objects.get_or_create(instrument=instrument)
    if state.next_attempt_at and state.next_attempt_at > now:
        return False
    local_now = now.astimezone(TAIPEI)
    changed = False
    try:
        if _in_session(local_now) and (
            state.intraday_fetched_at is None
            or (now - state.intraday_fetched_at).total_seconds() >= LIVE_REFRESH_SECONDS
        ) and _reserve_vendor_request(now):
            rows = provider.fetch_intraday(instrument.symbol)
            fetched = timezone.now()
            inserted = _bar_records(instrument, rows, fetched)
            latest = max((row.started_at + timedelta(minutes=1) for row in rows if row.started_at + timedelta(minutes=1) <= fetched), default=None)
            state.intraday_fetched_at = fetched
            state.latest_completed_at = latest or state.latest_completed_at
            state.last_error_code = ""
            state.status = MinuteCandleSyncState.Status.OK if inserted or state.row_count else MinuteCandleSyncState.Status.PARTIAL
            state.next_attempt_at = fetched + timedelta(seconds=LIVE_REFRESH_SECONDS)
            changed = True
        end_date = _latest_trade_date(local_now)
        due_history = (
            state.historical_fetched_at is None
            or (now - state.historical_fetched_at).total_seconds() >= HISTORY_REFRESH_SECONDS
            or (local_now.time() >= time(16, 30) and (state.history_data_end is None or state.history_data_end < local_now.date()))
        )
        if due_history and _reserve_vendor_request(now):
            start_date = end_date - timedelta(days=HISTORY_DAYS - 1)
            rows = provider.fetch_historical(instrument.symbol, start_date, end_date)
            fetched = timezone.now()
            _bar_records(instrument, rows, fetched)
            state.historical_fetched_at = fetched
            if rows:
                state.history_data_start = min(row.started_at.astimezone(TAIPEI).date() for row in rows)
                state.history_data_end = max(row.started_at.astimezone(TAIPEI).date() for row in rows)
            state.last_error_code = ""
            state.status = MinuteCandleSyncState.Status.OK
            changed = True
        if changed:
            ProviderControl.objects.filter(
                provider=ACCOUNT_PROVIDER,
                backoff_until__isnull=False,
                backoff_until__lte=timezone.now(),
            ).update(failure_count=0, backoff_until=None, last_error_code=None)
            cutoff_date = timezone.localtime(timezone.now(), TAIPEI).date() - timedelta(days=120)
            MinuteCandle.objects.filter(instrument=instrument, trade_date__lt=cutoff_date).delete()
            candles = list(MinuteCandle.objects.filter(instrument=instrument, completed=True).order_by("-started_at")[:1])
            if candles:
                state.latest_completed_at = candles[0].started_at + timedelta(minutes=1)
            state.row_count = MinuteCandle.objects.filter(instrument=instrument, completed=True).count()
            state.next_attempt_at = timezone.now() + timedelta(seconds=LIVE_REFRESH_SECONDS)
            state.save()
            from market.services.stock_evaluations import queue_entry_if_input_changed
            queue_entry_if_input_changed(instrument)
        return changed
    except IntradayProviderError as exc:
        _record_failure(state, exc.code, timezone.now(), exc.retry_after_seconds or 30)
    except Exception as exc:
        _record_failure(state, f"MINUTE_SYNC_{type(exc).__name__}"[:64], timezone.now(), 60)
    return False


def sync_active_minute_candles(*, limit=3, now=None):
    now = now or timezone.now()
    provider, error = _provider()
    if error:
        subscriptions = list(MinuteCandleSubscription.objects.filter(active_until__gt=now).select_related("instrument")[:10])
        results = []
        for subscription in subscriptions:
            state, _ = MinuteCandleSyncState.objects.get_or_create(instrument=subscription.instrument)
            state.status = MinuteCandleSyncState.Status.PARTIAL if state.row_count else MinuteCandleSyncState.Status.UNAVAILABLE
            state.last_error_code = error
            state.save(update_fields=["status", "last_error_code", "updated_at"])
            results.append({"symbol": subscription.instrument.symbol, "exchange": subscription.instrument.exchange,
                            "status": state.status, "updated": False, "error_code": error})
        return results or [{"symbol": "", "status": error}]
    MinuteCandleSubscription.objects.filter(active_until__lte=now).delete()
    symbols = list(
        MinuteCandleSubscription.objects.filter(active_until__gt=now)
        .select_related("instrument").order_by("-last_seen_at").values_list("instrument_id", flat=True)[:max(1, min(limit, 10))]
    )
    results = []
    for instrument_id in symbols:
        instrument = Instrument.objects.filter(pk=instrument_id, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK).first()
        if not instrument:
            continue
        changed = _refresh_symbol(instrument, provider=provider, now=now)
        state = MinuteCandleSyncState.objects.get(instrument=instrument)
        results.append({
            "symbol": instrument.symbol, "exchange": instrument.exchange,
            "status": state.status, "updated": changed,
            "latest_completed_at": state.latest_completed_at.isoformat() if state.latest_completed_at else None,
            "row_count": state.row_count, "error_code": state.last_error_code or None,
        })
        # Do not spin against Fugle's shared provider interval in one scheduler turn.
        break
    return results


def _json_safe(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def build_entry_evaluation(instrument, *, now=None):
    """Build latest saved-rule result from stored complete candles, never from last trade."""
    from market.services.intraday_entry_model import RATINGS
    from market.services.composite_entry_model import combine_entry_signals, market_signal, institutional_signal, news_signal
    from market.services.entry_market_data import market_context_for, institutional_context_for, INDEX_BY_MARKET

    now = now or timezone.now()
    qs = MinuteCandle.objects.filter(instrument=instrument, completed=True).order_by("started_at")
    rows = list(qs)
    bars = [MinuteBar(row.started_at, row.open, row.high, row.low, row.close, row.volume_lots) for row in rows]
    payload_for_hash = [
        [bar.started_at.isoformat(), str(bar.open), str(bar.high), str(bar.low), str(bar.close), bar.volume_lots]
        for bar in bars
    ]
    data_as_of = rows[-1].started_at + timedelta(minutes=1) if rows else None
    grouped = {}
    for bar in bars:
        grouped.setdefault(bar.started_at.astimezone(TAIPEI).date(), []).append(bar)
    dates = sorted(grouped)
    latest_result = {
        "rating": None, "status": "暫不評級", "confidence": "待驗證",
        "confidence_reason": "缺少足量、同期間且時間向前的樣本外驗證；不提供上漲機率。",
        "rules_version": COMPOSITE_RULES_VERSION, "individual_rules_version": RULES_VERSION,
        "validity_period": "完成資料不足",
        "reasons": ["尚無可用的完整分鐘K。"], "main_risks": ["缺少確認收完的分鐘OHLCV或歷史同時段量能。"],
        "missing": ["完整分鐘 OHLCV", "至少10個歷史同時段交易日"],
        "continuation_risk": "無法判定", "invalidation": "資料不足時不得套用盤中評級。",
        "data_as_of": data_as_of.isoformat() if data_as_of else None,
        "market_state": "顯示最近有效盤中資料" if data_as_of else "尚無資料",
        "preliminary_rating": None, "preliminary_last_session_rating": None,
        "preliminary_status": "個股量價暫估不可用",
        "composite": {"rules_version": COMPOSITE_RULES_VERSION, "status": "資料不足", "rating": None,
                      "confidence": "待驗證", "missing": ["個股量價評估尚未完成"]},
        "composite_backtest": {"status": "未驗證（影子累積中）", "sample_count": 0,
                               "reason": "目前未保存同一批歷史時點的指數、法人及新聞版本；不得以現在新聞回填歷史。",
                               "news_increment": "待驗證"},
    }
    backtest = walk_forward_backtest([grouped[key] for key in dates]) if dates else walk_forward_backtest([])
    backtest.pop("samples", None)
    if dates:
        prior_sessions = [grouped[key] for key in dates[:-1]][-20:]
        current = grouped[dates[-1]]
        signal = classify_completed_bars(current, prior_sessions)
        if signal.get("available"):
            oos = backtest["levels"][signal["rating"]]
            confidence = oos["confidence"]
            train_n = oos["training"]["count"]
            test_n = oos["out_of_sample"]["count"]
            valid_till = "本交易日；按訊號後下一根可成交K起算30根有效分鐘K"
            local_now = now.astimezone(TAIPEI)
            if _in_session(local_now) and (now - signal["data_as_of"]).total_seconds() > 300:
                signal_missing = ["最新已收完分鐘K超過5分鐘未更新"]
            else:
                signal_missing = []
            if signal_missing:
                latest_result = {
                    **latest_result,
                    "missing": signal_missing,
                    "reasons": ["分鐘K資料已過期，暫不沿用盤中評級。"],
                    "preliminary_status": "個股量價資料過期",
                }
            else:
                actionable = (
                    _in_session(local_now)
                    and local_now.date() == dates[-1]
                    and local_now.time() < time(12, 30)
                    and signal["data_as_of"].astimezone(TAIPEI).date() == local_now.date()
                )
                current_status = "已評級" if actionable else (
                    "尾盤暫不進場" if _in_session(local_now) and local_now.date() == dates[-1]
                    else "盤後參考"
                )
                technical = {
                    "rating_code": signal["rating_code"],
                    "last_session_rating_code": signal["rating_code"],
                    "continuation_risk": signal["continuation_risk"],
                }
                market_context = market_context_for(instrument, current[-1])
                stock_return_from_prior_close = (
                    current[-1].close / prior_sessions[-1][-1].close - 1
                    if prior_sessions and prior_sessions[-1] and prior_sessions[-1][-1].close
                    else signal["day_return"]
                )
                market_factor = market_signal(market_context, stock_return_from_prior_close)
                flow_context = institutional_context_for(instrument)
                flow_factor = institutional_signal(flow_context)
                news_state = StockEvaluation.objects.filter(instrument=instrument).values(
                    "news_status", "news_result", "news_version", "news_input_hash",
                ).first()
                news_factor = news_signal(
                    news_state["news_status"] if news_state else "idle",
                    news_state["news_result"] if news_state else {},
                )
                composite = combine_entry_signals(technical, market_factor, flow_factor, news_factor)
                composite_ready = composite.get("rating") is not None
                headline_rating = composite.get("rating") if actionable else None
                last_composite_rating = composite.get("rating") if not actionable else None
                latest_result = {
                    "rating": headline_rating,
                    "last_session_rating": last_composite_rating,
                    "rating_code": composite.get("rating_code") if actionable and composite_ready else None,
                    "actionable": bool(actionable and composite_ready),
                    "status": (current_status if composite_ready else "綜合評級資料不足"),
                    "confidence": composite.get("confidence", "待驗證"),
                    "confidence_reason": composite.get("confidence_reason", "綜合評級尚未完成樣本外驗證。"),
                    "rules_version": COMPOSITE_RULES_VERSION,
                    "individual_rules_version": RULES_VERSION,
                    "validity_period": valid_till if actionable else "最近交易日參考；不是目前進場訊號，下次交易時段須重新評估",
                    "reasons": composite.get("reasons") or signal["reasons"][:2],
                    "main_risks": [signal["reasons"][2], *composite.get("missing", [])],
                    "continuation_risk": signal["continuation_risk"],
                    "invalidation": signal["invalidation"],
                    "missing": composite.get("missing", []),
                    "data_as_of": signal["data_as_of"].isoformat(),
                    "market_state": "使用最後一根已收完分鐘K；" + ("目前交易時段內" if actionable else "盤後／尾盤僅作參考"),
                    "preliminary_rating": signal["rating"] if actionable else None,
                    "preliminary_last_session_rating": None if actionable else signal["rating"],
                    "preliminary_rating_code": signal["rating_code"],
                    "preliminary_status": "個股量價暫估" if actionable else "個股量價最近交易日暫估",
                    "composite": composite,
                    "base_rating": composite.get("base_rating"),
                    "base_rating_code": composite.get("base_rating_code"),
                    "factor_adjustment": composite.get("factor_adjustment", 0),
                    "adjustment_reason": composite.get("adjustment_reason", ""),
                    "cross_factor_conflict": composite.get("cross_factor_conflict", False),
                    "news_conflict": composite.get("news_conflict", False),
                    "risk_cap_applied": composite.get("risk_cap_applied", False),
                    "risk_cap_effects": composite.get("risk_cap_effects", []),
                    "market": market_factor,
                    "institutions": flow_factor,
                    "news_signal": news_factor,
                    "composite_backtest": {"status": "未驗證（影子累積中）", "sample_count": 0,
                        "reason": "目前未保存同一批歷史時點的指數、法人及新聞版本；不得以現在新聞回填歷史。",
                        "news_increment": "待驗證"},
                    "metrics": {
                        "day_return": signal["day_return"], "short_trend": signal["short_trend"],
                        "same_time_volume_ratio": signal["volume_ratio"],
                        "minute_volume_ratio": signal["minute_volume_ratio"], "vwap": signal["vwap"],
                    },
                    "backtest": backtest,
                }
                if not composite_ready:
                    latest_result["status"] = "綜合評級資料不足"
                    latest_result["actionable"] = False
                    latest_result["missing"] = composite.get("missing", [])
    latest_result["backtest"] = backtest
    composite_backtest = latest_result.get("composite_backtest") or {}
    composite_backtest["baseline_v1"] = {
        "rules_version": RULES_VERSION,
        "sample_count": backtest.get("sample_count", 0),
        "training_count": backtest.get("training_count", 0),
        "out_of_sample_count": backtest.get("out_of_sample_count", 0),
        "period": backtest.get("out_of_sample_period"),
    }
    level_name = latest_result.get("preliminary_rating") or latest_result.get("preliminary_last_session_rating")
    if level_name:
        composite_backtest["baseline_v1"]["same_level_out_of_sample"] = (
            backtest.get("levels", {}).get(level_name, {}).get("out_of_sample", {})
        )
    latest_result["composite_backtest"] = composite_backtest
    latest_result["composite_rules_version"] = COMPOSITE_RULES_VERSION
    latest_result["model_validation_status"] = f"{COMPOSITE_RULES_VERSION} 未經時間向前樣本外驗證；僅供影子累積"
    latest_result["calculated_at"] = now.isoformat()
    index_code = INDEX_BY_MARKET.get(instrument.exchange, "")
    index_snapshot = list(MarketIndexMinuteCandle.objects.filter(
        index_code=index_code, completed=True,
        trade_date__gte=(dates[-1] - timedelta(days=30) if dates else now.astimezone(TAIPEI).date() - timedelta(days=30)),
    ).order_by("trade_date", "started_at").values_list(
        "trade_date", "started_at", "open", "high", "low", "close", "turnover_amount",
    )) if index_code else []
    flow_snapshot = list(InstitutionalFlowDaily.objects.filter(
        exchange=instrument.exchange, symbol=instrument.symbol,
    ).order_by("-trade_date").values_list(
        "trade_date", "foreign_net_shares", "trust_net_shares", "dealer_net_shares",
    )[:5])
    news_state = StockEvaluation.objects.filter(instrument=instrument).values_list(
        "news_status", "news_version", "news_input_hash",
    ).first()
    input_snapshot = {
        "rules": latest_result.get("rules_version", COMPOSITE_RULES_VERSION),
        "individual_rules": RULES_VERSION,
        "exchange": instrument.exchange, "symbol": instrument.symbol, "stock_bars": payload_for_hash,
        "index_bars": [list(row) for row in index_snapshot],
        "institutional_flow": [list(row) for row in flow_snapshot],
        "news": list(news_state) if news_state else ["idle", 0, ""],
    }
    input_hash = sha256(json.dumps(input_snapshot, ensure_ascii=False, default=str, separators=(",", ":")).encode("utf-8")).hexdigest()
    return _json_safe(latest_result), data_as_of, input_hash
