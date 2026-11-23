from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO
import json
from types import SimpleNamespace
from django.core.management import call_command
from market.management.commands import audit_research_coverage as audit
from zoneinfo import ZoneInfo

from market.services.research_price_store import PriceObservation, ResearchPriceStore
from market.services.research_gaps import daily_gap_plan


def test_gap_plan_uses_source_market_and_availability_and_splits_at_present_days(tmp_path):
    store = ResearchPriceStore(tmp_path / "research.sqlite3")
    store.initialize()
    zone = ZoneInfo("Asia/Taipei")
    days = [date(2026, 11, day) for day in (16, 17, 18, 19)]
    observed = datetime(2026, 11, 20, tzinfo=timezone.utc)
    def row(day, source="fixture", exchange="TWSE", available=observed):
        return PriceObservation(
            exchange, "0050", "D", source,
            datetime(day.year, day.month, day.day, 9, tzinfo=zone),
            datetime(day.year, day.month, day.day, 13, 30, tzinfo=zone),
            observed, available, "v1",
            Decimal("10"), Decimal("11"), Decimal("9"), Decimal("10"), 1000,
        )
    store.append([
        row(days[1]), row(days[0], source="other"),
        row(days[2], exchange="TPEX"), row(days[3], available=None),
    ])
    result, = daily_gap_plan(store, exchange="TWSE", symbols=["0050"], source="fixture",
                             sessions=days, as_of=observed)
    assert result["expected_sessions"] == 4
    assert result["present_sessions"] == 1
    assert result["missing_sessions"] == ["2026-11-16", "2026-11-18", "2026-11-19"]
    assert [(window["since"], window["until"]) for window in result["backfill_windows"]] == [
        ("2026-11-16", "2026-11-16"), ("2026-11-18", "2026-11-19"),
    ]


def test_long_gap_is_split_into_provider_supported_windows_and_future_is_excluded(tmp_path):
    store = ResearchPriceStore(tmp_path / "research.sqlite3")
    store.initialize()
    start = date(2024, 1, 1)
    days = [start + timedelta(days=offset) for offset in range(800)]
    result, = daily_gap_plan(store, exchange="TPEX", symbols=["0050"], source="fixture",
                             sessions=days, as_of=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert result["expected_sessions"] == 731
    assert len(result["backfill_windows"]) == 3
    for window in result["backfill_windows"]:
        assert (date.fromisoformat(window["until"]) - date.fromisoformat(window["since"])).days < 365


def test_audit_command_reports_official_gaps_without_writing_archive(tmp_path, monkeypatch):
    path = tmp_path / "research.sqlite3"
    store = ResearchPriceStore(path)
    store.initialize()
    before = path.read_bytes()
    monkeypatch.setattr(audit, "research_sessions", lambda *args: {
        "sessions": [date(2026, 11, 18)], "calendar_sources": [{"source": "fixture"}],
    })
    monkeypatch.setattr(audit.timezone, "now",
                        lambda: datetime(2026, 11, 20, tzinfo=timezone.utc))
    output = StringIO()
    call_command("audit_research_coverage", archive=path, exchange="TWSE",
                 symbols=["0050"], since=date(2026, 11, 18), until=date(2026, 11, 19),
                 stdout=output)
    result = json.loads(output.getvalue())
    assert result["gaps"][0]["missing_sessions"] == ["2026-11-18"]
    assert path.read_bytes() == before


def test_refresh_selects_recent_known_sessions_without_reporting_them_missing():
    days = [date(2026, 11, 18), date(2026, 11, 19)]
    store = SimpleNamespace(as_of=lambda **kwargs: [
        SimpleNamespace(bar_start_at=datetime(day.year, day.month, day.day, 9,
                                            tzinfo=ZoneInfo("Asia/Taipei"))) for day in days
    ])
    result, = daily_gap_plan(
        store, exchange="TWSE", symbols=["0050"], source="fixture", sessions=days,
        as_of=datetime(2026, 11, 20, tzinfo=timezone.utc), refresh_sessions=1,
    )
    assert result["refresh_sessions"] == ["2026-11-19"]
    assert result["missing_sessions"] == []
    assert result["backfill_windows"][0]["sessions"] == ["2026-11-19"]


def test_first_official_midnight_daily_bar_is_not_reported_missing(tmp_path):
    store=ResearchPriceStore(tmp_path/'prices.sqlite3');store.initialize()
    zone=ZoneInfo('Asia/Taipei');day=date(2026,11,19)
    seen=datetime(2026,11,20,tzinfo=timezone.utc)
    store.append([PriceObservation('TWSE','2330','D','official',
        datetime.combine(day,datetime.min.time(),zone),datetime(2026,11,19,13,30,tzinfo=zone),
        seen,seen,'v1',Decimal('100'),Decimal('101'),Decimal('99'),Decimal('100'),1000)])
    result,=daily_gap_plan(store,exchange='TWSE',symbols=['2330'],source='official',sessions=[day],as_of=seen)
    assert result['present_sessions']==1 and result['missing_sessions']==[]
    assert result['backfill_windows']==[]
