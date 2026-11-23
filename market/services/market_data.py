from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as datetime_timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.db.models import Max
from django.utils import timezone

from market.models import DailyPrice, Instrument, QuoteCache, RefreshState
from market.providers.open_data import OpenDataProvider, ProviderFailure

_TAIPEI = ZoneInfo("Asia/Taipei")
_LEASE_SECONDS = 90
_RETRY_SECONDS = 30 * 60


def _ceil_seconds(delta):
    return max(0, delta.days * 86_400 + delta.seconds + bool(delta.microseconds))


def _bulk_create_upsert(queryset, objects, *, unique_fields, update_fields):
    options = {"update_conflicts": True, "update_fields": update_fields}
    if connection.features.supports_update_conflicts_with_target:
        options["unique_fields"] = unique_fields
    return queryset.bulk_create(objects, **options)


def _failure_cooldown_seconds(value, now):
    """Accept only representable integer Retry-After values; otherwise use project cooldown."""
    if type(value) is not int or value < 0:
        return _RETRY_SECONDS
    utc_now = now.astimezone(datetime_timezone.utc)
    max_delta = datetime.max.replace(tzinfo=datetime_timezone.utc) - utc_now
    max_seconds = max_delta.days * 86_400 + max_delta.seconds
    if value > max_seconds:
        return _RETRY_SECONDS
    return max(_RETRY_SECONDS, value)


@dataclass(frozen=True)
class RefreshResult:
    status: str
    error_code: str | None = None
    retry_after_seconds: int | None = None


def _claim_lease(provider, now, *, allow_before_close):
    with transaction.atomic():
        state, _ = RefreshState.objects.get_or_create(provider=provider.name, scope=provider.scope)
        state = RefreshState.objects.select_for_update().get(pk=state.pk)
        if state.lease_until and state.lease_until > now:
            return state, None, "busy"
        if state.next_retry_at and state.next_retry_at > now:
            wait = _ceil_seconds(state.next_retry_at - now)
            return state, None, "cooldown", max(1, wait)
        local_now = now.astimezone(_TAIPEI)
        if not allow_before_close and local_now.hour < 15:
            return state, None, "before_close"
        latest_date = DailyPrice.objects.filter(source=provider.name).aggregate(value=Max("trade_date"))["value"]
        if latest_date and latest_date >= local_now.date():
            return state, None, "up_to_date"
        if state.last_success_at and state.last_error_code is None:
            last_success = state.last_success_at.astimezone(_TAIPEI)
            if last_success.date() == local_now.date():
                retry_at = state.last_success_at + timedelta(seconds=_RETRY_SECONDS)
                if retry_at > now:
                    return state, None, "cooldown", max(1, _ceil_seconds(retry_at - now))
        token = uuid4().hex
        state.lease_token = token
        state.lease_until = now + timedelta(seconds=_LEASE_SECONDS)
        state.next_retry_at = None
        state.save(update_fields=["lease_token", "lease_until", "next_retry_at", "updated_at"])
        return state, token, "claimed"


def _record_failure(provider, token, now, failure):
    retry = _failure_cooldown_seconds(failure.retry_after_seconds, now)
    with transaction.atomic():
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=provider.scope, lease_token=token
        ).first()
        if state is None:
            return False
        state.lease_token = None
        state.lease_until = None
        state.next_retry_at = now + timedelta(seconds=retry)
        state.last_error_code = failure.code
        state.save(update_fields=[
            "lease_token", "lease_until", "next_retry_at", "last_error_code", "updated_at",
        ])
        cache_filter = QuoteCache.objects.filter(source=provider.name, data_mode=provider.data_mode)
        cache_filter.filter(price__isnull=False).update(
            status=QuoteCache.Status.UPDATE_FAILED,
            last_attempt_at=now,
            last_error_code=failure.code,
        )
        cache_filter.filter(price__isnull=True).update(
            last_attempt_at=now,
            last_error_code=failure.code,
        )
        return True


def _apply_snapshot(provider, token, snapshot, now):
    with transaction.atomic():
        state = RefreshState.objects.select_for_update().filter(
            provider=provider.name, scope=provider.scope
        ).first()
        if state is None or state.lease_token != token or not state.lease_until or state.lease_until <= timezone.now():
            return False
        latest_date = DailyPrice.objects.filter(source=provider.name).aggregate(value=Max("trade_date"))["value"]
        if latest_date and snapshot.trade_date < latest_date:
            raise ProviderFailure("STALE_DATASET")

        company_symbols = [company.symbol for company in snapshot.companies]
        _bulk_create_upsert(
            Instrument.objects,
            [Instrument(
                symbol=company.symbol,
                name=company.name,
                exchange=Instrument.Exchange.TWSE,
                asset_type=Instrument.AssetType.ORDINARY_STOCK,
                active=True,
            ) for company in snapshot.companies],
            unique_fields=["exchange", "symbol"],
            update_fields=["name", "asset_type", "active"],
        )
        Instrument.objects.filter(
            exchange=Instrument.Exchange.TWSE,
            asset_type=Instrument.AssetType.ORDINARY_STOCK,
            active=True,
        ).exclude(symbol__in=company_symbols).update(active=False)
        instruments = {
            item.symbol: item
            for item in Instrument.objects.filter(
                exchange=Instrument.Exchange.TWSE, symbol__in=company_symbols
            )
        }
        _bulk_create_upsert(
            DailyPrice.objects,
            [DailyPrice(
                instrument=instruments[bar.symbol],
                trade_date=snapshot.trade_date,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume_shares=bar.volume_shares,
                source=provider.name,
                fetched_at=snapshot.fetched_at,
            ) for bar in snapshot.bars],
            unique_fields=["instrument", "trade_date"],
            update_fields=["open", "high", "low", "close", "volume_shares", "source", "fetched_at"],
        )

        cache_filter = QuoteCache.objects.filter(source=provider.name, data_mode=provider.data_mode)
        cache_filter.filter(price__isnull=False).update(
            status=QuoteCache.Status.STALE,
            last_attempt_at=now,
            last_error_code=None,
        )
        cache_filter.filter(price__isnull=True).update(last_attempt_at=now, last_error_code=None)
        expiry = now + timedelta(hours=24)
        _bulk_create_upsert(
            QuoteCache.objects,
            [QuoteCache(
                instrument=instruments[bar.symbol],
                source=provider.name,
                data_mode=provider.data_mode,
                price=bar.close,
                trade_date=snapshot.trade_date,
                last_trade_at=None,
                provider_asof=None,
                fetched_at=snapshot.fetched_at,
                expires_at=expiry,
                last_attempt_at=now,
                last_error_code=None,
                status=QuoteCache.Status.OK,
                market_state=QuoteCache.MarketState.UNKNOWN,
            ) for bar in snapshot.bars if bar.close is not None],
            unique_fields=["instrument", "source", "data_mode"],
            update_fields=[
                "price", "trade_date", "last_trade_at", "provider_asof", "fetched_at",
                "expires_at", "last_attempt_at", "last_error_code", "status", "market_state",
            ],
        )
        state.lease_token = None
        state.lease_until = None
        state.next_retry_at = None
        state.last_success_at = now
        state.last_error_code = None
        state.save(update_fields=[
            "lease_token", "lease_until", "next_retry_at", "last_success_at", "last_error_code", "updated_at",
        ])
        return True


def refresh_market_data(*, provider=None, now=None, allow_before_close=False):
    provider = provider or OpenDataProvider()
    now = now or timezone.now()
    state, token, status, *extra = _claim_lease(provider, now, allow_before_close=allow_before_close)
    if token is None:
        return RefreshResult(status, retry_after_seconds=extra[0] if extra else None)
    try:
        snapshot = provider.fetch_snapshot()
        if not _apply_snapshot(provider, token, snapshot, now):
            return RefreshResult("lease_lost")
    except ProviderFailure as failure:
        retry = _failure_cooldown_seconds(failure.retry_after_seconds, now)
        _record_failure(provider, token, now, failure)
        return RefreshResult("failed", failure.code, retry)
    except DatabaseError:
        _record_failure(provider, token, now, ProviderFailure("DATABASE_WRITE_FAILED"))
        raise
    except Exception:
        _record_failure(provider, token, now, ProviderFailure("PROVIDER_ERROR"))
        return RefreshResult("failed", "PROVIDER_ERROR", _RETRY_SECONDS)
    return RefreshResult("updated")


def refresh_if_needed(*, provider=None, now=None):
    provider = provider or OpenDataProvider()
    if not settings.MARKET_DATA_AUTO_REFRESH:
        return RefreshResult("disabled")
    return refresh_market_data(provider=provider, now=now, allow_before_close=False)


def retry_after_seconds(*, provider=None, now=None):
    provider = provider or OpenDataProvider()
    now = now or timezone.now()
    state = RefreshState.objects.filter(provider=provider.name, scope=provider.scope).first()
    if state is None:
        return None
    deadline = state.next_retry_at or state.lease_until
    if deadline is None:
        return None
    return max(1, _ceil_seconds(deadline - now))
