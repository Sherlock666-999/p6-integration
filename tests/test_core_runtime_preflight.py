"""No private adapters, credentials, database or external process required."""
import json
from pathlib import Path
import runpy
import sys

import pytest


@pytest.mark.parametrize("phase", ["opening", "intraday", "settle"])
def test_clean_checkout_blocks_before_import_or_mutation(tmp_path, monkeypatch, capsys, phase):
    source = Path(__file__).resolve().parents[1] / "work" / "run_probabilistic_core_cycle.py"
    script = tmp_path / source.name
    script.write_bytes(source.read_bytes())
    monkeypatch.setattr(sys, "argv", [str(script), "--phase", phase, "--preflight"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(script), run_name="__main__")
    assert error.value.code == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "blocked_runtime_dependencies"
    assert result["phase"] == phase
    assert "prospective_v5_shadow_capture" in result["missing_adapters"]
    assert "walkforward_event_strategy_v5" in result["missing_adapters"]
    assert ("prospective_v5_shadow_settlement" in result["missing_adapters"]) == (phase == "settle")
    assert ("run_predictability_audit_v1" in result["missing_adapters"]) == (phase == "intraday")
    assert len(result["missing_artifacts"]) == (0 if phase == "settle" else 3)
    assert list(tmp_path.iterdir()) == [script]
