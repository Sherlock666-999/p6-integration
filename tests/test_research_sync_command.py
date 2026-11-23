import json
from datetime import date
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from market.management.commands import sync_research_incremental as command


def invoke(path, **options):
    output = StringIO()
    call_command("sync_research_incremental", archive=path, exchange="TWSE",
                 symbols=["0050"], since=date(2026, 11, 18), until=date(2026, 11, 19),
                 stdout=output, **options)
    return json.loads(output.getvalue())


def test_default_command_plans_without_provider_or_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(command, "research_sessions", lambda *args: {
        "sessions": [date(2026, 11, 18)], "calendar_sources": [],
    })
    monkeypatch.setattr(command, "build_historical_provider", lambda: pytest.fail("provider built"))
    path = tmp_path / "unused.sqlite3"
    result = invoke(path)
    assert result["status"] == "dry_run"
    assert result["minimum_price_requests"] == 1
    assert not path.exists()


def test_execute_requires_explicit_source_and_database_write_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(command, "research_sessions", lambda *args: pytest.fail("calendar fetched"))
    with pytest.raises(CommandError, match="authorization"):
        invoke(tmp_path / "unused.sqlite3", execute=True)


def test_execute_passes_request_budget_to_sync_service(tmp_path, monkeypatch):
    monkeypatch.setattr(command, "research_sessions", lambda *args: {
        "sessions": [date(2026, 11, 18)], "calendar_sources": [],
    })
    monkeypatch.setattr(command.Instrument.objects, "filter",
                        lambda **kwargs: SimpleNamespace(values_list=lambda *args, **kw: ["0050"]))
    monkeypatch.setattr(command, "build_historical_provider", lambda: SimpleNamespace(name="fixture"))
    monkeypatch.setattr(command, "shared_daily_fetch", lambda **kwargs: Mock())
    sync = Mock(return_value={"status": "committed", "requests": 2, "inserted": 1})
    monkeypatch.setattr(command, "sync_daily_batch", sync)
    result = invoke(tmp_path / "research.sqlite3", execute=True,
                    source_authorized=True, allow_control_writes=True, max_requests=2)
    assert result["results"][0]["symbol"] == "0050"
    assert sync.call_args.kwargs["max_requests"] == 2


def test_multiple_symbols_stop_when_the_global_budget_is_exhausted(tmp_path, monkeypatch):
    monkeypatch.setattr(command, "research_sessions", lambda *args: {
        "sessions": [date(2026, 11, 18)], "calendar_sources": [],
    })
    monkeypatch.setattr(command.Instrument.objects, "filter",
                        lambda **kwargs: SimpleNamespace(
                            values_list=lambda *args, **kw: ["2330", "2603", "2882"]))
    monkeypatch.setattr(command, "build_historical_provider", lambda: SimpleNamespace(name="fixture"))
    monkeypatch.setattr(command, "shared_daily_fetch", lambda **kwargs: Mock())
    sync = Mock(side_effect=[
        {"status": "committed", "requests": 2}, {"status": "committed", "requests": 1},
    ])
    monkeypatch.setattr(command, "sync_daily_batch", sync)
    output = StringIO()
    with pytest.raises(CommandError, match="incomplete"):
        call_command(
            "sync_research_incremental", archive=tmp_path / "archive.sqlite3",
            exchange="TWSE", symbols=["2330", "2603", "2882"],
            since=date(2026, 11, 18), until=date(2026, 11, 19), max_requests=3,
            execute=True, source_authorized=True, allow_control_writes=True, stdout=output,
        )
    assert [call.kwargs["max_requests"] for call in sync.call_args_list] == [3, 1]
    assert json.loads(output.getvalue())["results"][-1]["status"] == "request_budget_exhausted"
