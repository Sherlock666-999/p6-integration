from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone as datetime_timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone

from market.models import (
    Instrument,
    IntradayQuoteCache,
    ProviderControl,
    ProviderSymbolUse,
    RefreshState,
)
from market.providers.intraday import (
    FixtureIntradayProvider,
    FugleRestProvider,
    IntradayProviderError,
)

_TAIPEI = ZoneInfo("Asia/Taipei")
_CLOSE_CUTOFF = time(13, 30)
_OPEN_CHECKPOINT = time(9, 0)


@dataclass(frozen=True)
class IntradayResult:
    cache: IntradayQuoteCache | None
    status: str
    error_code: str | None = None
    retry_after_seconds: int | None = None
    data_mode: str | None = None
    source: str | None = None


def build_intraday_provider():
    mode = settings.INTRADAY_QUOTE_MODE
    if mode == "disabled":
        return None
    if mode == "fixture":
        if not settings.DEBUG or not settings.INTRADAY_FIXTURE_TEST_MODE:
            raise IntradayProviderError("FIXTURE_PROVIDER_NOT_ALLOWED", 0)
        return FixtureIntradayProvider()
    if mode != "fugle":
        raise IntradayProviderError("INVALID_INTRADAY_PROVIDER_MODE", 0)
    if not settings.FUGLE_API_KEY:
        raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 3600)
    if not settings.DEBUG and not settings.INTRADAY_PUBLIC_REALTIME_AUTHORIZED:
        raise IntradayProviderError("PUBLIC_DISPLAY_NOT_AUTHORIZED", 0)
    return FugleRestProvider(settings.FUGLE_API_KEY, timeout=settings.INTRADAY_TIMEOUT_SECONDS)


def _ceil_seconds(delta):
    return max(0, delta.days * 86_400 + delta.seconds + bool(delta.microseconds))


def _close_recheck_at(provider_date, trade_date, now):
    """Hold a dated final close only until the following weekday at 09:00."""
    if provider_date is None or trade_date != provider_date or provider_date.weekday() >= 5:
        return None
    local_now = timezone.localtime(now, _TAIPEI)
    if local_now < datetime.combine(provider_date, _CLOSE_CUTOFF, tzinfo=_TAIPEI):
        return None
    next_day = provider_date + timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += timedelta(days=1)
    checkpoint = datetime.combine(next_day, _OPEN_CHECKPOINT, tzinfo=_TAIPEI)
    return checkpoint if local_now < checkpoint else None


def _confirmed_close_until(cache, now):
    if (
        cache.status != IntradayQuoteCache.Status.OK
        or cache.last_error_code
        or not cache.is_close
        or cache.is_delayed_close
        or cache.is_trial
        or cache.last_trade_price is None
        or cache.last_trade_price <= 0
    ):
        return None
    return _close_recheck_at(cache.provider_date, cache.trade_date, now)


def _cache_for(instrument, provider):
    cache, _ = IntradayQuoteCache.objects.get_or_create(
        instrument=instrument,
        source=provider.name,
        data_mode=provider.data_mode,
    )
    return cache


def _active_symbol_allowed(provider, symbol, now, *, control=None):
    control = control or ProviderControl.objects.get_or_create(provider=provider.name)[0]
    ProviderSymbolUse.objects.filter(provider=provider.name, active_until__lte=now).delete()
    use = ProviderSymbolUse.objects.filter(provider=provider.name, symbol=symbol).first()
    if use is None:
        active_count = ProviderSymbolUse.objects.filter(provider=provider.name, active_until__gt=now).count()
        if active_count >= settings.INTRADAY_MAX_ACTIVE_SYMBOLS:
            return False
        ProviderSymbolUse.objects.create(
            provider=provider.name,
            symbol=symbol,
            active_until=now + timedelta(seconds=settings.INTRADAY_ACTIVE_SYMBOL_SECONDS),
            last_seen_at=now,
        )
        return True
    use.active_until = now + timedelta(seconds=settings.INTRADAY_ACTIVE_SYMBOL_SECONDS)
    use.last_seen_at = now
    use.save(update_fields=["active_until", "last_seen_at"])
    return True


def _touch_active_symbol(provider, symbol, now):
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=provider.name)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        return _active_symbol_allowed(provider, symbol, now, control=control)


def _claim_request(instrument, provider, cache, now):
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=provider.name)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        scope = f"quote:{provider.data_mode}:{instrument.symbol}"
        state, _ = RefreshState.objects.get_or_create(provider=provider.name, scope=scope)
        state = RefreshState.objects.select_for_update().get(pk=state.pk)
        cache = IntradayQuoteCache.objects.select_for_update().get(pk=cache.pk)

        if state.lease_until and state.lease_until > now:
            return None, cache, "busy", max(1, _ceil_seconds(state.lease_until - now))
        if state.next_retry_at and state.next_retry_at > now:
            return None, cache, "cooldown", max(1, _ceil_seconds(state.next_retry_at - now))
        if control.backoff_until and control.backoff_until > now:
            return None, cache, "provider_cooldown", max(1, _ceil_seconds(control.backoff_until - now))

        if _confirmed_close_until(cache, now) is not None:
            return None, cache, "market_closed", None
        if not _active_symbol_allowed(provider, instrument.symbol, now, control=control):
            return None, cache, "active_symbol_limit", None

        window_start = now.astimezone(datetime_timezone.utc).replace(second=0, microsecond=0)
        if control.window_started_at != window_start:
            control.window_started_at = window_start
            control.requests_in_window = 0
        if control.requests_in_window >= settings.INTRADAY_MAX_REQUESTS_PER_MINUTE:
            retry = max(1, _ceil_seconds(window_start + timedelta(minutes=1) - now))
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return None, cache, "rate_limited", retry
        if control.next_request_at and control.next_request_at > now:
            retry = max(1, _ceil_seconds(control.next_request_at - now))
            control.save(update_fields=["window_started_at", "requests_in_window", "updated_at"])
            return None, cache, "rate_limited", retry

        token = uuid4().hex
        control.requests_in_window += 1
        control.next_request_at = now + timedelta(seconds=settings.INTRADAY_MIN_REQUEST_INTERVAL_SECONDS)
        control.save(update_fields=[
            "window_started_at", "requests_in_window", "next_request_at", "updated_at",
        ])
        state.lease_token = token
        state.lease_until = now + timedelta(seconds=settings.INTRADAY_REFRESH_LEASE_SECONDS)
        state.save(update_fields=["lease_token", "lease_until", "updated_at"])
        cache.last_attempt_at = now
        cache.save(update_fields=["last_attempt_at"])
        return token, cache, "claimed", None


def _release_failure(instrument, provider, cache, token, attempted_at, failure, *, failure_at=None):
    retry = failure.retry_after_seconds
    if type(retry) is not int or retry <= 0:
        retry = 30
    failure_utc = (failure_at or timezone.now()).astimezone(datetime_timezone.utc)
    max_datetime = datetime.max.replace(tzinfo=datetime_timezone.utc)
    max_delta = max_datetime - failure_utc
    max_seconds = max(0, max_delta.days * 86_400 + max_delta.seconds)
    retry_at = getattr(failure, "retry_after_at", None)
    if retry_at is not None:
        retry_at = retry_at.astimezone(datetime_timezone.utc)
    if retry_at is not None and retry_at > failure_utc:
        retry_until = min(retry_at, max_datetime)
    else:
        retry = min(retry, max_seconds)
        retry_until = failure_utc + timedelta(seconds=retry)
    scope = f"quote:{provider.data_mode}:{instrument.symbol}"
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=provider.name)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=scope, lease_token=token,
        ).first()
        if state is None:
            return False
        cache = IntradayQuoteCache.objects.select_for_update().get(pk=cache.pk)
        state.lease_token = None
        state.lease_until = None
        state.next_retry_at = None
        state.last_error_code = failure.code
        state.save(update_fields=[
            "lease_token", "lease_until", "next_retry_at", "last_error_code", "updated_at",
        ])
        control.failure_count += 1
        control.last_error_code = failure.code
        new_backoff = retry_until if retry else None
        if control.backoff_until is None or (
            new_backoff is not None and new_backoff > control.backoff_until
        ):
            control.backoff_until = new_backoff
        control.save(update_fields=["failure_count", "last_error_code", "backoff_until", "updated_at"])
        cache.last_attempt_at = attempted_at
        cache.last_error_code = failure.code
        cache.status = (
            IntradayQuoteCache.Status.UPDATE_FAILED
            if cache.last_trade_price is not None else IntradayQuoteCache.Status.UNAVAILABLE
        )
        cache.save(update_fields=["last_attempt_at", "last_error_code", "status"])
        return True


def _market_state(quote):
    if quote.is_close:
        return IntradayQuoteCache.MarketState.CLOSED
    if quote.is_open:
        return IntradayQuoteCache.MarketState.OPEN
    return IntradayQuoteCache.MarketState.UNKNOWN


def _apply_quote(instrument, provider, cache, token, quote, attempted_at, fetched_at):
    scope = f"quote:{provider.data_mode}:{instrument.symbol}"
    trade_date = timezone.localtime(quote.last_trade_at, _TAIPEI).date() if quote.last_trade_at else None
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider=provider.name)
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=scope, lease_token=token,
        ).first()
        if state is None or not state.lease_until or state.lease_until <= fetched_at:
            return False
        cache = IntradayQuoteCache.objects.select_for_update().get(pk=cache.pk)

        stale = (
            (cache.fetched_at is not None and fetched_at <= cache.fetched_at)
            or (cache.provider_asof is not None and quote.provider_asof < cache.provider_asof)
            or (cache.provider_date is not None and quote.provider_date < cache.provider_date)
            or (quote.last_trade_at is not None and cache.last_trade_at is not None and quote.last_trade_at < cache.last_trade_at)
            or (trade_date is not None and cache.trade_date is not None and trade_date < cache.trade_date)
        )
        if stale:
            if cache.last_attempt_at is None or attempted_at >= cache.last_attempt_at:
                cache.last_attempt_at = attempted_at
                cache.last_error_code = "STALE_RESPONSE"
                if cache.last_trade_price is not None:
                    cache.status = IntradayQuoteCache.Status.STALE
                cache.save(update_fields=["last_attempt_at", "last_error_code", "status"])
            state.lease_token = None
            state.lease_until = None
            state.next_retry_at = attempted_at + timedelta(seconds=settings.INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS)
            state.last_error_code = "STALE_RESPONSE"
            state.save(update_fields=["lease_token", "lease_until", "next_retry_at", "last_error_code", "updated_at"])
            return False

        if quote.last_trade_price is not None:
            cache.last_trade_price = quote.last_trade_price
            cache.last_trade_at = quote.last_trade_at
            cache.trade_date = trade_date
        cache.provider_date = quote.provider_date
        cache.provider_asof = quote.provider_asof
        cache.fetched_at = fetched_at
        current_local = timezone.localtime(fetched_at, _TAIPEI)
        confirmed_close = (
            quote.is_close
            and not quote.is_delayed_close
            and not quote.is_trial
            and quote.last_trade_price is not None
            and _close_recheck_at(quote.provider_date, trade_date, fetched_at) is not None
        )
        after_close_unconfirmed = (
            current_local.time().replace(tzinfo=None) >= _CLOSE_CUTOFF
            and not confirmed_close
        )
        ttl = (
            settings.INTRADAY_AFTER_CLOSE_RETRY_SECONDS
            if after_close_unconfirmed
            else settings.INTRADAY_QUOTE_TTL_SECONDS
        )
        cache.expires_at = fetched_at + timedelta(seconds=ttl)
        cache.last_attempt_at = attempted_at
        cache.last_error_code = None
        cache.status = (
            IntradayQuoteCache.Status.OK
            if quote.last_trade_price is not None
            else IntradayQuoteCache.Status.NO_TRADE
        )
        cache.market_state = _market_state(quote)
        cache.is_trial = quote.is_trial
        cache.is_close = quote.is_close
        cache.is_delayed_close = quote.is_delayed_close
        cache.save(update_fields=[
            "provider_date", "trade_date", "last_trade_price", "last_trade_at",
            "provider_asof", "fetched_at", "expires_at", "last_attempt_at",
            "last_error_code", "status", "market_state", "is_trial", "is_close",
            "is_delayed_close",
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
            control.save(update_fields=["failure_count", "backoff_until", "last_error_code", "updated_at"])
        return True


def get_intraday_quote(instrument: Instrument, *, provider=None, now=None):
    now = now or timezone.now()
    if not instrument.active or instrument.asset_type != Instrument.AssetType.ORDINARY_STOCK:
        return IntradayResult(None, "invalid_instrument", "INSTRUMENT_NOT_FOUND")
    try:
        provider = provider or build_intraday_provider()
    except IntradayProviderError as failure:
        return IntradayResult(None, "disabled", failure.code, failure.retry_after_seconds)
    if provider is None:
        return IntradayResult(None, "disabled", "INTRADAY_PROVIDER_DISABLED")

    if getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
        from market.services.intraday_readonly import get_quote
        return get_quote(instrument,provider,now)

    try:
        cache = _cache_for(instrument, provider)
        is_fresh = cache.expires_at is not None and cache.expires_at > now
        is_confirmed_close = _confirmed_close_until(cache, now) is not None
        if is_fresh or is_confirmed_close:
            allowed = _touch_active_symbol(provider, instrument.symbol, now)
            status = "cached" if allowed else "active_symbol_limit"
            return IntradayResult(cache, status, cache.last_error_code, data_mode=provider.data_mode, source=provider.name)

        token, cache, status, retry = _claim_request(instrument, provider, cache, now)
        if token is None:
            return IntradayResult(
                cache, status, cache.last_error_code, retry,
                data_mode=provider.data_mode, source=provider.name,
            )
        try:
            quote = provider.fetch_quote(instrument.symbol)
        except IntradayProviderError as failure:
            failure_at = timezone.now()
            _release_failure(instrument, provider, cache, token, now, failure, failure_at=failure_at)
            cache.refresh_from_db()
            return IntradayResult(
                cache, "failed", failure.code, failure.retry_after_seconds,
                data_mode=provider.data_mode, source=provider.name,
            )
        fetched_at = timezone.now()
        applied = _apply_quote(instrument, provider, cache, token, quote, now, fetched_at)
        cache.refresh_from_db()
        if not applied:
            return IntradayResult(
                cache, "stale_response", "STALE_RESPONSE",
                settings.INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS,
                data_mode=provider.data_mode, source=provider.name,
            )
        return IntradayResult(
            cache, "updated" if quote.last_trade_price is not None else "no_trade",
            data_mode=provider.data_mode, source=provider.name,
        )
    except DatabaseError:
        raise

