from django.db import transaction
from decimal import Decimal

from market.models import Instrument, QuoteCache


def record_quote_update(
    *, instrument: Instrument, source: str, data_mode: str, attempted_at,
    fetched_at=None, price=None, trade_date=None, last_trade_at=None,
    provider_asof=None, expires_at=None, error_code=None,
):
    """Store a provider result without discarding a newer or last-good quote."""
    if price is not None and not isinstance(price, Decimal):
        raise TypeError("quote price must be Decimal")
    if price is not None and fetched_at is None:
        raise ValueError("successful quote requires fetched_at")
    defaults = {
        "last_attempt_at": attempted_at,
        "fetched_at": fetched_at,
        "price": price,
        "trade_date": trade_date,
        "last_trade_at": last_trade_at,
        "provider_asof": provider_asof,
        "expires_at": expires_at,
        "status": QuoteCache.Status.OK if price is not None and error_code is None else QuoteCache.Status.UNAVAILABLE,
        "last_error_code": error_code,
    }
    with transaction.atomic():
        cache, created = QuoteCache.objects.select_for_update().get_or_create(
            instrument=instrument, source=source, data_mode=data_mode, defaults=defaults
        )
        if created:
            return cache, "created"
        if attempted_at < cache.last_attempt_at:
            return cache, "stale_attempt_ignored"
        if error_code is not None or price is None:
            cache.last_attempt_at = attempted_at
            cache.last_error_code = error_code or "PRICE_UNAVAILABLE"
            cache.status = QuoteCache.Status.UPDATE_FAILED if cache.price is not None else QuoteCache.Status.UNAVAILABLE
            cache.save(update_fields=["last_attempt_at", "last_error_code", "status"])
            return cache, "failed"
        if cache.fetched_at is not None and fetched_at is not None and fetched_at <= cache.fetched_at:
            cache.last_attempt_at = attempted_at
            cache.last_error_code = "STALE_RESPONSE"
            if cache.price is not None:
                cache.status = QuoteCache.Status.STALE
            cache.save(update_fields=["last_attempt_at", "last_error_code", "status"])
            return cache, "stale_response_ignored"
        for field, value in {
            "last_attempt_at": attempted_at,
            "fetched_at": fetched_at,
            "price": price,
            "trade_date": trade_date,
            "last_trade_at": last_trade_at,
            "provider_asof": provider_asof,
            "expires_at": expires_at,
            "status": QuoteCache.Status.OK,
            "last_error_code": None,
        }.items():
            setattr(cache, field, value)
        cache.save(update_fields=[
            "last_attempt_at", "fetched_at", "price", "trade_date", "last_trade_at",
            "provider_asof", "expires_at", "status", "last_error_code",
        ])
        return cache, "updated"
