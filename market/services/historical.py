from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as datetime_timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from market.models import (
    HistoricalCandle,
    HistoricalSeriesCache,
    Instrument,
    ProviderControl,
    ProviderSymbolUse,
    RefreshState,
)
from market.providers.historical import FugleHistoricalProvider
from market.providers.intraday import IntradayProviderError


_TAIPEI = ZoneInfo("Asia/Taipei")
_ACCOUNT_PROVIDER = "FugleRestProvider"


@dataclass(frozen=True)
class HistoricalResult:
    series: HistoricalSeriesCache | None
    candles: list[HistoricalCandle]
    refresh_status: str
    source: str
    error_code: str | None = None
    retry_after_seconds: int | None = None


def build_historical_provider():
    if settings.INTRADAY_QUOTE_MODE != "fugle":
        return None
    if not settings.DEBUG and not settings.HISTORICAL_PUBLIC_DATA_AUTHORIZED:
        raise IntradayProviderError("PUBLIC_HISTORY_NOT_AUTHORIZED", 0)
    return FugleHistoricalProvider(
        settings.FUGLE_API_KEY,
        timeout=settings.INTRADAY_TIMEOUT_SECONDS,
    )


def _ceil_seconds(delta):
    return max(0, delta.days * 86_400 + delta.seconds + bool(delta.microseconds))


def _get_series(instrument, provider):
    series, _ = HistoricalSeriesCache.objects.get_or_create(
        instrument=instrument,
        source=provider.name,
        timeframe="D",
        adjusted=False,
    )
    return series


def _candles(series, limit):
    newest = list(series.candles.order_by("-trade_date")[:limit])
    newest.reverse()
    return newest


def _touch_active_symbol(provider, symbol, now):
    ProviderSymbolUse.objects.filter(provider=provider, active_until__lte=now).delete()
    use = ProviderSymbolUse.objects.filter(provider=provider, symbol=symbol).first()
    if use is None:
        active_count = ProviderSymbolUse.objects.filter(provider=provider, active_until__gt=now).count()
        if active_count >= settings.INTRADAY_MAX_ACTIVE_SYMBOLS:
            return False
        ProviderSymbolUse.objects.create(
            provider=provider,
            symbol=symbol,
            active_until=now + timedelta(seconds=settings.INTRADAY_ACTIVE_SYMBOL_SECONDS),
            last_seen_at=now,
        )
        return True
    use.active_until = now + timedelta(seconds=settings.INTRADAY_ACTIVE_SYMBOL_SECONDS)
    use.last_seen_at = now
    use.save(update_fields=["active_until", "last_seen_at"])
    return True


def _claim_refresh(instrument, provider, series, now):
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=_ACCOUNT_PROVIDER)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        scope = f"history:D:unadjusted:{instrument.symbol}"
        state, _ = RefreshState.objects.get_or_create(provider=provider.name, scope=scope)
        state = RefreshState.objects.select_for_update().get(pk=state.pk)
        series = HistoricalSeriesCache.objects.select_for_update().get(pk=series.pk)

        if series.expires_at and series.expires_at > now and not series.last_error_code:
            return None, series, "cached", None
        if state.lease_until and state.lease_until > now:
            return None, series, "busy", max(1, _ceil_seconds(state.lease_until - now))
        if state.next_retry_at and state.next_retry_at > now:
            return None, series, "cooldown", max(1, _ceil_seconds(state.next_retry_at - now))
        if control.backoff_until and control.backoff_until > now:
            return None, series, "provider_cooldown", max(1, _ceil_seconds(control.backoff_until - now))
        if not _touch_active_symbol(_ACCOUNT_PROVIDER, instrument.symbol, now):
            return None, series, "active_symbol_limit", None

        window_start = now.astimezone(datetime_timezone.utc).replace(second=0, microsecond=0)
        if control.window_started_at != window_start:
            control.window_started_at = window_start
            control.requests_in_window = 0
        if control.requests_in_window >= settings.INTRADAY_MAX_REQUESTS_PER_MINUTE:
            retry = max(1, _ceil_seconds(window_start + timedelta(minutes=1) - now))
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return None, series, "rate_limited", retry
        if control.next_request_at and control.next_request_at > now:
            retry = max(1, _ceil_seconds(control.next_request_at - now))
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return None, series, "rate_limited", retry

        token = uuid4().hex
        control.requests_in_window += 1
        control.next_request_at = now + timedelta(seconds=settings.INTRADAY_MIN_REQUEST_INTERVAL_SECONDS)
        control.save(update_fields=[
            "window_started_at", "requests_in_window", "next_request_at", "updated_at",
        ])
        state.lease_token = token
        state.lease_until = now + timedelta(seconds=settings.INTRADAY_REFRESH_LEASE_SECONDS)
        state.save(update_fields=["lease_token", "lease_until", "updated_at"])
        series.last_attempt_at = now
        series.save(update_fields=["last_attempt_at"])
        return token, series, "claimed", None


def _retry_until(failure, failure_at):
    retry = failure.retry_after_seconds
    if type(retry) is not int or retry <= 0:
        retry = 30
    failure_utc = failure_at.astimezone(datetime_timezone.utc)
    max_datetime = datetime.max.replace(tzinfo=datetime_timezone.utc)
    max_delta = max_datetime - failure_utc
    max_seconds = max(0, max_delta.days * 86_400 + max_delta.seconds)
    retry_at = getattr(failure, "retry_after_at", None)
    if retry_at is not None:
        retry_at = retry_at.astimezone(datetime_timezone.utc)
    if retry_at is not None and retry_at > failure_utc:
        return min(retry_at, max_datetime), retry
    retry = min(retry, max_seconds)
    return failure_utc + timedelta(seconds=retry), retry


def _record_failure(instrument, provider, series, token, failure, failure_at):
    retry_until, retry = _retry_until(failure, failure_at)
    scope = f"history:D:unadjusted:{instrument.symbol}"
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=_ACCOUNT_PROVIDER)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=scope, lease_token=token,
        ).first()
        if state is None:
            return False
        series = HistoricalSeriesCache.objects.select_for_update().get(pk=series.pk)
        state.lease_token = None
        state.lease_until = None
        state.next_retry_at = retry_until
        state.last_error_code = failure.code
        state.save(update_fields=[
            "lease_token", "lease_until", "next_retry_at", "last_error_code", "updated_at",
        ])

        control.failure_count += 1
        control.last_error_code = failure.code
        if control.backoff_until is None or retry_until > control.backoff_until:
            control.backoff_until = retry_until
        control.save(update_fields=["failure_count", "last_error_code", "backoff_until", "updated_at"])

        series.last_attempt_at = failure_at
        series.last_error_code = failure.code
        series.status = (
            HistoricalSeriesCache.Status.UPDATE_FAILED
            if series.row_count else HistoricalSeriesCache.Status.UNAVAILABLE
        )
        series.expires_at = retry_until
        series.save(update_fields=[
            "last_attempt_at", "last_error_code", "status", "expires_at",
        ])
        return True


def _record_success(instrument, provider, series, token, rows, attempted_at, fetched_at):
    scope = f"history:D:unadjusted:{instrument.symbol}"
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=_ACCOUNT_PROVIDER)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=scope, lease_token=token,
        ).first()
        if state is None or not state.lease_until or state.lease_until <= fetched_at:
            return False
        series = HistoricalSeriesCache.objects.select_for_update().get(pk=series.pk)
        if series.fetched_at is not None and fetched_at <= series.fetched_at:
            return False

        series.candles.all().delete()
        HistoricalCandle.objects.bulk_create([
            HistoricalCandle(
                series=series,
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume_shares=row.volume_shares,
            ) for row in rows
        ])
        series.fetched_at = fetched_at
        series.expires_at = fetched_at + timedelta(seconds=settings.HISTORICAL_CACHE_TTL_SECONDS)
        series.last_attempt_at = attempted_at
        series.last_error_code = None
        series.status = HistoricalSeriesCache.Status.OK if rows else HistoricalSeriesCache.Status.EMPTY
        series.data_start = rows[0].trade_date if rows else None
        series.data_end = rows[-1].trade_date if rows else None
        series.row_count = len(rows)
        series.save(update_fields=[
            "fetched_at", "expires_at", "last_attempt_at", "last_error_code", "status",
            "data_start", "data_end", "row_count",
        ])
        state.lease_token = None
        state.lease_until = None
        state.next_retry_at = None
        state.last_success_at = fetched_at
        state.last_error_code = None
        state.save(update_fields=[
            "lease_token", "lease_until", "next_retry_at", "last_success_at",
            "last_error_code", "updated_at",
        ])
        if control.backoff_until is None or control.backoff_until <= attempted_at:
            control.failure_count = 0
            control.backoff_until = None
            control.last_error_code = None
            control.save(update_fields=[
                "failure_count", "backoff_until", "last_error_code", "updated_at",
            ])
        return True


def get_fugle_history(instrument, *, limit=60, provider=None, now=None):
    now = now or timezone.now()
    source = provider.name if provider is not None else FugleHistoricalProvider.name
    if not instrument.active or instrument.asset_type != Instrument.AssetType.ORDINARY_STOCK:
        return HistoricalResult(None, [], "invalid_instrument", source, "INSTRUMENT_NOT_FOUND")
    try:
        provider = provider or build_historical_provider()
    except IntradayProviderError as failure:
        return HistoricalResult(None, [], "disabled", source, failure.code, failure.retry_after_seconds or None)
    if provider is None:
        return None

    if getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
        series=HistoricalSeriesCache.objects.filter(instrument=instrument,source=provider.name,
                                                    timeframe='D',adjusted=False).first()
        return HistoricalResult(series,_candles(series,limit) if series else [],'stale',provider.name,
                                'READ_ONLY_ACCEPTANCE',None)

    series = _get_series(instrument, provider)
    if series.expires_at and series.expires_at > now and not series.last_error_code:
        return HistoricalResult(
            series, _candles(series, limit), "cached", provider.name,
            series.last_error_code,
        )

    local_today = timezone.localtime(now, _TAIPEI).date()
    to_date = local_today
    from_date = to_date - timedelta(days=settings.HISTORICAL_LOOKBACK_DAYS)
    token, series, status, retry = _claim_refresh(
        instrument, provider, series, now,
    )
    if token is None:
        return HistoricalResult(
            series, _candles(series, limit), status, provider.name,
            series.last_error_code, retry,
        )

    try:
        rows = provider.fetch_daily_candles(instrument.symbol, from_date, to_date)
    except IntradayProviderError as failure:
        if failure.code == "UPSTREAM_NO_HISTORICAL_DATA":
            rows = []
        else:
            failure_at = timezone.now()
            _record_failure(instrument, provider, series, token, failure, failure_at)
            series.refresh_from_db()
            return HistoricalResult(
                series, _candles(series, limit), "failed", provider.name,
                failure.code, failure.retry_after_seconds or None,
            )

    if not rows and series.row_count:
        failure = IntradayProviderError("UPSTREAM_EMPTY_HISTORY", 30)
        failure_at = timezone.now()
        _record_failure(instrument, provider, series, token, failure, failure_at)
        series.refresh_from_db()
        return HistoricalResult(
            series, _candles(series, limit), "failed", provider.name,
            failure.code, failure.retry_after_seconds,
        )

    fetched_at = timezone.now()
    applied = _record_success(
        instrument, provider, series, token, rows, now, fetched_at,
    )
    series.refresh_from_db()
    if not applied:
        return HistoricalResult(
            series, _candles(series, limit), "stale_response", provider.name,
            "STALE_RESPONSE", settings.INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS,
        )
    return HistoricalResult(
        series, _candles(series, limit), "updated" if rows else "no_data", provider.name,
    )
