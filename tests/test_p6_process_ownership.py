"""Execute real PowerShell functions against fake process/CIM providers only."""
from pathlib import Path
import json
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which('powershell.exe')


@pytest.mark.skipif(not POWERSHELL, reason='Windows PowerShell is required')
@pytest.mark.parametrize('scenario', [
    'unowned', 'wrong-path', 'foreign-listener', 'wrong-command',
    'wrong-child', 'missing-cim', 'worker-mismatch', 'owned',
    'no-listener', 'reused-before-stop', 'cim-microseconds',
    'console-host', 'fake-console-host',
    'no-duplicate-worker', 'reused-worker-start',
    'readonly-site-only',
])
def test_shutdown_only_stops_verified_processes(scenario):
    result = subprocess.run([
        POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
        '-File', str(ROOT / 'tests/p6_process_ownership.ps1'),
        '-SourcePath', str(ROOT / 'ops/p6-local.ps1'), '-Scenario', scenario,
    ], cwd=ROOT, capture_output=True, timeout=30)
    assert result.returncode == 0, (result.stdout + result.stderr).decode('utf-8', errors='replace')
    assert b'PASS' in result.stdout


@pytest.mark.skipif(not POWERSHELL, reason='Windows PowerShell is required')
def test_stop_plan_is_read_only_without_an_owned_record():
    # Unused record namespace; never pass the live website port.
    port = next(port for port in range(59125, 59225)
                if not (ROOT / f'work/p6-local-{port}.json').exists())
    result = subprocess.run([
        POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
        '-File', str(ROOT / 'ops/p6-local.ps1'), '-Action', 'stop-plan', '-Port', str(port),
    ], cwd=ROOT, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode('utf-8', errors='replace')
    plan = json.loads(result.stdout.decode('utf-8'))
    assert plan == dict(status='not_running_or_not_owned', port=port, dry_run=True,
                        site_processes=[], news_processes=[], changed=False)
    assert not (ROOT / f'work/p6-local-{port}.json').exists()
