from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import sqlite3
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
    finished = []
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
        finished.append(child)
        if child == "official_daily":
            return {"state": "failed", "exit_code": 1}
        if child == "prediction":
            return {"state": "checked", "reports": [
                {"status": "entry_scores_saved", "scope": "TWSE2330", "slot": "next_session",
                 "records": [{"horizon": 3}, {"horizon": 5}]},
                {"status": "completed", "prediction_status": "recorded_research_only", "exchange": "TWSE",
                 "symbols": ["2330"], "missing": [], "results": [{"symbol": "2330", "status": "ready", "missing": []}]}]}
        if child == "market_news":
            return {"state": "checked", "reports": [{"status": "committed", "market_control": {"status": "not_due"}}]}
        if child == "minute_and_fixed_settlement":
            return {"state": "checked", "reports": [{"status": "blocked_source_permission"}]}
        return {"state": "checked", "reports": [{"status": "no_inputs"}]}

    report = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert launches[:3] == [("official_daily", datetime(2026,11,30,19,55).time()),
                            ("market_news", datetime(2026,11,30,19,55).time()),
                            ("prediction", datetime(2026,11,30,20).time())]
    assert launches[3][1] == datetime(2026,11,30,20,10).time()
    assert finished.index("prediction") < finished.index("market_news")
    assert report["status"] == "failed" and report["can_shutdown"] is False
    assert report["phases"]["minute_and_fixed_settlement"]["state"] == "blocked"

    launches.clear()
    rerun = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert all(name not in ("prediction", "market_news") for name, _ in launches)
    assert rerun["phases"]["prediction"]["state"] == "complete"
    status = cycle.read_cycle_status(tmp_path / "work", as_of=now)
    assert status["status"] == "failed" and status["can_shutdown"] is False
    for step in status["phases"]:
        expected = {"name", "state", "reason"}
        if step["name"] == "market_news":
            expected.add("source_checks")
            assert step["source_checks"] == {"news": "committed", "market": "not_due"}
        assert set(step) == expected
    assert [step["reason"] for step in status["phases"] if step["reason"]] == [
        "blocked_source_permission", "no_inputs",
    ]


def test_after_deadline_never_starts_prediction(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    now = datetime(2026, 11, 30, 20, 12, tzinfo=TAIPEI)
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [now.date()]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: {phase: [phase] for phase in cycle.PHASES})
    names = []

    def start(_, work, args, name, **options):
        names.append(name)
        return name, work / name

    result = cycle.run_cycle(tmp_path, clock=lambda: now, start=start,
                             finish=lambda *_: {"state": "checked", "reports": []})
    assert names == ["official_daily", "market_news", "minute_and_fixed_settlement",
                     "daily_settlement_and_learning", "monthly_retrain"]
    assert result["phases"]["prediction"]["reason"] == "missed_20_05_no_backfill"


def test_exclusive_lock_and_exit_zero_without_evidence(tmp_path):
    path = tmp_path / "evening.lock"
    with cycle.process_lock(path) as first, cycle.process_lock(path) as second:
        assert first is True and second is False
    with cycle.process_lock(path) as again:
        assert again is True
    result = cycle._phase_result("prediction", {"state": "checked", "reports": [{"status": "completed"}]})
    assert result["state"] == "blocked"


def test_partial_prediction_reports_do_not_complete_the_prediction_phase():
    reports = [
        {"status": "entry_scores_saved", "scope": "TWSE2330", "slot": "next_session", "records": [{"horizon": 3}]},
        {"status": "completed", "prediction_status": "recorded_research_only", "exchange": "TWSE",
         "symbols": ["2330"], "missing": [], "results": [{"symbol": "2330", "status": "ready",
                                                       "missing": ["shadow_activation_or_inference_blocked"]}]},
    ]
    result = cycle._phase_result("prediction", {"state": "checked", "reports": reports})
    assert result["state"] == "blocked"
    assert result["business_statuses"][-2:] == ["entry_scores_unconfirmed", "daily_predictions_unconfirmed"]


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


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing")
def test_atomic_report_retries_a_transient_sharing_violation(tmp_path, monkeypatch):
    import ctypes

    path = tmp_path / "state.json"
    path.write_text('{"current":false}', encoding="ascii")
    replace = os.replace
    waits = []

    def share_violation_once(source, destination):
        if not waits:
            assert json.loads(path.read_bytes()) == {"current": False}
            raise ctypes.WinError(32)
        return replace(source, destination)

    monkeypatch.setattr(cycle.os, "replace", share_violation_once)
    monkeypatch.setattr(cycle, "sleep", waits.append)
    cycle._atomic(path, {"current": True})
    assert waits == [0.03]
    assert json.loads(path.read_bytes()) == {"current": True}
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(not shutil.which("powershell.exe"), reason="Windows PowerShell required")
@pytest.mark.parametrize("official_error", [None, "archive", "report", "malformed", "late", "sample_shortage"])
def test_evening_pipeline_reads_real_child_output_and_hands_off_all_six_phases(tmp_path, monkeypatch, official_error):
    work = tmp_path / "work"
    ops = tmp_path / "ops"
    work.mkdir()
    ops.mkdir()
    now = datetime(2026, 12, 1, 19, 55, tzinfo=TAIPEI)
    trade_day = now.date()
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [trade_day]}))
    late_arrival = datetime(2026, 12, 1, 20, 1, tzinfo=TAIPEI)

    def daily_rows(root, days, as_of):
        if official_error == "archive":
            raise sqlite3.OperationalError("isolated daily archive fault")
        if official_error == "late" and as_of < late_arrival:
            return {}
        return {trade_day: object()}

    monkeypatch.setattr("market.services.research_2330_entry_training.daily_rows", daily_rows)
    (work / "v3-public-daily-twse-task.json").write_text(json.dumps({
        "source_authorized": True, "capture_2330_official_news": True,
        "project": str(tmp_path), "exchange": "TWSE",
    }))
    # Real PowerShell is launched by the coordinator, with local stubs that
    # emit the workers' public report contracts without DB or HTTP.
    monthly = {"status": "existing_research_candidates"}
    if official_error == "sample_shortage":
        monthly = {"status": "blocked_data", "horizons": {
            str(horizon): {"status": "blocked_data", "missing": ["missing_labels_archive"]}
            for horizon in (3, 5)}}
    scripts = {
        "v3-research.ps1": """
param($Action,$JobKind,$OfficialSource,$ConfigPath)
if ($Action -ne 'run' -or $JobKind -ne 'official_daily' -or $OfficialSource -ne 'twse_daily_quotes' -or
    $env:V3_2330_EVENING_DEFER_NEWS -ne '1' -or !(Test-Path -LiteralPath $ConfigPath)) { exit 9 }
'{"status":"ready"}'
""",
        "v3-daily-prediction.ps1": """
param($Action,$Exchange,$ConfigPath)
if ($Exchange -ne 'TWSE' -or !(Test-Path -LiteralPath $ConfigPath)) { exit 9 }
'{"status":"entry_scores_saved","scope":"TWSE2330","slot":"next_session","records":[{"horizon":3},{"horizon":5}]}'
'{"status":"completed","prediction_status":"recorded_research_only","exchange":"TWSE","symbols":["2330"],"missing":[],"results":[{"symbol":"2330","status":"ready","missing":[]}]}'
""",
        "v3-maintenance-scheduler.ps1": """
param($Action,$JobKind,$Exchange,$ConfigPath)
if ($Exchange -ne 'TWSE' -or !(Test-Path -LiteralPath $ConfigPath)) { exit 9 }
if ($JobKind -eq 'evaluate') {
    '{"status":"evaluated_research_only","entry_research_settlement":{"status":"evaluated_research_only"},"daily_cash_candidate_training":{"status":"existing_research_candidates"},"daily_adaptive_candidate_training":{"status":"research_candidates_registered"}}'
} elseif ($JobKind -eq 'retrain') { 'MONTHLY_REPORT' }
else { exit 9 }
""".replace("MONTHLY_REPORT", json.dumps(monthly)),
    }
    for filename, script in scripts.items():
        if filename == "v3-maintenance-scheduler.ps1" and official_error == "malformed":
            script = script.replace('"entry_research_settlement":{"status":"evaluated_research_only"}',
                                    '"entry_research_settlement":null')
        if filename == "v3-daily-prediction.ps1" and official_error == "late":
            script = '\'{"status":"blocked_data","missing":["daily_input_missing"]}\'\n'
        (ops / filename).write_text(script, encoding="ascii")
    for filename in ("v3-daily-prediction-twse.json", "v3-maintenance-task-evaluate-TWSE.json",
                     "v3-maintenance-task-retrain-TWSE.json"):
        (work / filename).write_text("{}", encoding="ascii")
    (tmp_path / "manage.py").write_text("""
import json, os, sys
assert os.environ["DJANGO_SETTINGS_MODULE"] == "config.readonly_acceptance_settings"
if sys.argv[1] == "capture_2330_research_news":
    assert sys.argv[2:] == ["--scheduled", "--execute", "--evening-cycle"]
    print(json.dumps({"status": "committed", "market_control": {"status": "committed"}}))
else:
    assert sys.argv[1] == "run_2330_preview_followup"
    assert sys.argv[-3:] == ["--execute", "--retry-unspent-once", "--daily"]
    print(json.dumps({"status": "daily_followup_checked", "source_status": "received_266_bars",
                      "settlement_complete": True}))
""", encoding="ascii")

    def wait(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    def finish(child, log, timeout):
        nonlocal now
        if official_error == "report" and "-official_daily-" in log.name:
            child.wait(timeout)
            raise FileNotFoundError("isolated report read fault")
        if official_error == "late" and "-official_daily-" in log.name:
            now = late_arrival
        return cycle._finish(child, log, timeout)

    report = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, finish=finish)
    if official_error == "sample_shortage":
        assert report["status"] == "completed_with_blocks" and report["can_shutdown"] is True
        assert report["phases"]["monthly_retrain"]["monthly_eligibility_checked"] is True
        assert (work / "v3-2330-evening-monthly-2026-12.json").is_file()
        repeated = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait)
        assert repeated["phases"]["monthly_retrain"] == report["phases"]["monthly_retrain"]
        assert len(list(work.glob("v3-evening-*.log"))) == 6
        return
    if official_error == "late":
        assert report["status"] == "completed_with_blocks"
        assert report["phases"]["prediction"]["state"] == "blocked"
        official = report["phases"]["official_daily"]
        assert official["state"] == "complete"
        assert official["available_at_prediction_cutoff"] is False
        assert official["reason"] == "official_daily_after_prediction_cutoff"
        assert len(list(work.glob("v3-evening-*.log"))) == 6
        return
    assert report["status"] == ("failed" if official_error else "completed"), report["phases"]
    assert report["can_shutdown"] is (official_error is None)
    failed_phase = "daily_settlement_and_learning" if official_error == "malformed" else "official_daily"
    assert all(report["phases"][phase]["state"] == "complete" for phase in cycle.PHASES if phase != failed_phase)
    assert len(list(work.glob("v3-evening-*.log"))) == 6
    assert (work / "v3-2330-evening-monthly-2026-12.json").is_file()
    if official_error:
        phase = report["phases"][failed_phase]
        assert phase["state"] == "failed"
        assert phase["reason"] == ("official_daily_validation_failed" if official_error == "archive" else "child_report_unavailable")
        return
    assert report["phases"]["official_daily"]["state"] == "complete"
    assert report["phases"]["official_daily"]["available_at_prediction_cutoff"] is True
    assert cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait)["status"] == "completed"
    assert len(list(work.glob("v3-evening-*.log"))) == 6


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


@pytest.mark.parametrize("sibling", ["blocked_data", "busy", "accumulating_mature_candidate_outcomes"])
def test_registered_candidate_does_not_hide_other_horizon(sibling, tmp_path):
    report = {"status": "evaluated_research_only",
              "entry_research_settlement": {"status": "evaluated_research_only"},
              "daily_cash_candidate_training": {"status": "existing_research_candidates"},
              "daily_adaptive_candidate_training": {
                  "status": "research_candidates_registered", "fit_calls": 4,
                  "horizons": {"3": {"status": "forward_adaptive_candidate_registered", "validation_gate_passed": False,
                                     "model_version": "private-artifact"},
                               "5": {"status": sibling}}}}
    name = "daily_settlement_and_learning"
    phase = cycle._phase_result(name, {"state": "checked", "reports": [report]})
    assert phase["state"] == "blocked"
    assert sibling in phase["business_statuses"]
    now = datetime(2026, 11, 30, 21, tzinfo=TAIPEI)
    cycle._atomic(tmp_path / f"v3-2330-evening-state-{now.date()}.json", {
        "schema": cycle.SCHEMA, "market_date": now.date().isoformat(), "updated_at": now.isoformat(),
        "status": "running", "can_shutdown": False, "phases": {name: phase}})
    public = next(item for item in cycle.read_cycle_status(tmp_path, as_of=now)["phases"] if item["name"] == name)
    assert public["training_checks"] == {"adaptive": {"fit_calls": 4, "horizons": {
        "3": {"status": "forward_adaptive_candidate_registered", "validation_gate_passed": False},
        "5": {"status": sibling}}}}


@pytest.mark.parametrize("phase_name", ["daily_settlement_and_learning", "monthly_retrain"])
def test_cash_retrain_reports_both_horizons(phase_name):
    training = {"status": "research_candidates_registered",
                "horizons": {"3": {"status": "research_candidate_registered"},
                             "5": {"status": "existing_research_candidate"}}}
    report = (training if phase_name == "monthly_retrain" else {
        "status": "evaluated_research_only",
        "entry_research_settlement": {"status": "evaluated_research_only"},
        "daily_cash_candidate_training": training,
        "daily_adaptive_candidate_training": {"status": "existing_research_candidates"}})
    assert cycle._phase_result(phase_name, {"state": "checked", "reports": [report]})["state"] == "complete"
    training["horizons"]["5"]["status"] = "blocked_data"
    assert cycle._phase_result(phase_name, {"state": "checked", "reports": [report]})["state"] == "blocked"


@pytest.mark.parametrize("maturity,expected", [
    ("pending_maturity", "complete"), ("no_forward_scores", "complete"),
    ("blocked_data", "blocked"), ("partial", "blocked")])
def test_daily_capture_nested_maturity_is_preserved(maturity, expected):
    report = {"status": "daily_followup_checked", "business_status": maturity,
              "source_status": "received_266_bars", "settlement_complete": False,
              "entry_research_settlement": {"business_status": maturity}}
    phase = cycle._phase_result("minute_and_fixed_settlement", {"state": "checked", "reports": [report]})
    assert phase["state"] == expected
    assert phase["maturity_status"] == maturity
    assert phase["capture_status"] == "received_266_bars"


def test_verified_capture_does_not_mask_settlement_block_in_display(tmp_path):
    now = datetime(2026, 12, 1, 20, 22, tzinfo=TAIPEI)
    day = now.date()
    report = {"schema": cycle.SCHEMA, "market_date": day.isoformat(),
              "updated_at": now.isoformat(), "status": "completed_with_blocks",
              "can_shutdown": True, "phases": {
                  "minute_and_fixed_settlement": {
                      "state": "blocked", "capture_status": "received_266_bars",
                      "maturity_status": "blocked_data", "business_statuses": ["blocked_data"]}}}
    cycle._atomic(tmp_path / f"v3-2330-evening-state-{day}.json", report)
    displayed = cycle.read_cycle_status(tmp_path, as_of=now)
    phase = displayed["phases"][0]
    assert phase["reason"] == "blocked_data"
    assert phase["verified_minutes"] == 266
    assert displayed["can_shutdown"] is False


@pytest.mark.parametrize("mature_state, expected", [("observed_price_only_proxy", "complete"), ("blocked_data", "blocked")])
def test_fixed_followup_distinguishes_due_three_day_from_pending_five_day(tmp_path, mature_state, expected):
    counts = {"3": {mature_state: 3}, "5": {"pending_maturity": 2}}
    report = {"status": "followup_checked", "business_status": "partial", "settlement_status": "partial",
              "source_status": "received_266_bars", "settlement_complete": False,
              "outcome_states_by_horizon": counts}
    name = "minute_and_fixed_settlement"
    phase = cycle._phase_result(name, {"state": "checked", "reports": [report]})
    assert phase["state"] == expected
    assert phase["maturity_status"] == "partial"
    assert phase["outcome_states_by_horizon"] == counts
    now = datetime(2026, 12, 2, 20, 22, tzinfo=TAIPEI)
    cycle._atomic(tmp_path / f"v3-2330-evening-state-{now.date()}.json", {
        "schema": cycle.SCHEMA, "market_date": now.date().isoformat(), "updated_at": now.isoformat(),
        "status": "running", "can_shutdown": False, "phases": {name: phase}})
    audit = next(item for item in cycle.read_cycle_status(tmp_path, as_of=now)["phases"] if item["name"] == name)
    assert audit["outcome_states_by_horizon"] == counts
    assert audit["reason"] == ("pending_maturity" if expected == "complete" else "blocked_data")


def test_running_report_lists_not_started_and_does_not_claim_stale_children_are_live(tmp_path):
    now = datetime(2026, 11, 30, 19, 56, tzinfo=TAIPEI)
    path = tmp_path / f"v3-2330-evening-state-{now.date()}.json"
    cycle._atomic(path, {"schema": cycle.SCHEMA, "market_date": now.date().isoformat(),
                         "updated_at": now.isoformat(), "status": "running", "can_shutdown": False,
                         "phases": {"official_daily": {"state": "running"}}})
    fresh = cycle.read_cycle_status(tmp_path, as_of=now)
    assert [phase["name"] for phase in fresh["phases"]] == list(cycle.PHASES)
    assert [phase["state"] for phase in fresh["phases"]] == ["running"] + ["not_started"] * 5
    stale = cycle.read_cycle_status(tmp_path, as_of=now + timedelta(minutes=21))
    assert stale["status"] == "interrupted_or_stale"
    assert stale["phases"][0]["state"] == "unconfirmed"
    assert stale["can_shutdown"] is False


def test_resume_clears_previous_shutdown_flag_before_waiting(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    now = datetime(2026, 11, 30, 19, 56, tzinfo=TAIPEI)
    path = work / f"v3-2330-evening-state-{now.date()}.json"
    cycle._atomic(path, {"schema": cycle.SCHEMA, "market_date": now.date().isoformat(),
                         "updated_at": now.isoformat(), "status": "completed_with_blocks",
                         "can_shutdown": True, "phases": {name: {"state": "blocked" if name == "prediction"
                                                               else "complete"} for name in cycle.PHASES}})
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [now.date()]}))
    assert cycle.read_cycle_status(work, as_of=now)["can_shutdown"] is True

    def wait(_):
        current = cycle.read_cycle_status(work, as_of=now)
        assert current["status"] == "running" and current["can_shutdown"] is False
        raise RuntimeError("End isolated test before later work")

    result = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait,
                             start=lambda *_args, **_options: pytest.fail("Unexpected subprocess"))
    assert result["status"] == "failed" and result["can_shutdown"] is False


@pytest.mark.parametrize("failure", ["missing", "closed", "sqlite", "invalid_supplement"])
def test_calendar_gate_persists_actual_status_without_starting_children(tmp_path, monkeypatch, failure):
    work = tmp_path / "work"
    work.mkdir()
    now = datetime(2026, 11, 30, 19, 55, tzinfo=TAIPEI)
    day = now.date()
    def read_calendar(**kwargs):
        if failure == "sqlite":
            raise sqlite3.OperationalError("isolated archive unavailable")
        if failure == "missing":
            return {"status": "missing", "sessions": []}
        if failure == "closed":
            return {"status": "available", "sessions": [], "sources": []}
        return {"status": "available", "sessions": [day], "sources": [{}]}
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(sessions_as_of=read_calendar))
    def never_start(*args, **kwargs):
        raise AssertionError("Calendar gate must not start a market child")
    result = cycle.run_cycle(tmp_path, clock=lambda: now, start=never_start)
    expected = "closed_session" if failure == "closed" else "blocked_calendar"
    assert result["status"] == expected and result["can_shutdown"] is False
    assert result["phases"] == {}
    assert cycle.read_cycle_status(work, as_of=now)["status"] == expected
    assert len(list(work.glob("v3-2330-evening-run-*.json"))) == 1


def test_calendar_gate_preserves_prior_phase_proof_and_revokes_shutdown(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    now = datetime(2026, 11, 30, 20, 30, tzinfo=TAIPEI)
    day = now.date()
    path = work / f"v3-2330-evening-state-{day}.json"
    saved = {"schema": cycle.SCHEMA, "market_date": day.isoformat(),
             "phases": {"prediction": {"state": "complete"}}, "status": "completed_with_blocks",
             "started_at": now.isoformat(), "updated_at": now.isoformat(), "can_shutdown": True}
    cycle._atomic(path, saved)
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "missing", "sessions": []}))
    result = cycle.run_cycle(tmp_path, clock=lambda: now)
    assert result["phases"] == saved["phases"]
    assert result["status"] == "blocked_calendar" and result["can_shutdown"] is False
    assert cycle.read_cycle_status(work, as_of=now)["can_shutdown"] is False


def test_calendar_block_is_nonzero_for_bounded_scheduler_retry(monkeypatch, tmp_path):
    from io import StringIO
    from django.core.management import call_command, CommandError
    from django.test import override_settings
    from market.management.commands import run_2330_evening_cycle as command
    monkeypatch.setattr(command, "contain_worker_process", lambda: None)
    monkeypatch.setattr(command, "run_cycle", lambda _: {"status": "blocked_calendar", "can_shutdown": False})
    output = StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True, BASE_DIR=tmp_path):
        with pytest.raises(CommandError, match="calendar is unavailable"):
            call_command("run_2330_evening_cycle", execute=True, stdout=output)
    assert json.loads(output.getvalue())["status"] == "blocked_calendar"
