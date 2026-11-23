"""Read the latest persisted completed minute session for one exact instrument."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from market.models import (
    Instrument, MarketIndexMinuteSyncState, MinuteCandle, MinuteCandleSyncState,
)
from market.services.entry_market_data import institutional_context_for, market_context_for


TAIPEI = ZoneInfo("Asia/Taipei")


def _stamp(row):
    return row.started_at.isoformat()


def _completed_context(instrument, latest):
    if latest is None:
        return {"status": "missing", "missing": ["同股票、同交易日的已收完分鐘K"]}
    market_context = market_context_for(instrument, latest)
    institutional = institutional_context_for(instrument)
    return {"market": market_context, "institutional_flow": institutional}


def intraday_series_payload(instrument, *, now=None):
    current = now or timezone.now()
    latest = MinuteCandle.objects.filter(instrument=instrument, completed=True).order_by("-started_at").first()
    sync = MinuteCandleSyncState.objects.filter(instrument=instrument).first()
    index_code = "IX0001" if instrument.exchange == Instrument.Exchange.TWSE else "IX0043"
    index_sync = MarketIndexMinuteSyncState.objects.filter(index_code=index_code).first()
    if latest is None:
        return {
            "symbol": instrument.symbol, "market": instrument.exchange, "instrument_name": instrument.name,
            "status": "missing", "trade_date": None, "data_as_of": None, "source": None,
            "volume_unit": "張（分鐘整股成交量）", "rows": [],
            "sync": {"status": sync.status if sync else "waiting", "error_code": sync.last_error_code if sync else None},
            "market_context": None, "institutional_flow": None,
            "message": "此股票目前沒有可讀取的已收完分鐘K；不以逐筆報價拼接K線。",
        }
    trade_date = latest.trade_date
    candles = list(MinuteCandle.objects.filter(
        instrument=instrument, trade_date=trade_date, completed=True,
    ).order_by("started_at"))
    # Explicit gap rows keep elapsed-time spacing visible without inventing OHLCV.
    rows = []
    previous = None
    for candle in candles:
        if previous is not None:
            missing = int((candle.started_at - previous.started_at).total_seconds() // 60) - 1
            for offset in range(1, min(missing, 300) + 1):
                at = previous.started_at + timedelta(minutes=offset)
                rows.append({"started_at": at.isoformat(), "gap": True, "open": None, "high": None,
                             "low": None, "close": None, "volume_lots": None})
        rows.append({
            "started_at": _stamp(candle), "gap": False,
            "open": format(candle.open, ".2f"), "high": format(candle.high, ".2f"),
            "low": format(candle.low, ".2f"), "close": format(candle.close, ".2f"),
            "volume_lots": candle.volume_lots,
        })
        previous = candle
    local_now = current.astimezone(TAIPEI)
    completed_at = latest.started_at + timedelta(minutes=1)
    age_seconds = max(0, int((current - completed_at).total_seconds()))
    same_day = local_now.date() == trade_date
    if same_day and (local_now.hour < 13 or (local_now.hour == 13 and local_now.minute < 30)):
        status = "stale" if age_seconds > 300 else "current_session"
    elif same_day:
        status = "closed_session"
    else:
        status = "latest_saved_session"
    context = _completed_context(instrument, latest)
    return {
        "symbol": instrument.symbol, "market": instrument.exchange, "instrument_name": instrument.name,
        "status": status, "trade_date": trade_date.isoformat(), "data_as_of": completed_at.isoformat(),
        "fetched_at": sync.intraday_fetched_at.isoformat() if sync and sync.intraday_fetched_at else None,
        "age_seconds": age_seconds, "source": latest.source,
        "volume_unit": "張（分鐘整股成交量）", "rows": rows,
        "sync": {
            "status": sync.status if sync else "waiting",
            "history_data_start": sync.history_data_start.isoformat() if sync and sync.history_data_start else None,
            "history_data_end": sync.history_data_end.isoformat() if sync and sync.history_data_end else None,
            "error_code": sync.last_error_code if sync and sync.last_error_code else None,
        },
        "market_context": context["market"],
        "institutional_flow": context["institutional_flow"],
        "market_index_sync": {
            "index_code": index_code, "status": index_sync.status if index_sync else "waiting",
            "latest_completed_at": index_sync.latest_completed_at.isoformat() if index_sync and index_sync.latest_completed_at else None,
            "error_code": index_sync.last_error_code if index_sync and index_sync.last_error_code else None,
        },
        "message": "只回傳資料庫內同一股票與交易日已收完分鐘K；缺分鐘已標成空隙，沒有補造K線。",
    }
