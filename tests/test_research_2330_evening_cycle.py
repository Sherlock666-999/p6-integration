from datetime import date, datetime, timedelta
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from market.services import research_2330_evening_cycle as cycle
from market.services.research_total_return import TAIPEI


def test_clock_priority_resume_and_business_status(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monday = date(2026, 11, 30)
    now = datetime(2026, 11, 30, 19, 55, tzinfo=TAIPEI)
    launches = []
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [monday]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: {step: [step] for step in cycle.PHASES}
                        | {"monthly_retrain": None})

    def wait(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    def start(_, work, args, name, **options):
        launches.append((name, now.time()))
        return name, work / name

    def finish(child, log, seconds):
        if child == "official_daily":
            return {"state": "failed", "exit_code": 1}
        if child == "prediction":
            return {"state": "checked", "reports": [
                {"status": "entry_scores_saved"}, {"status": "completed", "prediction_status": "recorded_research_only"}]}
        if child == "market_news":
            return {"state": "checked", "reports": [{"status": "committed", "market_control": {"status": "not_due"}}]}
        if child == "minute_and_fixed_settlement":
            return {"state": "checked", "reports": [{"status": "blocked_source_permission"}]}
        return {"state": "checked", "reports": [{"status": "no_inputs"}]}

    report = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert launches[:3] == [("official_daily", datetime(2026,11,30,19,55).time()),
                            ("prediction", datetime(2026,11,30,20).time()),
                            ("market_news", datetime(2026,11,30,20).time())]
    assert launches[3][1] == datetime(2026,11,30,20,10).time()
    assert report["status"] == "failed" and report["can_shutdown"] is False
    assert report["phases"]["minute_and_fixed_settlement"]["state"] == "blocked"

    launches.clear()
    rerun = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert all(name not in ("prediction", "market_news") for name, _ in launches)
    assert rerun["phases"]["prediction"]["state"] == "complete"
    status = cycle.read_cycle_status(tmp_path / "work", as_of=now)
    assert status["status"] == "failed" and status["can_shutdown"] is False
    assert all(set(step) == {"name", "state", "reason"} for step in status["phases"])
    assert [step["reason"] for step in status["phases"] if step["reason"]] == [
        "blocked_source_permission", "no_inputs",
    ]


def test_after_deadline_never_starts_prediction(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    now = datetime(2026, 11, 30, 20, 12, tzinfo=TAIPEI)
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [now.date()]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: dict.fromkeys(cycle.PHASES, None))
    names = []

    def start(_, work, args, name, **options):
        names.append(name)
        return name, work / name

    result = cycle.run_cycle(tmp_path, clock=lambda: now, start=start,
                             finish=lambda *_: {"state": "checked", "reports": []})
    assert "prediction" not in names
    assert result["phases"]["prediction"]["reason"] == "missed_20_05_no_backfill"


def test_exclusive_lock_and_exit_zero_without_evidence(tmp_path):
    path = tmp_path / "evening.lock"
    with cycle.process_lock(path) as first, cycle.process_lock(path) as second:
        assert first is True and second is False
    with cycle.process_lock(path) as again:
        assert again is True
    result = cycle._phase_result("prediction", {"state": "checked", "reports": [{"status": "completed"}]})
    assert result["state"] == "blocked"


def test_terminal_report_saved_before_shutdown_signal(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    now = datetime(2026, 11, 30, 20, 12, tzinfo=TAIPEI)
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [now.date()]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: dict.fromkeys(cycle.PHASES, None))
    atomic = cycle._atomic

    def archive_unavailable(path, report):
        if path.name.startswith("v3-2330-evening-run-"):
            raise OSError("disk unavailable")
        atomic(path, report)

    def start(_, work, args, name, **options):
        return name, work / name

    monkeypatch.setattr(cycle, "_atomic", archive_unavailable)
    with pytest.raises(OSError, match="disk unavailable"):
        cycle.run_cycle(tmp_path, clock=lambda: now, start=start,
                        finish=lambda *_: {"state": "checked", "reports": []})
    status = cycle.read_cycle_status(work, as_of=now)
    assert status["status"] == "running"
    assert status["can_shutdown"] is False


@pytest.mark.skipif(os.name != "nt", reason="Windows worker containment")
def test_killed_worker_releases_lock_and_terminates_descendants(tmp_path):
    import ctypes
    from ctypes import wintypes

    lock = tmp_path / "night.lock"
    ready = tmp_path / "worker-ready"
    grandchild_ready = tmp_path / "grandchild-ready"
    probe = """
from pathlib import Path
import os, subprocess, sys, time
from market.services.research_2330_evening_cycle import process_lock
from market.services.windows_process_containment import contain_worker_process
contain_worker_process()
with process_lock(Path(sys.argv[1])) as locked:
    assert locked
    subprocess.Popen([sys.executable, '-c',
        'from pathlib import Path; import os, sys, time; '
        'Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(45)', sys.argv[3]])
    Path(sys.argv[2]).write_text(str(os.getpid()))
    time.sleep(45)
"""
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    with subprocess.Popen([sys.executable, "-c", probe, str(lock), str(ready), str(grandchild_ready)],
                          cwd=Path(cycle.__file__).resolve().parents[2]) as child:
        deadline = monotonic() + 15
        try:
            while not all(path.exists() and path.stat().st_size for path in (ready, grandchild_ready)):
                assert monotonic() < deadline and child.poll() is None
                sleep(0.05)
            parent_handle = api.OpenProcess(0x0001, False, int(ready.read_text()))
            descendant_handle = api.OpenProcess(0x100000, False, int(grandchild_ready.read_text()))
            try:
                assert parent_handle and descendant_handle
                with cycle.process_lock(lock) as locked:
                    assert not locked
                assert api.TerminateProcess(parent_handle, 99)
                assert api.WaitForSingleObject(descendant_handle, 5000) == 0
                assert child.wait(timeout=5) != 0
                with cycle.process_lock(lock) as locked:
                    assert locked
            finally:
                for handle in (parent_handle, descendant_handle):
                    if handle:
                        api.CloseHandle(handle)
        finally:
            if child.poll() is None:
                child.kill()
