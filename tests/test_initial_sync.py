import json
import os
from pathlib import Path
import subprocess
import sys


def test_empty_database_can_be_initialized_then_search_and_quote():
    project_root = Path(__file__).resolve().parents[1]
    probe = Path(__file__).with_name("p5_initial_sync_probe.py")
    env = os.environ.copy()
    env["PYTHON_DOTENV_DISABLED"] = "1"
    env["DJANGO_DEBUG"] = "1"
    env["DJANGO_SETTINGS_MODULE"] = "tests.p5_initial_sync_settings"
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(project_root), env.get("PYTHONPATH", "")) if part
    )
    result = subprocess.run(
        [sys.executable, str(probe)],
        cwd=project_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
    assert lines, result.stdout + result.stderr
    outcome = json.loads(lines[-1])
    assert outcome["empty_search_count"] == 0
    assert outcome["empty_quote_code"] == "INSTRUMENT_NOT_FOUND"
    assert outcome["ready_before_sync"] == 200
    assert outcome["upstream_before_sync"] == 0
    assert outcome["initial_failure_code"] == "UPSTREAM_TIMEOUT"
    assert outcome["quote_price"] == "1235.00"
    assert outcome["quote_trade_date"] == "2026-10-08"
    assert outcome["search_count_after_sync"] == 1
    assert outcome["row_counts_after_repeat"] == {
        "instruments": 2,
        "daily_prices": 2,
        "quotes": 1,
    }


