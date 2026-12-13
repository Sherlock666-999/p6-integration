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
    assert "TWStock CORE" in page
    assert f'data-intraday-mode="{settings.INTRADAY_QUOTE_MODE}"' in page
    assert "2330" in page
    assert "量價圖" in page and "行情摘要" in page
    assert all(label in page for label in ("總覽", "量價明細", "全球新聞", "基本面與持有", "歷史研究", "研究品質"))
    assert 'id="research-link"' in page
    assert 'id="v3-status-panel"' not in page
    overview = page.split('id="panel-overview"', 1)[1].split('id="panel-market"', 1)[0]
    assert "開盤預測" in overview and "盤中評估" in overview
    assert 'data-opening-version' in overview and 'data-intraday-history' in overview
    intraday = overview.split('data-horizon-panel="intraday"', 1)[1].split("</section>", 1)[0]
    assert 'data-horizon="3"' in intraday and 'data-horizon="5"' in intraday
    legacy = page.split('id="panel-legacy"', 1)[1].split('id="panel-news"', 1)[0]
    assert 'id="entry-title"' in legacy and 'id="entry-title"' not in overview
    assert "交易成本" not in page and "損益兩平" not in page
    assert "交易日買入區間" in legacy
    assert "next-range-value" in legacy and "next-range-backtest" in legacy


def test_opening_compares_both_horizons_before_the_disclosure():
    page = Client().get("/").content.decode("utf-8")
    opening = page.split('id="opening-title"', 1)[1].split("</article>", 1)[0]
    visible, details = opening.split("<details", 1)
    assert "預估勝率" in visible and "平均淨報酬" in visible and "扣除成本" in visible
    assert "data-opening-comparison" not in visible and "data-forecast-meter" not in opening
    assert "不利情境 P10" in details and "第 10 百分位" in details
    for period in ("3", "5"):
        assert f'<th scope="row">{period} 個交易日</th>' in visible
        for name in ("win", "net"):
            marker = f'data-prob="opening-{period}-{name}"'
            assert marker in visible and marker not in details
        for name in ("tail", "loss", "cvar", "downside", "samples"):
            assert f'data-prob="opening-{period}-{name}"' in details


def test_homepage_forecast_order_jump_targets_and_distinct_marker_controls():
    page = Client().get("/").content.decode("utf-8")
    assert 'id="quote-trace"' in page and 'id="quote-asof"' in page
    overview = page.split('id="panel-overview"', 1)[1].split('id="panel-market"', 1)[0]
    assert overview.index('data-prob="open"') < overview.index('data-opening-comparison') < overview.index('id="chart-title"')
    for target in ("intraday-title", "chart-title"):
        assert f'data-desk-jump="{target}" aria-controls="{target}"' in overview
        assert f'id="{target}" tabindex="-1"' in overview
    for kind in ("opening", "intraday"):
        assert f'data-prob="{kind}Generated"' in overview and f'data-prob="{kind}Cutoff"' in overview
    track, controls = overview.split('class="forecast-markers"', 1)
    for marker in ("estimate", "reference", "actual"):
        assert f'data-open-pin="{marker}"' in track
        assert f'data-open-marker="{marker}"' not in track
        assert f'<button type="button" data-open-marker="{marker}"' in controls


def test_local_styles_and_market_script_are_served_and_versioned():
    client = Client()
    response = client.get("/")
    page = response.content.decode("utf-8")
    assert response.status_code == 200
    for asset in ("css/app.css", "js/app.js", "js/news-intelligence.js", "js/probabilistic.js"):
        source_path = settings.BASE_DIR / "market" / "static" / "market" / asset
        assert source_path.exists()
        version = sha256(source_path.read_bytes()).hexdigest()[:16]
        assert f"/static/market/{asset}?v={version}" in page
        assert client.get(f"/static/market/{asset}").status_code == 200
    assert 'src="https://' not in page
    assert 'vendor/chart.umd.min.js' not in page
    assert "js/v3-status.js" not in page


def test_market_frontend_uses_safe_dom_and_only_market_api_routes():
    source = (settings.BASE_DIR / "market" / "static" / "market" / "js" / "app.js").read_text(encoding="utf-8")
    assert "textContent" in source
    assert "innerHTML" not in source
    assert "/api/v1/instruments/" not in source
    assert "/api/v1/intraday/hot/?scope=selected" in source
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
    for token in ("--base: #101010", "--text: #E5E5E5", "--secondary: #B5B5B5", "#343434",
                  "--up: #EF888C", "--down: #73C8A4", "--flat: #B7B7B7"):
        assert token.lower() in css.lower()
    assert "prefers-reduced-motion: reduce" in css
    assert 'aria-label="已保存的日線或分鐘價格與成交量。用方向鍵移動，空白鍵固定，Escape 清除。"' in html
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
