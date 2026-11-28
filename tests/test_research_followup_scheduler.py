"""Run real Windows PowerShell against a private temporary no-network stub.

These checks deliberately never call register, status, disable or remove on
a real task. The stub is a normal isolated Python process, not Django or Fugle.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell.exe")
pytestmark = pytest.mark.skipif(not POWERSHELL, reason="Windows PowerShell is required")


def invoke(project, *arguments):
    env = dict(os.environ, FUGLE_API_KEY="", MARKET_DATA_AUTO_REFRESH="0",
               PYTHONIOENCODING="utf-8", RUN_MYSQL_INTEGRATION="NO")
    return subprocess.run([
        POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(project / "ops/v3-preview-followup.ps1"), *arguments],
        cwd=project, env=env, capture_output=True,
        timeout=90 if env.get("WINDOWS_SCHEDULER_HOSTED_QA") == "1" else 45)


@pytest.mark.parametrize("daily", [False, True])
def test_followup_plan_has_distinct_scope_and_no_registration(daily):
    result = invoke(ROOT, "-Action", "plan", *(["-Daily"] if daily else []))
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout.decode("utf-8"))
    assert plan["registered"] is False
    assert plan["wake"] is False and plan["on_battery"] is False
    assert plan["requires_separate_daily_grant"] is daily
    if daily:
        assert plan["task"] == "TWStock-V3-2330-DailyFollowup"
        assert plan["taipei_times"] == ["Daily 20:10 Taipei (calendar checked)"]
    else:
        assert plan["task"] == "TWStock-V3-2330-PreviewFollowup-20261130"
        assert plan["taipei_times"] == [
            "2026-11-30T20:10:00", "2026-12-02T20:10:00", "2026-12-04T20:10:00"]


@pytest.mark.parametrize("daily,action,failure", [
    (False, "run", False), (False, "recover", True),
    (True, "run", True), (True, "recover", False)])
def test_followup_isolated_child_arguments_and_native_exit(tmp_path, daily, action, failure):
    project = tmp_path / "isolated project with spaces"
    (project / "ops").mkdir(parents=True)
    work = project / "work"
    work.mkdir()
    shutil.copy2(ROOT / "ops/v3-preview-followup.ps1", project / "ops/v3-preview-followup.ps1")
    # No pip installation or project packages in the child interpreter.
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(work / "v3-qa312-env")],
                   check=True, capture_output=True,
                   timeout=90 if os.environ.get("WINDOWS_SCHEDULER_HOSTED_QA") == "1" else 45)
    (project / "manage.py").write_text("""import json, os, sys
from pathlib import Path
assert sys.argv[1] == 'run_2330_preview_followup'
assert sys.argv[2] == '--root' and Path(sys.argv[3]) == Path.cwd() / 'work'
assert os.environ['DJANGO_SETTINGS_MODULE'] == 'config.readonly_acceptance_settings'
assert not os.environ.get('FUGLE_API_KEY')
print(json.dumps(dict(arguments=sys.argv[4:])), flush=True)
if Path('fail-child').exists():
    print('isolated native stderr', file=sys.stderr, flush=True)
    sys.exit(7)
""", encoding="utf-8")
    if failure:
        (project / "fail-child").touch()
    expected = {"--execute", "--settle-retained-only" if action == "recover" else "--retry-unspent-once"}
    if daily:
        expected.add("--daily")
    # Two real script calls should create distinct local logs.
    for _ in range(2):
        result = invoke(project, "-Action", action, *(["-Daily"] if daily else []))
        assert result.returncode == (7 if failure else 0), result.stderr
        records = [json.loads(line) for line in result.stdout.decode("utf-8", errors="replace").splitlines()
                   if line.startswith('{"arguments":')]
        assert len(records) == 1
        assert len(records[0]["arguments"]) == len(expected)
        assert set(records[0]["arguments"]) == expected
    logs = list(work.glob("v3-2330-followup-scheduled-*.log"))
    assert len(logs) == 2
