"""Native Windows maintenance report handoff; never register a task or use HTTP."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell.exe")
pytestmark = pytest.mark.skipif(not POWERSHELL, reason="Windows PowerShell required")


@pytest.mark.parametrize("exit_code", [0, 7])
def test_maintenance_child_stderr_and_json_survive_scheduler(tmp_path, exit_code):
    project = tmp_path / "maintenance isolated project"
    ops = project / "ops"
    ops.mkdir(parents=True)
    work = project / "work"
    work.mkdir()
    for name in ("v3-maintenance.ps1", "v3-maintenance-scheduler.ps1"):
        shutil.copy2(ROOT / "ops" / name, ops / name)
    windows_root = Path(os.environ.get("WINDIR", os.environ.get("SystemRoot", r"C:\Windows")))
    windows_ps_modules = windows_root / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"
    env = dict(os.environ, FUGLE_API_KEY="", MARKET_DATA_AUTO_REFRESH="0",
               PYTHONIOENCODING="utf-8", RUN_MYSQL_INTEGRATION="NO", TEST_NATIVE_EXIT=str(exit_code))
    # Windows environment names are case-insensitive, but Python dict keys are
    # not. Replace the normalized key instead of adding a duplicate spelling.
    env["PSMODULEPATH"] = str(windows_ps_modules)
    timeout = 90 if env.get("WINDOWS_SCHEDULER_HOSTED_QA") == "1" else 45
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(work / "v3-qa312-env")],
                   check=True, capture_output=True, timeout=timeout)

    def invoke(*args):
        return subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
                               "-File", str(ops / "v3-maintenance-scheduler.ps1"), *args],
                              cwd=project, env=env, capture_output=True, timeout=timeout)

    plan = invoke("-Action", "plan", "-JobKind", "evaluate", "-Exchange", "TWSE")
    assert plan.returncode == 0, plan.stderr
    config = json.loads(plan.stdout.decode("utf-8"))["configuration"]
    config_path = work / "v3-maintenance-task-evaluate-TWSE.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    (project / "manage.py").write_text("""import json, os, sys
assert sys.argv[1] == 'run_research_maintenance'
assert '--settle-entry-research' in sys.argv and '--retrain-ready' in sys.argv
assert '--execute' in sys.argv and not os.environ.get('FUGLE_API_KEY')
assert os.environ['DJANGO_SETTINGS_MODULE'] == 'config.readonly_acceptance_settings'
print('isolated native warning', file=sys.stderr, flush=True)
print(json.dumps(dict(status='evaluated_research_only', witness='isolated')), flush=True)
sys.exit(int(os.environ['TEST_NATIVE_EXIT']))
""", encoding="utf-8")
    result = invoke("-Action", "run", "-JobKind", "evaluate", "-Exchange", "TWSE", "-ConfigPath", str(config_path))
    assert (result.returncode == 0) is (exit_code == 0), result.stderr
    logs = list(work.glob("v3-maintenance-task-run-*.log"))
    assert len(logs) == 1
    raw = logs[0].read_bytes()
    text = raw.decode("utf-16" if raw.startswith(bytes.fromhex("fffe")) else "utf-8", errors="replace")
    assert "isolated native warning" in text
    # The scheduler stdout, not only the private file, is consumed by the coordinator.
    reports = [json.loads(line) for line in result.stdout.decode("utf-8", errors="replace").splitlines()
               if line.lstrip().startswith('{"status":')]
    assert reports == [{"status": "evaluated_research_only", "witness": "isolated"}], result.stdout
    if exit_code:
        assert "native exit 7" in (text + result.stderr.decode("utf-8", errors="replace"))
