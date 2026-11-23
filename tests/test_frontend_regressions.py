from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_frontend_regressions():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; frontend behavior runner was not executed.")
    result = subprocess.run(
        [node, str(ROOT / "tests" / "frontend_regressions.cjs")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "frontend market regression checks passed" in result.stdout
