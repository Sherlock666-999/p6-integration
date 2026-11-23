"""Read the existing daily cache and produce a next-session zone with a fixed replay."""

from datetime import time
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.db.models import Count, Max
from django.utils import timezone

from market.models import DailyPrice, HistoricalCandle, HistoricalSeriesCache
from market.providers.trading_calendar import TradingCalendarError, official_calendar, session_dates
from market.services.next_day_range_model import (
    RULES_VERSION,
    DailyBar,
    calculate_zone,
    walk_forward_range_backtest,
)
from market.services.trading_costs import COST_ASSUMPTION_TEXT, COST_MODEL_VERSION


TAIPEI = ZoneInfo("Asia/Taipei")
MARKET_CLOSE = time(13, 30)
BACKTEST_CACHE_SECONDS = 900


def _daily_source(instrument):
    series = HistoricalSeriesCache.objects.filter(
        instrument=instrument, timeframe="D", adjusted=False, row_count__gt=0,
    ).order_by("-fetched_at", "-pk").first()
    if series:
        rows = list(series.candles.order_by("trade_date"))
        bars = [DailyBar(row.trade_date, row.open, row.high, row.low, row.close) for row in rows]
        return bars, series.source, series.fetched_at, series.data_end, series.row_count

    source = (DailyPrice.objects.filter(instrument=instrument)
              .values("source").annotate(rows=Count("pk"), latest=Max("trade_date"))
              .order_by("-rows", "-latest", "source").values_list("source", flat=True).first())
    if source:
        rows = list(DailyPrice.objects.filter(instrument=instrument, source=source).order_by("trade_date"))
        bars = [DailyBar(row.trade_date, row.open, row.high, row.low, row.close) for row in rows]
        fetched = max((row.fetched_at for row in rows), default=None)
        return bars, source, fetched, max((row.trade_date for row in rows), default=None), len(rows)
    return [], None, None, None, 0


def _year_sessions(exchange, year, *, now):
    calendar = official_calendar(exchange, year, now=now)
    return session_dates(calendar), calendar


def _sessions_for_years(exchange, years, *, now):
    dates, calendars = [], []
    for year in sorted(set(years)):
        values, calendar = _year_sessions(exchange, year, now=now)
        dates.extend(values)
        calendars.append(calendar)
    return sorted(set(dates)), calendars


def _find_target_session(exchange, now):
    local = now.astimezone(TAIPEI)
    start_year = local.date().year
    years = (start_year, start_year + 1)
    all_dates, calendars = _sessions_for_years(exchange, years, now=now)
    if local.date() in all_dates and local.timetz().replace(tzinfo=None) <= MARKET_CLOSE:
        target = local.date()
    else:
        target = next((value for value in all_dates if value > local.date()), None)
    if target is None:
        raise TradingCalendarError("NO_FUTURE_TRADING_SESSION")
    previous = next((value for value in reversed(all_dates) if value < target), None)
    if previous is None:
        raise TradingCalendarError("NO_PREVIOUS_TRADING_SESSION")
    return target, previous, calendars


def _as_price(value):
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f") if value is not None else None


def _pct(value):
    return format((value * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f") if value is not None else None


def _serialize_stats(value):
    return {
        key: (_pct(item) if key.endswith("rate") or key.endswith("return") or "adverse" in key else item)
        if isinstance(item, Decimal) else item
        for key, item in value.items()
    }


def _backtest_cache_key(instrument, bars, source):
    data_identity = "|".join(
        ":".join((bar.trade_date.isoformat(), *(str(value) if value is not None else "-"
                                               for value in (bar.open, bar.high, bar.low, bar.close))))
        for bar in bars
    )
    digest = sha256(data_identity.encode("utf-8")).hexdigest()[:20]
    return (f"next-range-backtest:{instrument.exchange}:{instrument.symbol}:{source}:"
            f"{bars[-1].trade_date.isoformat()}:{len(bars)}:{digest}:{RULES_VERSION}")


def _backtest(bars, source, instrument, *, now):
    if len(bars) < 45:
        return {
            "rules_version": RULES_VERSION, "status": "研究中", "sample_count": 0,
            "reason": "同一來源完整日 OHLC 不足 45 個交易日。",
        }
    first_year, last_year = bars[0].trade_date.year, bars[-1].trade_date.year
    try:
        sessions, _calendars = _sessions_for_years(instrument.exchange, range(first_year, last_year + 1), now=now)
    except TradingCalendarError as error:
        return {
            "rules_version": RULES_VERSION, "status": "資料不可用", "sample_count": 0,
            "reason": f"官方交易日行事曆未能取得（{error.code}）。",
        }
    key = _backtest_cache_key(instrument, bars, source)
    cached = cache.get(key)
    if cached:
        return cached
    by_date = {bar.trade_date: bar for bar in bars}
    result = walk_forward_range_backtest(by_date, [day for day in sessions if bars[0].trade_date <= day <= bars[-1].trade_date])
    result["status"] = result.pop("validation_status")
    result["training"] = _serialize_stats(result["training"])
    result["out_of_sample"] = _serialize_stats(result["out_of_sample"])
    result["reason"] = "規則固定為收盤減半個 ATR(14) 至收盤；費率假設未計券商折扣、最低費與滑價。"
    cache.set(key, result, timeout=BACKTEST_CACHE_SECONDS)
    return result


def next_session_range_payload(instrument, *, now=None):
    now = now or timezone.now()
    now = now.astimezone(TAIPEI)
    bars, source, fetched_at, data_end, row_count = _daily_source(instrument)
    base = {
        "symbol": instrument.symbol,
        "market": instrument.exchange,
        "instrument_name": instrument.name,
        "rules_version": RULES_VERSION,
        "status": "insufficient_history",
        "trial_status": "試用規則；信心待驗證",
        "range": None,
        "source": source,
        "data_as_of": data_end.isoformat() if data_end else None,
        "data_fetched_at": fetched_at.isoformat() if fetched_at else None,
        "history_row_count": row_count,
        "message": "沒有足夠的保存日線資料；不產生區間。",
        "invalidation": "開盤低於區間下緣時取消當日計畫；日線缺漏、過期或臨時休市時不沿用舊區間。",
        "backtest": {"rules_version": RULES_VERSION, "status": "研究中", "sample_count": 0,
                     "reason": "尚無足夠完整日線。"},
    }
    if source is None or not bars:
        return base

    try:
        target, previous_session, calendars = _find_target_session(instrument.exchange, now)
    except TradingCalendarError as error:
        base.update(status="calendar_unavailable", message=f"官方交易日資料暫不可用（{error.code}），不猜測下一交易日。")
        return base

    base["valid_for_date"] = target.isoformat()
    base["calendar_sources"] = [{
        "name": item["source"], "url": item["source_url"], "year": item["year"], "fetched_at": item["fetched_at"],
    } for item in calendars]
    base["backtest"] = _backtest(bars, source, instrument, now=now)

    if data_end != previous_session:
        base.update(
            status="daily_history_lagging",
            message=(f"最近日線截至 {data_end.isoformat() if data_end else '無日期'}；"
                     f"下一交易日 {target.isoformat()} 的前一交易日應為 {previous_session.isoformat()}。"
                     "等日線補齊後再產生區間。"),
        )
        return base

    by_date = {bar.trade_date: bar for bar in bars}
    calendar_sessions, _ = _sessions_for_years(
        instrument.exchange, {previous_session.year, target.year}, now=now,
    )
    previous_index = calendar_sessions.index(previous_session)
    history_dates = calendar_sessions[max(0, previous_index - 14):previous_index + 1]
    if len(history_dates) < 15:
        base.update(status="insufficient_history", message="ATR(14) 需要 15 個連續官方交易日的完整 OHLC。")
        return base
    history = [by_date.get(day) for day in history_dates]
    zone = calculate_zone(history) if all(history) else None
    if zone is None:
        base.update(status="insufficient_history", message="ATR(14) 前 15 個官方交易日的 OHLC 有缺漏或不合法。")
        return base

    base.update(
        status="ready",
        message="以前一交易日收盤與 ATR(14) 產生固定回檔區間，不構成進場評級或成交保證。",
        basis_date=zone["basis_date"].isoformat(),
        range={
            "lower": _as_price(zone["lower"]),
            "upper": _as_price(zone["upper"]),
            "atr14": _as_price(zone["atr14"]),
            "tick": _as_price(zone["tick"]),
            "basis": "以前一交易日收盤為上緣；下緣為收盤減半個 ATR(14)，向下套用普通股合法價格級距。",
            "cost_assumption": COST_ASSUMPTION_TEXT,
            "cost_model_version": COST_MODEL_VERSION,
        },
        invalidation="開盤低於區間下緣即取消當日計畫；收盤後若最新日線或官方行事曆改變，必須重算。",
    )
    return base
