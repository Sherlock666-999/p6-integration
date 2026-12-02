from hashlib import sha256
from unittest.mock import patch

from django.conf import settings
from django.test import Client, override_settings


def test_homepage_renders_market_shell_without_database_queries():
    client = Client()
    with patch("django.db.backends.utils.CursorWrapper.execute", side_effect=AssertionError("page view queried the database")):
        response = client.get("/")
    page = response.content.decode("utf-8")
    assert response.status_code == 200
    assert "台股觀測室" in page
    assert f'data-intraday-mode="{settings.INTRADAY_QUOTE_MODE}"' in page
    assert "2330" in page
    assert "量價圖" in page and "日線概況" in page
    assert all(label in page for label in ("總覽", "量價與進場", "全球新聞", "基本面與持有", "模型研究"))
    assert 'id="research-link"' in page
    assert 'id="v3-status-panel"' not in page
    assert 'id="panel-market"' in page and page.index('id="panel-market"') < page.index('id="entry-title"')
    assert "交易成本" not in page and "損益兩平" not in page
    assert "交易日買入區間" in page
    assert "next-range-value" in page and "next-range-backtest" in page


def test_local_styles_and_market_script_are_served_and_versioned():
    client = Client()
    response = client.get("/")
    page = response.content.decode("utf-8")
    assert response.status_code == 200
    for asset in ("css/app.css", "js/app.js"):
        source_path = settings.BASE_DIR / "market" / "static" / "market" / asset
        assert source_path.exists()
        version = sha256(source_path.read_bytes()).hexdigest()[:16]
        assert f"/static/market/{asset}?v={version}" in page
    for path in ("/static/market/css/app.css", "/static/market/js/app.js"):
        assert client.get(path).status_code == 200
    assert 'src="https://' not in page
    assert 'vendor/chart.umd.min.js' not in page
    assert "js/v3-status.js" not in page


def test_market_frontend_uses_safe_dom_and_only_market_api_routes():
    source = (settings.BASE_DIR / "market" / "static" / "market" / "js" / "app.js").read_text(encoding="utf-8")
    assert "textContent" in source
    assert "innerHTML" not in source
    assert "/api/v1/instruments/" in source
    assert "/api/v1/intraday/quotes/" in source
    assert "/api/v1/intraday/analysis/" in source
    assert "/api/v1/intraday/hot/" in source
    assert "/api/v1/history/" in source
    assert "/api/v1/intraday/next-range/" in source
    assert "api/v1/calculate" not in source
    assert "transaction" not in source.lower()
    assert "document.hidden" in source


def test_visual_tokens_and_chart_accessibility_are_present():
    css = (settings.BASE_DIR / "market" / "static" / "market" / "css" / "app.css").read_text(encoding="utf-8")
    html = Client().get("/").content.decode("utf-8")
    for token in ("#101010", "#F2F2F2", "#AAAAAA", "#343434", "#EF888C", "#73C8A4", "#B7B7B7"):
        assert token.lower() in css.lower()
    assert "prefers-reduced-motion: reduce" in css
    assert 'aria-label="資料庫已保存的日線或分鐘價格與成交量圖' in html
    assert 'data-period="intraday"' in html
    assert 'data-period="5d"' in html
    assert 'data-period="1m"' in html
    assert 'data-chart-mode="candle"' in html
    assert 'data-chart-mode="trend"' in html
    assert 'tabindex="0"' in html


def test_next_session_range_route_and_ui_use_explicit_validation_fields():
    source = (settings.BASE_DIR / "market" / "urls.py").read_text(encoding="utf-8")
    script = (settings.BASE_DIR / "market" / "static" / "market" / "js" / "app.js").read_text(encoding="utf-8")
    assert '"intraday/next-range/<str:symbol>/"' in source
    assert "payload.valid_for_date" in script
    assert "plausible_fill_rate" in script
    assert "after_cost_mean_return" in script
    assert "worst_max_adverse" in script


@override_settings(INTRADAY_QUOTE_MODE="disabled")
def test_homepage_reflects_disabled_realtime_mode_without_claiming_live_data():
    page = Client().get("/").content.decode("utf-8")
    assert 'data-intraday-mode="disabled"' in page
    source = (settings.BASE_DIR / "market" / "static" / "market" / "js" / "app.js").read_text(encoding="utf-8")
    assert 'mode === "fugle"' in source


def test_page_and_api_routes_do_not_expose_calculator_anymore():
    client = Client()
    assert client.post("/").status_code == 405
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code in (200, 503)
    assert client.get("/calculation-guide/").status_code == 404
    response = client.get("/api/v1/calculate/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/api/v1/csrf/").status_code == 404
