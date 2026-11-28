from pathlib import Path
import shutil
import subprocess

from django.test import Client
import pytest


def test_v3_markup_keeps_rules_separate_and_has_no_javascript_fallback():
    page=Client().get("/").content.decode()
    assert "規則觀察 · 盤中進場建議" in page
    assert all(text in page for text in ("v3-status-panel","現在買進","隔日掛單","短期與長期","模型可信度","<noscript>"))
    assert "v3-intraday-dashboard" in page and "盤中模型與影子觀測" in page
    assert all(text in page for text in ("v3-entry-dashboard","v3-entry-chart-3d","v3-entry-chart-5d","日線 × 分鐘整合與選價研究"))
    assert "aria-busy" in page and "正式買賣建議須通過獨立驗證" in page
    assert "v3-research-progress" in page and "v3-progress-3d" in page and "v3-progress-5d" in page
    assert all(text in page for text in ("v3-observation-dashboard","v3-chart-3d","v3-chart-5d","研究模型與觀測圖表","非正式買進建議"))


def test_v3_frontend_race_cache_and_failure_contract():
    node=shutil.which("node")
    if not node:
        pytest.skip("Node unavailable; V3 behavior tests not executed")
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([node,str(root/"tests/v3_frontend_regressions.cjs")],cwd=root,capture_output=True,text=True,check=False)
    assert result.returncode==0,result.stdout+result.stderr
    assert "22 suites" in result.stdout
