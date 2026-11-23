from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command

from market.services.research_companies import ResearchCompanyStore


NOW = datetime(2026, 11, 20, tzinfo=timezone.utc)


def test_company_cache_command_no_mysql_writes_retries_and_revision_chain(tmp_path):
    instrument = SimpleNamespace(exchange="TWSE", symbol="2330", name="fixture", active=True, currency="TWD", lot_size=1000)
    profile = SimpleNamespace(exchange="TWSE", symbol="2330", short_name="fixture", full_name="fixture issuer",
                              english_alias="FIX", industry_code="24", data_date=date(2026, 11, 19), updated_at=NOW)
    path = tmp_path / "companies.sqlite3"
    base = "market.management.commands.archive_research_company_cache."
    with patch(base+"Instrument.objects") as instruments, patch(base+"CompanyProfile.objects") as profiles, patch(base+"timezone.now", return_value=NOW) as clock:
        instruments.filter.return_value = [instrument]
        profiles.all.return_value = [profile]
        call_command("archive_research_company_cache", archive=path, stdout=StringIO())
        assert not path.exists()
        for expected in (1, 0):
            output = StringIO()
            call_command("archive_research_company_cache", archive=path, execute=True, stdout=output)
            assert json.loads(output.getvalue())["inserted"] == expected
        store = ResearchCompanyStore(path)
        assert store.company_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW-timedelta(seconds=1)) is None
        first = store.company_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW)
        clock.return_value += timedelta(days=1)
        instrument.active = False
        call_command("archive_research_company_cache", archive=path, execute=True, stdout=StringIO())
        second = store.company_as_of(exchange="TWSE", symbol="2330", prediction_at=clock.return_value)
        clock.return_value += timedelta(days=1)
        instrument.active = True
        call_command("archive_research_company_cache", archive=path, execute=True, stdout=StringIO())
        third = store.company_as_of(exchange="TWSE", symbol="2330", prediction_at=clock.return_value)
        assert len({first["revision"], second["revision"], third["revision"]}) == 3
        assert store.company_as_of(exchange="TWSE", symbol="2330", prediction_at=NOW)["active"] is True
        instruments.create.assert_not_called()
        profiles.update.assert_not_called()


def test_calendar_command_default_neither_fetches_nor_creates_archive(tmp_path):
    path = tmp_path / "calendar.sqlite3"
    with patch("market.management.commands.archive_research_calendars.official_calendar") as fetch:
        call_command("archive_research_calendars", archive=path, exchanges=["TWSE", "TPEX"], years=[2026], stdout=StringIO())
        fetch.assert_not_called()
        assert not path.exists()
        fetch.side_effect = lambda **request: {**request, "source_url": "https://www.twse.com.tw/fixture",
                                               "fetched_at": NOW.isoformat(), "closed_dates": []}
        with patch("market.management.commands.archive_research_calendars.timezone.now", return_value=NOW):
            for expected in (1, 0):
                output = StringIO()
                call_command("archive_research_calendars", archive=path, exchanges=["TWSE"], years=[2026], fetch_execute=True, stdout=output)
                assert json.loads(output.getvalue())["inserted"] == expected
