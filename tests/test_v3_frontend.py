from pathlib import Path
from hashlib import sha256
import shutil
import subprocess
from unittest.mock import patch

from django.conf import settings
from django.test import Client, override_settings
import pytest


@override_settings(P6_STOCK_UNIVERSE=(("2330", "TWSE", "台積電"), ("6488", "TPEX", "環球晶")))
def test_v3_markup_keeps_rules_separate_and_has_no_javascript_fallback():
    with patch("django.db.backends.utils.CursorWrapper.execute", side_effect=AssertionError("HTML shell queried the database")):
        response = Client().get("/research/?symbol=6488&market=TPEX")
    assert response.status_code == 200
    page = response.content.decode()
    assert all(text in page for text in ("v3-status-panel","盤中進場研究","隔日掛單","短期與長期","模型可信度","<noscript>"))
    assert "v3-intraday-dashboard" in page and "盤中模型與影子觀測" in page
    assert all(text in page for text in ("v3-entry-dashboard","v3-entry-chart-3d","v3-entry-chart-5d","日線 × 分鐘整合與選價研究"))
    assert "aria-busy" in page and "正式買賣建議須通過獨立驗證" in page
    assert "v3-research-progress" in page and "v3-progress-3d" in page and "v3-progress-5d" in page
    assert all(text in page for text in ("v3-observation-dashboard","v3-chart-3d","v3-chart-5d","研究模型與觀測圖表","非正式買進建議"))
    assert 'data-symbol="6488" data-market="TPEX"' in page
    assert 'href="/?symbol=6488&amp;market=TPEX"' in page
    assert "market/js/app.js" not in page
    assert "data-prob-quality-slot" in page and "data-prob-api" in page
    for asset in ("v3-status.js", "probabilistic.js"):
        script = settings.BASE_DIR / "market/static/market/js" / asset
        version = sha256(script.read_bytes()).hexdigest()[:16]
        assert f"/static/market/js/{asset}?v={version}" in page


def test_invalid_research_selection_keeps_form_and_disables_lookup():
    client = Client()
    response = client.get("/research/?symbol=<script>&market=bad")
    assert response.status_code == 400
    page = response.content.decode()
    assert "請從清單選擇股票" in page and "v3-status.js" not in page
    assert "<script>" not in page
    assert client.post("/research/").status_code == 405


def test_v3_frontend_race_cache_and_failure_contract():
    node=shutil.which("node")
    if not node:
        pytest.skip("Node unavailable; V3 behavior tests not executed")
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([node,str(root/"tests/v3_frontend_regressions.cjs")],cwd=root,capture_output=True,text=True,check=False)
    assert result.returncode==0,result.stdout+result.stderr
    assert "V3 frontend status checks passed (25 suites)" in result.stdout
