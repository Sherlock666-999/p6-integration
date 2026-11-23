import json
from datetime import date
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.management.commands import backfill_research_data as backfill
from market.management.commands import sync_research_incremental as incremental
from market.providers.historical import DailyCandle
from market.services.research_price_store import ResearchPriceStore


DAYS = [date(2024, 1, 2), date(2025, 2, 3)]


def invoke(path, output, **options):
    call_command("backfill_research_data", archive=path, exchange="TWSE", symbols=["0050"],
                 since=DAYS[0], until=DAYS[-1], max_requests=1, stdout=output, **options)


@pytest.fixture
def source(monkeypatch):
    def calendar(exchange, since, until):
        return {"sessions": [day for day in DAYS if since <= day <= until],
                "calendar_sources": []}
    monkeypatch.setattr(backfill, "research_sessions", calendar)
    monkeypatch.setattr(incremental, "research_sessions", calendar)
    monkeypatch.setattr(incremental.Instrument.objects, "filter",
                        lambda **kwargs: SimpleNamespace(values_list=lambda *args, **kw: ["0050"]))
    monkeypatch.setattr(incremental, "build_historical_provider",
                        lambda: SimpleNamespace(name="FugleHistoricalProvider"))
    calls = []
    def fetch(symbol, since, until):
        calls.append((since, until))
        return [DailyCandle(day, Decimal("10"), Decimal("11"), Decimal("9"),
                            Decimal("10"), 1000) for day in DAYS if since <= day <= until]
    monkeypatch.setattr(incremental, "shared_daily_fetch", lambda **kwargs: fetch)
    return calls


def test_backfill_dryrun_plans_multiple_windows_without_creating_archive(tmp_path, source):
    path = tmp_path / "missing.sqlite3"
    output = StringIO()
    invoke(path, output)
    assert json.loads(output.getvalue())["minimum_price_requests"] == 2
    assert not path.exists()
    assert source == []


def test_backfill_resumes_missing_windows_with_real_archive_commits(tmp_path, source):
    path = tmp_path / "research.sqlite3"
    with pytest.raises(CommandError, match="budget exhausted"):
        invoke(path, StringIO(), execute=True, source_authorized=True, allow_control_writes=True)
    assert len(source) == 1
    output = StringIO()
    invoke(path, output, execute=True, source_authorized=True, allow_control_writes=True)
    assert json.loads(output.getvalue())["status"] == "complete"
    assert source == [(DAYS[0], DAYS[0]), (DAYS[1], DAYS[1])]
    assert ResearchPriceStore(path).coverage()[0]["observed_bars"] == 2
    invoke(path, StringIO(), execute=True, source_authorized=True, allow_control_writes=True)
    assert len(source) == 2


def test_backfill_requires_approval_before_source_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr(backfill, "research_sessions", lambda *args: pytest.fail("source called"))
    with pytest.raises(CommandError, match="authorization"):
        invoke(tmp_path / "missing.sqlite3", StringIO(), execute=True)


def test_readonly_backfill_uses_retained_calendar_and_skips_up_to_date_source(tmp_path,source,monkeypatch):
    from django.test import override_settings
    def retained(store,exchange,since,until,**kw):
        return dict(sessions=[day for day in DAYS if since<=day<=until],calendar_sources=[])
    monkeypatch.setattr(backfill,'retained_research_sessions',retained)
    monkeypatch.setattr(incremental,'retained_research_sessions',retained)
    archive=tmp_path/'prices.sqlite3'
    options=dict(archive=archive,exchange='TWSE',symbols=['0050'],since=DAYS[0],until=DAYS[-1],
        max_requests=2,execute=True,source_authorized=True,readonly_control=True,calendar_archive=tmp_path/'cal.sqlite3')
    with override_settings(INTRADAY_READ_ONLY_CACHE=True,FUGLE_READONLY_CONTROL_PATH=tmp_path/'control.sqlite3'):
        output=StringIO();call_command('backfill_research_data',stdout=output,**options)
        assert json.loads(output.getvalue())['status']=='complete' and len(source)==2
        output=StringIO();call_command('backfill_research_data',stdout=output,**options)
        result=json.loads(output.getvalue())
        assert result['results']==[] and result['remaining_request_budget']==2 and len(source)==2


def test_readonly_backfill_cannot_enable_formal_writes_or_guess_calendar(tmp_path,monkeypatch):
    from django.test import override_settings
    monkeypatch.setattr(backfill,'research_sessions',lambda *args:pytest.fail('HTTP before validation'))
    with override_settings(INTRADAY_READ_ONLY_CACHE=True,FUGLE_READONLY_CONTROL_PATH=tmp_path/'control.sqlite3'):
        with pytest.raises(CommandError,match='Read-only'):
            invoke(tmp_path/'prices.sqlite3',StringIO(),execute=True,source_authorized=True,allow_control_writes=True)
        with pytest.raises(CommandError,match='Read-only'):
            invoke(tmp_path/'prices.sqlite3',StringIO(),execute=True,source_authorized=True,readonly_control=True)
