"""Real isolated launcher/child shutdown without Django, DB or live-site calls."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which('powershell.exe')


@pytest.mark.skipif(not POWERSHELL, reason='Windows PowerShell is required')
def test_real_isolated_site_and_worker_shutdown(tmp_path):
    (tmp_path / 'ISOLATED_PROCESS_TEST').touch()
    (tmp_path / 'manage.py').write_text('''# 主程式
import http.server
import sys
import time
if sys.argv[1] == "runserver":
    port = int(sys.argv[2].rsplit(":", 1)[1])
    http.server.HTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler).serve_forever()
else:
    while True:
        time.sleep(1)
''', encoding='utf-8')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    result = subprocess.run([
        POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
        '-File', str(ROOT / 'tests/p6_process_lifecycle.ps1'),
        '-SourcePath', str(ROOT / 'ops/p6-local.ps1'), '-PythonPath', sys.executable,
        '-SandboxPath', str(tmp_path), '-TestPort', str(port),
    ], cwd=ROOT, capture_output=True, timeout=50)
    assert result.returncode == 0, (result.stdout + result.stderr).decode('utf-8', errors='replace')
    report = json.loads(result.stdout.decode('utf-8'))
    assert report['status'] == 'passed' and report['all_stopped'] is True
    assert report['port'] != 8125
    (tmp_path / 'lifecycle-result.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
