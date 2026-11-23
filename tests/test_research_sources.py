from datetime import date, datetime, timezone
from types import SimpleNamespace
from decimal import Decimal
import subprocess
import sys

import pytest

from market.providers.intraday import IntradayProviderError
from market.providers.trading_calendar import TradingCalendarError
from market.services.research_sources import research_sessions, shared_daily_fetch
from market.providers.historical import DailyCandle
from market.services.research_daily_sync import sync_daily_batch
from market.services.research_price_store import ResearchPriceStore


def test_retained_calendar_preserves_actual_revision_and_never_calls_http():
    from market.services.research_sources import retained_research_sessions
    now=datetime(2026,11,22,tzinfo=timezone.utc)
    day=date(2026,11,20)
    row=dict(exchange='TWSE',year=2026,source_url='https://www.twse.com.tw/test-calendar',
             provider_fetched_at=now.isoformat(),available_at=now.isoformat(),revision='a'*64)
    calendar=SimpleNamespace(sessions_as_of=lambda **kw: dict(status='available',sessions=[day],sources=[row]))
    result=retained_research_sessions(calendar,'TWSE',day,day,as_of=now)
    assert result==dict(sessions=[day],calendar_sources=[row])
    calendar.sessions_as_of=lambda **kw: dict(status='missing',sessions=[],sources=[])
    with pytest.raises(ValueError,match='unavailable'):
        retained_research_sessions(calendar,'TWSE',day,day,as_of=now)


def test_research_calendar_uses_each_market_and_cross_year_closures():
    calls = []
    def calendar(exchange, year):
        calls.append((exchange, year))
        return {"exchange": exchange, "year": year,
                "closed_dates": ["2027-01-01"] if year == 2027 else [],
                "source_url": "https://example.invalid/calendar", "fetched_at": "fixture"}
    result = research_sessions("TPEX", date(2026, 12, 31), date(2027, 1, 4), calendar=calendar)
    assert calls == [("TPEX", 2026), ("TPEX", 2027)]
    assert result["sessions"] == [date(2026, 12, 31), date(2027, 1, 4)]
    assert len(result["calendar_sources"]) == 2


def test_calendar_failure_does_not_fall_back_to_weekdays():
    def unavailable(*args):
        raise TradingCalendarError("CALENDAR_RECENTLY_FAILED")
    with pytest.raises(TradingCalendarError):
        research_sessions("TWSE", date(2026, 11, 18), date(2026, 11, 19),
                          calendar=unavailable)


def test_shared_provider_reserves_before_every_attempt_and_blocks_unreserved_calls():
    calls, reservations = [], []
    provider = SimpleNamespace(api_key="fixture", fetch_daily_candles=lambda *args: calls.append(args))
    allowances = iter([False, True, True])
    now = datetime(2026, 11, 19, tzinfo=timezone.utc)
    def reserve(when):
        reservations.append(when)
        return next(allowances)
    fetch = shared_daily_fetch(provider=provider, reserve=reserve, clock=lambda: now)
    assert reservations == calls == []
    with pytest.raises(IntradayProviderError, match="UPSTREAM_RATE_LIMITED"):
        fetch("0050", date(2026, 11, 18), date(2026, 11, 19))
    assert calls == []
    fetch("0050", date(2026, 11, 18), date(2026, 11, 19))
    fetch("0050", date(2026, 11, 18), date(2026, 11, 19))
    assert len(reservations) == 3
    assert len(calls) == 2


def test_missing_key_never_reserves_provider_budget():
    provider = SimpleNamespace(api_key="")
    with pytest.raises(IntradayProviderError, match="API_KEY_NOT_CONFIGURED"):
        shared_daily_fetch(provider=provider, reserve=lambda now: pytest.fail("reserved"))


def test_provider_failure_updates_shared_cooldown_and_preserves_error():
    now = datetime(2026, 11, 19, tzinfo=timezone.utc)
    error = IntradayProviderError("UPSTREAM_RATE_LIMITED", 120)
    failures = []
    def failing(*args):
        raise error
    provider = SimpleNamespace(api_key="fixture", fetch_daily_candles=failing)
    fetch = shared_daily_fetch(
        provider=provider, reserve=lambda when: True, clock=lambda: now,
        record_failure=lambda failure, when: failures.append((failure, when)),
    )
    with pytest.raises(IntradayProviderError) as caught:
        fetch("0050", date(2026, 11, 18), date(2026, 11, 19))
    assert caught.value is error
    assert failures == [(error, now)]


def test_shared_failure_persists_monotonic_cooldown_in_isolated_database():
    code = """
from datetime import datetime, timedelta, timezone
from django.conf import settings
settings.configure(INSTALLED_APPS=["market"], SECRET_KEY="isolated-test",
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
                   USE_TZ=True)
import django
django.setup()
from django.db import connection
from market.models import ProviderControl, ProviderSymbolUse
from market.providers.intraday import IntradayProviderError
from market.services.research_sources import _shared_failure
with connection.schema_editor() as editor:
    editor.create_model(ProviderControl)
    editor.create_model(ProviderSymbolUse)
now = datetime(2026, 11, 19, tzinfo=timezone.utc)
ProviderControl.objects.create(provider="other", failure_count=7)
_shared_failure(IntradayProviderError("UPSTREAM_RATE_LIMITED", 120), now)
_shared_failure(IntradayProviderError("UPSTREAM_TIMEOUT", 30), now)
row = ProviderControl.objects.get(provider="FugleRestProvider")
assert row.failure_count == 2
assert row.backoff_until == now + timedelta(seconds=120)
assert row.last_error_code == "UPSTREAM_TIMEOUT"
assert ProviderControl.objects.get(provider="other").failure_count == 7
settings.INTRADAY_MAX_ACTIVE_SYMBOLS = 1
settings.INTRADAY_ACTIVE_SYMBOL_SECONDS = 60
import market.services.research_sources as sources
sources._reserve_vendor_request = lambda now: True
assert sources._reserve_research_request("0050", now)
try:
    sources._reserve_research_request("2330", now)
except IntradayProviderError as error:
    assert error.code == "ACTIVE_SYMBOL_LIMIT"
else:
    raise AssertionError("active symbol limit was bypassed")
assert sources._reserve_research_request("0050", now)
assert sources._reserve_research_request("2330", now + timedelta(seconds=61))
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


def test_calendar_provider_and_sync_commit_through_normal_adapters(tmp_path):
    day = date(2026, 11, 18)
    now = datetime(2026, 11, 19, tzinfo=timezone.utc)
    archive = ResearchPriceStore(tmp_path / "research.sqlite3")
    archive.initialize()
    schedule = {"exchange": "TWSE", "year": 2026, "closed_dates": [],
                "source_url": "https://example.invalid/calendar", "fetched_at": now.isoformat()}
    plan = research_sessions("TWSE", day, day, calendar=lambda *args: schedule)
    reservations = []
    provider = SimpleNamespace(api_key="fixture", fetch_daily_candles=lambda *args: [
        DailyCandle(day, Decimal("10"), Decimal("11"), Decimal("9"), Decimal("10.5"), 2000),
    ])
    fetch = shared_daily_fetch(provider=provider, clock=lambda: now,
                               reserve=lambda when: reservations.append(when) or True)
    result = sync_daily_batch(
        archive, exchange="TWSE", symbol="0050", source="fixture",
        sessions=plan["sessions"], fetch=fetch, dry_run=False, clock=lambda: now,
    )
    assert result["status"] == "committed"
    assert result["inserted"] == 1
    assert reservations == [now]
    assert archive.coverage()[0]["symbol"] == "0050"
