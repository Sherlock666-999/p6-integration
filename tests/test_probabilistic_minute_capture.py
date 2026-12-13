from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.core.management import call_command as django_call_command
from django.test import override_settings

from market.services.probabilistic_minute_capture import CAPTURE_BEFORE, TAIPEI, capture_slot_at
import market.management.commands.capture_probabilistic_minute_source as capture_command


@pytest.mark.parametrize("forecast_slot,capture_time", list(CAPTURE_BEFORE.items()))
def test_capture_window_maps_to_the_forecast_that_follows(forecast_slot, capture_time):
    capture_at = datetime.combine(datetime(2026, 12, 7).date(), capture_time, TAIPEI)
    for offset in (-20, 0, 20):
        slot = capture_slot_at(capture_at + timedelta(seconds=offset))
        assert slot is not None
        assert slot["forecast_slot"] == forecast_slot
        assert slot["forecast_at"] > slot["capture_at"]


def test_late_or_early_capture_is_not_backfilled():
    capture_at = datetime(2026, 12, 7, 9, 4, 20, tzinfo=TAIPEI)
    assert capture_slot_at(capture_at - timedelta(seconds=21)) is None
    assert capture_slot_at(capture_at + timedelta(seconds=21)) is None


def test_capture_clock_requires_timezone_aware_time():
    with pytest.raises(ValueError):
        capture_slot_at(datetime(2026, 12, 7, 9, 4, 20))


class MondayCaptureClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 7, 1, 4, 20, tzinfo=timezone.utc)


def command_dependencies(monkeypatch, root, *, cached_rows=(), capture_status="source_receipt_saved"):
    permission_file = root / "v3-m1-minute-permission.reviewed.json"
    permission_file.write_text("{}", encoding="utf-8")
    (root / "v3-calendar-observations.sqlite3").write_bytes(b"calendar")
    if cached_rows:
        (root / "v3-cached-minute-observations.sqlite3").write_bytes(b"minute-cache")
    ledger_path = root / "shared-ledger.sqlite3"
    ledger_path.write_bytes(b"ledger")

    class Calendar:
        def __init__(self, _path):
            self.path = Path(_path)

        def sessions_as_of(self, **_kwargs):
            return {"status": "available", "sources": [], "sessions": [date(2026, 12, 7)]}

    class Prices:
        def __init__(self, _path):
            self.path = Path(_path)

        def as_of(self, **_kwargs):
            return list(cached_rows)

    def fake_capture(_name, **kwargs):
        kwargs["stdout"].write(json.dumps({
            "status": capture_status,
            "requests": 1,
            "source": {"inserted": 241},
        }))

    monkeypatch.setattr(capture_command, "datetime", MondayCaptureClock)
    monkeypatch.setattr(capture_command, "ResearchCalendarStore", Calendar)
    monkeypatch.setattr(capture_command, "ResearchPriceStore", Prices)
    monkeypatch.setattr(capture_command, "validate_calendar_supplements", lambda *_a, **_k: None)
    monkeypatch.setattr(capture_command, "reviewed_minute_permission", lambda *_a, **_k: {"sha256": "a" * 64})
    monkeypatch.setattr(capture_command, "configured_control", lambda *_a, **_k: SimpleNamespace(path=ledger_path))
    monkeypatch.setattr(capture_command, "call_command", fake_capture)
    return permission_file


def test_scheduled_capture_uses_one_existing_request_and_reports_saved_rows(tmp_path, monkeypatch):
    permission_file = command_dependencies(monkeypatch, tmp_path)
    output = StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True, FUGLE_API_KEY="test-key"):
        django_call_command(
            "capture_probabilistic_minute_source",
            root=tmp_path,
            permission_file=permission_file,
            execute=True,
            stdout=output,
        )
    result = json.loads(output.getvalue())
    assert result["status"] == "source_receipt_saved"
    assert result["forecast_slot"] == "09:05"
    assert result["requests"] == 1
    assert result["saved_rows"] == 241
    assert result["mysql_writes"] == result["quota_writes"] == 0


def test_scheduled_capture_skips_request_when_existing_bar_is_fresh(tmp_path, monkeypatch):
    capture_at = datetime(2026, 12, 7, 9, 4, tzinfo=TAIPEI)
    fresh_bar = SimpleNamespace(volume_shares=1000, bar_end_at=capture_at)
    permission_file = command_dependencies(monkeypatch, tmp_path, cached_rows=[fresh_bar])
    output = StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True, FUGLE_API_KEY="test-key"):
        django_call_command(
            "capture_probabilistic_minute_source",
            root=tmp_path,
            permission_file=permission_file,
            execute=True,
            stdout=output,
        )
    result = json.loads(output.getvalue())
    assert result["status"] == "existing_source_fresh"
    assert result["requests"] == 0


def test_core_v2_revisions_require_committed_capture_by_cutoff(tmp_path):
    import sqlite3
    from datetime import datetime
    from market.services.probabilistic_minute_capture import committed_minute_revisions

    path = tmp_path / "operations.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE operation(kind,requested,revision,finished_at)")
        db.executemany("INSERT INTO operation VALUES(?,?,?,?)", [
            ("capture", 1, "good", "2026-12-10T11:58:12+08:00"),
            ("capture", 1, "exact", "2026-12-10T12:00:00+08:00"),
            ("capture", 1, "too_late", "2026-12-10T12:00:01+08:00"),
            ("capture", 0, "not_requested", "2026-12-10T11:59:59+08:00"),
            ("capture", 1, "unfinished", None),
            ("forecast", 1, "wrong_operation", "2026-12-10T11:59:59+08:00"),
            ("capture", 1, "old", "2026-12-09T23:59:59+08:00"),
        ])
    assert committed_minute_revisions(path, datetime.fromisoformat("2026-12-10T00:00:00+08:00"),
                                      datetime.fromisoformat("2026-12-10T04:00:00+00:00")) == {"good", "exact"}
