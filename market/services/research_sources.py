"""Adapters for the existing official calendar and shared Fugle request budget."""

from datetime import date
import hashlib
import json

from django.utils import timezone
from django.db import transaction

from market.providers.intraday import IntradayProviderError
from market.providers.trading_calendar import official_calendar, session_dates
from market.models import ProviderControl
from market.services.historical import build_historical_provider, _retry_until, _touch_active_symbol
from market.services.minute_candles import _reserve_vendor_request


def _reserve_research_request(symbol, now):
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider="FugleRestProvider")
        ProviderControl.objects.select_for_update().get(pk=control.pk)
        if not _touch_active_symbol("FugleRestProvider", symbol, now):
            raise IntradayProviderError("ACTIVE_SYMBOL_LIMIT", 0)
        return _reserve_vendor_request(now)


def research_sessions(exchange, since, until, *, calendar=official_calendar):
    if type(since) is not date or type(until) is not date or since > until:
        raise ValueError("Invalid research date range")
    if (until - since).days >= 365:
        raise ValueError("Research batch must span fewer than 365 days")
    result = []
    sources = []
    for year in range(since.year, until.year + 1):
        schedule = calendar(exchange, year)
        if schedule["exchange"] != exchange or schedule["year"] != year:
            raise ValueError("Calendar identity does not match the requested market and year")
        result.extend(day for day in session_dates(schedule) if since <= day <= until)
        evidence = {
            "exchange": exchange, "year": year, "source_url": schedule["source_url"],
            "fetched_at": schedule["fetched_at"],
            "closed_dates": sorted(schedule["closed_dates"]),
        }
        evidence["schedule_sha256"] = hashlib.sha256(json.dumps({
            "exchange": exchange, "year": year, "closed_dates": evidence["closed_dates"],
        }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        sources.append(evidence)
    return {"sessions": sorted(result), "calendar_sources": sources}


def retained_research_sessions(calendars, exchange, since, until, *, as_of):
    """Read known official revisions without another calendar HTTP request."""
    result = calendars.sessions_as_of(exchange=exchange,since=since,until=until,prediction_at=as_of)
    if result['status'] != 'available':
        raise ValueError('Retained official calendar unavailable; do not infer weekdays')
    return dict(sessions=result['sessions'],calendar_sources=[{
        key: row[key] for key in ('exchange','year','source_url','provider_fetched_at','available_at','revision')
    } for row in result['sources']])


def _shared_failure(error, now):
    retry_until, _ = _retry_until(error, now)
    with transaction.atomic():
        control, _ = ProviderControl.objects.get_or_create(provider="FugleRestProvider")
        control = ProviderControl.objects.select_for_update().get(pk=control.pk)
        control.failure_count += 1
        control.last_error_code = error.code
        if control.backoff_until is None or retry_until > control.backoff_until:
            control.backoff_until = retry_until
        control.save(update_fields=[
            "failure_count", "last_error_code", "backoff_until", "updated_at",
        ])


def shared_daily_fetch(*, provider=None, reserve=None, clock=None, record_failure=None):
    """Each outbound attempt consumes the existing account-level request budget.

    Reservation writes to the configured provider-control database. Call only in
    an approved environment. Construction itself performs no reservation.
    """
    provider = provider or build_historical_provider()
    clock = clock or timezone.now
    record_failure = record_failure or _shared_failure
    if provider is None:
        raise IntradayProviderError("INTRADAY_PROVIDER_DISABLED", 0)
    if not provider.api_key:
        raise IntradayProviderError("API_KEY_NOT_CONFIGURED", 0)

    from market.services.fugle_readonly_control import configured_control
    control = configured_control(provider.api_key)
    if control is not None:
        from market.providers.historical import FugleHistoricalProvider
        from market.providers.fugle_http import fugle_urlopen
        # The verified default transport performs each actual reservation and
        # cooldown write. Never combine this mode with an injected bypass or ORM.
        if (type(provider) is not FugleHistoricalProvider or provider.opener is not fugle_urlopen
                or reserve is not None or record_failure is not _shared_failure):
            raise IntradayProviderError('SHARED_CONTROL_TRANSPORT_REQUIRED', 0)
        return provider.fetch_daily_candles

    def fetch(symbol, since, until):
        now = clock()
        allowed = reserve(now) if reserve is not None else _reserve_research_request(symbol, now)
        if not allowed:
            raise IntradayProviderError("UPSTREAM_RATE_LIMITED", 2)
        try:
            return provider.fetch_daily_candles(symbol, since, until)
        except IntradayProviderError as error:
            record_failure(error, clock())
            raise

    return fetch
