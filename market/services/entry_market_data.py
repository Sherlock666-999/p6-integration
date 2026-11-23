"""Shared index-minute and official institutional data for composite entry checks."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from market.models import (
    DailyPrice, HistoricalCandle, HistoricalSeriesCache, InstitutionalFlowDaily, InstitutionalFlowSyncState, Instrument,
    MarketIndexMinuteCandle, MarketIndexMinuteSyncState, MinuteCandleSubscription,
    StockEvaluation,
)
from market.providers.institutional_flows import InstitutionalFlowError, OfficialInstitutionalFlowProvider
from market.providers.intraday import IntradayProviderError
from market.providers.market_index import FugleIndexMinuteCandleProvider
from market.services.market_data import _bulk_create_upsert


TAIPEI = ZoneInfo("Asia/Taipei")
INDEX_BY_MARKET = {Instrument.Exchange.TWSE: "IX0001", Instrument.Exchange.TPEX: "IX0043"}
INDEX_LIVE_REFRESH_SECONDS = 20
INDEX_HISTORY_REFRESH_SECONDS = 24 * 60 * 60
FLOW_PUBLISH_AFTER = time(18, 15)


def _index_provider():
    if settings.INTRADAY_QUOTE_MODE != "fugle" or not settings.FUGLE_API_KEY:
        return None, "API_KEY_NOT_CONFIGURED" if not settings.FUGLE_API_KEY else "INTRADAY_PROVIDER_DISABLED"
    if not settings.DEBUG and not settings.HISTORICAL_PUBLIC_DATA_AUTHORIZED:
        return None, "PUBLIC_DISPLAY_NOT_AUTHORIZED"
    return FugleIndexMinuteCandleProvider(settings.FUGLE_API_KEY, timeout=settings.INTRADAY_TIMEOUT_SECONDS), None


def _reserve_fugle(now):
    from market.services.minute_candles import _reserve_vendor_request
    return _reserve_vendor_request(now)


def _store_index_rows(index_code, rows, fetched_at):
    complete = [row for row in rows if row.started_at + timedelta(minutes=1) <= fetched_at]
    objects = [MarketIndexMinuteCandle(
        index_code=index_code,
        started_at=row.started_at,
        trade_date=row.started_at.astimezone(TAIPEI).date(),
        open=row.open, high=row.high, low=row.low, close=row.close,
        turnover_amount=row.turnover_amount,
        source="FugleIndexMinuteCandleProvider", completed=True,
    ) for row in complete]
    if objects:
        _bulk_create_upsert(
            MarketIndexMinuteCandle.objects, objects,
            unique_fields=["index_code", "started_at"],
            update_fields=["trade_date", "open", "high", "low", "close", "turnover_amount", "source", "completed"],
        )
    return len(objects)


def sync_market_index_candles(*, now=None):
    """Refresh the two shared market indexes at most once per cached interval."""
    current = now or timezone.now()
    provider, error = _index_provider()
    if error:
        result = []
        for code in INDEX_BY_MARKET.values():
            state, _ = MarketIndexMinuteSyncState.objects.get_or_create(index_code=code)
            if not state.row_count:
                state.status = "unavailable"
                state.last_error_code = error
                state.save(update_fields=["status", "last_error_code", "updated_at"])
            result.append({"index_code": code, "status": state.status, "updated": False, "error_code": error})
        return result

    from market.services.minute_candles import _in_session, _latest_trade_date
    local_now = current.astimezone(TAIPEI)
    states = {}
    historical_due = []
    live_due = []
    for exchange, code in INDEX_BY_MARKET.items():
        state, _ = MarketIndexMinuteSyncState.objects.get_or_create(index_code=code)
        states[code] = (exchange, state)
        cooling_down = bool(state.last_error_code and state.next_attempt_at and state.next_attempt_at > current)
        hist_due = (
            state.historical_fetched_at is None
            or (current - state.historical_fetched_at).total_seconds() >= INDEX_HISTORY_REFRESH_SECONDS
            or (local_now.time() >= time(16, 30)
                and (state.history_data_end is None or state.history_data_end < local_now.date()))
        ) and not cooling_down
        if hist_due:
            historical_due.append((state.historical_fetched_at or timezone.make_aware(datetime.min, TAIPEI), exchange, code))
        if not cooling_down and _in_session(local_now) and (
            state.intraday_fetched_at is None
            or (current - state.intraday_fetched_at).total_seconds() >= INDEX_LIVE_REFRESH_SECONDS
        ):
            live_due.append((state.intraday_fetched_at or timezone.make_aware(datetime.min, TAIPEI), exchange, code))

    operation = "historical" if historical_due else "intraday" if live_due else ""
    candidates = historical_due if historical_due else live_due
    updated_code = None
    if candidates and _reserve_fugle(timezone.now()):
        _last_fetched, exchange, code = min(candidates)
        state = states[code][1]
        try:
            if operation == "historical":
                end_date = _latest_trade_date(local_now)
                start_date = end_date - timedelta(days=30)
                rows = provider.fetch_historical(code, start_date, end_date)
            else:
                rows = provider.fetch_intraday(code)
            fetched = timezone.now()
            _store_index_rows(code, rows, fetched)
            if operation == "historical":
                state.historical_fetched_at = fetched
                if rows:
                    state.history_data_start = min(row.started_at.astimezone(TAIPEI).date() for row in rows)
                    state.history_data_end = max(row.started_at.astimezone(TAIPEI).date() for row in rows)
            else:
                state.intraday_fetched_at = fetched
                latest = max((row.started_at + timedelta(minutes=1) for row in rows
                              if row.started_at + timedelta(minutes=1) <= fetched), default=None)
                if latest:
                    state.latest_completed_at = latest
                state.next_attempt_at = fetched + timedelta(seconds=INDEX_LIVE_REFRESH_SECONDS)
            state.row_count = MarketIndexMinuteCandle.objects.filter(index_code=code, completed=True).count()
            latest_start = MarketIndexMinuteCandle.objects.filter(
                index_code=code, completed=True,
            ).order_by("-started_at").values_list("started_at", flat=True).first()
            state.latest_completed_at = latest_start + timedelta(minutes=1) if latest_start else None
            state.status = "ok" if rows or state.row_count else "partial"
            state.last_error_code = ""
            state.save()
            updated_code = code
            _queue_active_entry_evaluations(exchange, "market_index_updated")
        except IntradayProviderError as exc:
            _index_failure(state, exc.code, timezone.now())
        except Exception as exc:
            _index_failure(state, f"INDEX_SYNC_{type(exc).__name__}"[:64], timezone.now())

    return [{
        "index_code": code, "exchange": exchange, "status": state.status,
        "updated": code == updated_code,
        "latest_completed_at": state.latest_completed_at.isoformat() if state.latest_completed_at else None,
        "turnover_unit": "新台幣元／分鐘", "row_count": state.row_count,
        "error_code": state.last_error_code or None,
    } for code, (exchange, state) in states.items()]


def _index_failure(state, code, now):
    state.status = "partial" if state.row_count else "failed"
    state.last_error_code = code
    state.next_attempt_at = now + timedelta(seconds=60)
    state.save(update_fields=["status", "last_error_code", "next_attempt_at", "updated_at"])


def _target_flow_date(local_now):
    day = local_now.date() if local_now.time() >= FLOW_PUBLISH_AFTER else local_now.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def sync_due_institutional_flows(*, now=None):
    """Fetch only latest available daily investor data; failures preserve last-good rows."""
    current = now or timezone.now()
    provider = OfficialInstitutionalFlowProvider(timeout=8)
    local_now = current.astimezone(TAIPEI)
    target = _target_flow_date(local_now)
    records = []
    for exchange in (Instrument.Exchange.TWSE, Instrument.Exchange.TPEX):
        state, _ = InstitutionalFlowSyncState.objects.get_or_create(exchange=exchange)
        if state.next_attempt_at and state.next_attempt_at > current:
            records.append(_flow_state_payload(state, updated=False))
            continue
        state.last_attempt_at = current
        try:
            rows, http_status = (
                provider.fetch_twse(target) if exchange == Instrument.Exchange.TWSE
                else provider.fetch_tpex(target)
            )
            fetched = timezone.now()
            saved_count = _save_institutional_rows(exchange, rows, fetched)
            if not saved_count:
                raise InstitutionalFlowError("NO_ORDINARY_STOCK_ROWS", http_status)
            state.status = "ok"
            state.latest_trade_date = max(row.trade_date for row in rows)
            state.last_success_at = fetched
            state.last_http_status = http_status
            state.last_error_code = ""
            state.failure_count = 0
            state.next_attempt_at = _next_flow_refresh_at(fetched)
            state.save()
            _queue_active_entry_evaluations(exchange, "institutional_flow_updated")
            records.append({**_flow_state_payload(state, updated=True), "saved_rows": saved_count})
        except InstitutionalFlowError as exc:
            _flow_failure(state, exc.code, exc.http_status, current, local_now)
            records.append(_flow_state_payload(state, updated=False))
        except Exception as exc:
            _flow_failure(state, f"INSTITUTIONAL_SYNC_{type(exc).__name__}"[:64], None, current, local_now)
            records.append(_flow_state_payload(state, updated=False))
    return records


def backfill_recent_institutional_flows(*, trading_sessions=5, now=None):
    """Backfill a bounded number of recent weekday reports for the first baseline."""
    current = now or timezone.now()
    local_now = current.astimezone(TAIPEI)
    anchor = _target_flow_date(local_now)
    days = []
    cursor = anchor
    while len(days) < max(1, min(trading_sessions, 10)):
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    provider = OfficialInstitutionalFlowProvider(timeout=8)
    output = []
    for exchange in (Instrument.Exchange.TWSE, Instrument.Exchange.TPEX):
        market_results = []
        for trade_date in days:
            if InstitutionalFlowDaily.objects.filter(exchange=exchange, trade_date=trade_date).exists():
                market_results.append({"trade_date": trade_date.isoformat(), "status": "cached", "saved_rows": 0})
                continue
            try:
                rows, status = (
                    provider.fetch_twse(trade_date) if exchange == Instrument.Exchange.TWSE
                    else provider.fetch_tpex(trade_date)
                )
                count = _save_institutional_rows(exchange, rows, timezone.now())
                market_results.append({"trade_date": trade_date.isoformat(), "status": "ok" if count else "empty",
                                       "http_status": status, "saved_rows": count})
            except InstitutionalFlowError as exc:
                market_results.append({"trade_date": trade_date.isoformat(), "status": "failed",
                                       "error_code": exc.code, "http_status": exc.http_status})
        saved_dates = list(InstitutionalFlowDaily.objects.filter(exchange=exchange)
                           .order_by("-trade_date").values_list("trade_date", flat=True).distinct()[:10])
        latest = saved_dates[0] if saved_dates else None
        state, _ = InstitutionalFlowSyncState.objects.get_or_create(exchange=exchange)
        if latest:
            state.latest_trade_date = latest
            state.status = "ok"
            state.last_success_at = timezone.now()
            state.last_http_status = 200
            state.last_error_code = ""
            state.next_attempt_at = _next_flow_refresh_at(timezone.now())
            state.save()
        output.append({"exchange": exchange, "latest_trade_date": latest.isoformat() if latest else None,
                       "days": market_results})
    return output


def _save_institutional_rows(exchange, rows, fetched_at):
    symbols = set(Instrument.objects.filter(
        exchange=exchange, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
    ).values_list("symbol", flat=True))
    objects = [InstitutionalFlowDaily(
        exchange=row.exchange, symbol=row.symbol, trade_date=row.trade_date,
        foreign_net_shares=row.foreign_net_shares, trust_net_shares=row.trust_net_shares,
        dealer_net_shares=row.dealer_net_shares, source=row.source,
        source_url=row.source_url, fetched_at=fetched_at,
    ) for row in rows if row.symbol in symbols]
    if not objects:
        return 0
    _bulk_create_upsert(
        InstitutionalFlowDaily.objects, objects,
        unique_fields=["exchange", "symbol", "trade_date"],
        update_fields=["foreign_net_shares", "trust_net_shares", "dealer_net_shares", "source", "source_url", "fetched_at"],
    )
    return len(objects)


def _flow_failure(state, code, http_status, now, local_now):
    state.failure_count += 1
    state.status = "partial" if InstitutionalFlowDaily.objects.filter(exchange=state.exchange).exists() else "failed"
    state.last_error_code = code
    state.last_http_status = http_status
    state.next_attempt_at = (
        now + timedelta(minutes=15) if local_now.time() >= FLOW_PUBLISH_AFTER
        else _next_flow_refresh_at(now)
    )
    state.save()


def _flow_state_payload(state, *, updated):
    local_now = timezone.localtime(timezone.now(), TAIPEI)
    if state.latest_trade_date == local_now.date():
        release_status = "today_published"
    elif local_now.weekday() >= 5:
        release_status = "non_trading_day"
    elif local_now.time() < FLOW_PUBLISH_AFTER:
        release_status = "today_after_close_pending"
    else:
        release_status = "today_update_pending"
    return {
        "exchange": state.exchange, "status": state.status,
        "latest_trade_date": state.latest_trade_date.isoformat() if state.latest_trade_date else None,
        "http_status": state.last_http_status, "updated": updated,
        "last_success_at": state.last_success_at.isoformat() if state.last_success_at else None,
        "release_status": release_status,
        "error_code": state.last_error_code or None,
    }


def _queue_active_entry_evaluations(exchange, reason):
    from market.services.stock_evaluations import queue_entry_if_input_changed
    subscriptions = MinuteCandleSubscription.objects.filter(
        instrument__exchange=exchange, active_until__gt=timezone.now(),
    ).select_related("instrument")
    queued = 0
    for subscription in subscriptions:
        if StockEvaluation.objects.filter(instrument=subscription.instrument, entry_version__gt=0).exists():
            state = queue_entry_if_input_changed(subscription.instrument, reason=reason)
            queued += state.entry_status == "queued"
    return queued


def market_context_for(instrument, latest_stock_bar):
    """Compare the stock to its exchange index at the same completed-minute cutoff."""
    exchange = instrument.exchange
    code = INDEX_BY_MARKET.get(exchange)
    if not code:
        return {"status": "missing", "missing": ["交易市場指數代碼"]}
    cutoff = latest_stock_bar.started_at
    trade_date = cutoff.astimezone(TAIPEI).date()
    rows = list(MarketIndexMinuteCandle.objects.filter(
        index_code=code, completed=True, trade_date__lte=trade_date,
    ).order_by("trade_date", "started_at"))
    current_rows = [row for row in rows if row.trade_date == trade_date and row.started_at <= cutoff]
    previous_dates = sorted({row.trade_date for row in rows if row.trade_date < trade_date})
    if not current_rows or not previous_dates:
        return {"status": "missing", "index_code": code, "turnover_unit": "新台幣元／分鐘",
                "missing": ["同日已收完大盤指數分鐘K", "前一交易日指數收盤"]}
    latest_index = current_rows[-1]
    if abs((cutoff - latest_index.started_at).total_seconds()) > 300:
        return {"status": "stale", "index_code": code, "data_as_of": latest_index.started_at.isoformat(),
                "turnover_unit": "新台幣元／分鐘", "missing": ["大盤指數分鐘K超過5分鐘未更新"]}
    previous_date = previous_dates[-1]
    prior_close = next(row.close for row in reversed(rows) if row.trade_date == previous_date)
    index_return = latest_index.close / prior_close - Decimal(1)
    current_turnover = sum(row.turnover_amount for row in current_rows)
    baseline = []
    for day in previous_dates[-20:]:
        elapsed = [row for row in rows if row.trade_date == day and row.started_at.astimezone(TAIPEI).time()
                   <= cutoff.astimezone(TAIPEI).time()]
        if elapsed:
            baseline.append(sum(row.turnover_amount for row in elapsed))
    if len(baseline) < 5 or not baseline:
        return {"status": "partial", "index_code": code, "data_as_of": latest_index.started_at.isoformat(),
                "change_pct": index_return * 100, "turnover_amount": current_turnover,
                "turnover_unit": "新台幣元／分鐘", "missing": ["至少5個歷史同時段指數成交金額樣本"]}
    sorted_baseline = sorted(baseline)
    mid = len(sorted_baseline) // 2
    median_turnover = sorted_baseline[mid] if len(sorted_baseline) % 2 else (sorted_baseline[mid - 1] + sorted_baseline[mid]) // 2
    ratio = Decimal(current_turnover) / Decimal(median_turnover) if median_turnover else None
    return {
        "status": "ready", "index_code": code, "data_as_of": latest_index.started_at.isoformat(),
        "change_pct": index_return * 100, "turnover_ratio": ratio,
        "turnover_amount": current_turnover, "turnover_unit": "新台幣元／分鐘",
        "comparison_sessions": len(baseline), "missing": [],
    }


def institutional_context_for(instrument):
    rows = list(InstitutionalFlowDaily.objects.filter(
        exchange=instrument.exchange, symbol=instrument.symbol,
    ).order_by("-trade_date")[:5])
    state = InstitutionalFlowSyncState.objects.filter(exchange=instrument.exchange).first()
    if not rows:
        return {"status": "missing", "latest_trade_date": None,
                "release_status": "daily_data_unavailable", "missing": ["正式盤後三大法人明細"]}
    dates = [row.trade_date for row in rows]
    daily_records = list(DailyPrice.objects.filter(
        instrument=instrument, trade_date__in=dates,
    ).values_list("trade_date", "volume_shares", "source"))
    volumes, volume_basis_source = _complete_daily_share_volume_basis(dates, daily_records)
    if not volumes:
        history_series = HistoricalSeriesCache.objects.filter(
            instrument=instrument, source="FugleHistoricalProvider", timeframe="D", adjusted=False,
            status=HistoricalSeriesCache.Status.OK,
        ).order_by("-fetched_at").first()
        if history_series:
            history_records = list(HistoricalCandle.objects.filter(
                series=history_series, trade_date__in=dates,
            ).values_list("trade_date", "volume_shares"))
            volumes, volume_basis_source = _complete_historical_share_volume_basis(dates, history_records)
    latest = rows[0]
    five_day_foreign = sum(row.foreign_net_shares for row in rows)
    five_day_trust = sum(row.trust_net_shares for row in rows)
    five_day_dealer = sum(row.dealer_net_shares for row in rows)
    enough_volume = len(rows) >= 5 and len(volumes) == len(rows)
    five_day_volume = sum(volumes.get(row.trade_date, 0) for row in rows) if enough_volume else 0
    latest_volume = volumes.get(latest.trade_date)
    return {
        "status": "ready" if latest_volume and enough_volume else "partial",
        "source": latest.source,
        "data_date": latest.trade_date.isoformat(),
        "fetched_at": latest.fetched_at.isoformat(),
        "latest_published_date": state.latest_trade_date.isoformat() if state and state.latest_trade_date else latest.trade_date.isoformat(),
        "release_status": _flow_release_status(state, latest.trade_date),
        "days_available": len(rows),
        "volume_basis_source": volume_basis_source,
        "volume_basis_unit": "股；完整五個交易日同源日K；不與分鐘張數混算" if volumes else None,
        "volume_basis_dates": sorted(day.isoformat() for day in volumes),
        "foreign_net_shares": latest.foreign_net_shares,
        "trust_net_shares": latest.trust_net_shares,
        "dealer_net_shares": latest.dealer_net_shares,
        "foreign_volume_ratio": Decimal(latest.foreign_net_shares) / Decimal(latest_volume) if latest_volume else None,
        "five_day_foreign_net_shares": five_day_foreign,
        "five_day_trust_net_shares": five_day_trust,
        "five_day_dealer_net_shares": five_day_dealer,
        "five_day_disjoint_net_shares": five_day_foreign + five_day_trust + five_day_dealer,
        "five_day_volume_shares": five_day_volume or None,
        "five_day_net_volume_ratio": Decimal(five_day_foreign + five_day_trust + five_day_dealer) / Decimal(five_day_volume) if enough_volume and five_day_volume else None,
        "missing": ([] if enough_volume and latest_volume else [
            *(["同日股票成交股數，法人比率暫不可計算"] if not latest_volume else []),
            *( ["不足5個交易日資料；近5日合計暫不可用"] if len(rows) < 5 else []),
            *(["近5日有交易日缺少股票成交股數；法人比率暫不可用"] if len(rows) >= 5 and not enough_volume else []),
        ]),
    }


def _complete_daily_share_volume_basis(trade_dates, records):
    """Accept DailyPrice only when dates and provider are consistent."""
    required = set(trade_dates)
    volumes = {day: volume for day, volume, _source in records if volume is not None and volume > 0}
    sources = {source for _day, volume, source in records if volume is not None and volume > 0}
    if required and required.issubset(volumes) and len(sources) == 1:
        return {day: volumes[day] for day in required}, next(iter(sources))
    return {}, None


def _complete_historical_share_volume_basis(trade_dates, records):
    """Accept one Fugle daily-cache series only when every requested date exists."""
    required = set(trade_dates)
    volumes = {day: volume for day, volume in records if volume is not None and volume > 0}
    if required and required.issubset(volumes):
        return {day: volumes[day] for day in required}, "FugleHistoricalProvider"
    return {}, None


def _flow_release_status(state, data_date):
    now_local = timezone.localtime(timezone.now(), TAIPEI)
    if data_date == now_local.date():
        return "當日已公布"
    if now_local.weekday() >= 5:
        return "非交易日；顯示最近已公布資料"
    if now_local.time() < FLOW_PUBLISH_AFTER:
        return "今日盤後資料待公布"
    return "已過預期公布時間；等待官方資料更新"


def _next_flow_refresh_at(now):
    """Schedule one refresh at today's expected release, or next weekday after close."""
    local_now = now.astimezone(TAIPEI)
    refresh_date = local_now.date()
    if local_now.weekday() >= 5 or local_now.time() >= FLOW_PUBLISH_AFTER:
        refresh_date += timedelta(days=1)
        while refresh_date.weekday() >= 5:
            refresh_date += timedelta(days=1)
    return datetime.combine(refresh_date, FLOW_PUBLISH_AFTER, tzinfo=TAIPEI)
