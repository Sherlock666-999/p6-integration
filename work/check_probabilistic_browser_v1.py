"""Read-only Edge checks against the running local website."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT="http://127.0.0.1:8125"
DAY=datetime.now(timezone(timedelta(hours=8))).date().isoformat()
OUT=Path.home()/"Desktop"/"codex生成"/DAY
OUT.mkdir(parents=True,exist_ok=True)


def wait_for_model(page):
    page.wait_for_selector("[data-prob-validation] li",state="attached",timeout=8000)


def main():
    result=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="msedge",headless=True)
        for width in (1440,390,320):
            page=browser.new_page(viewport={"width":width,"height":950},locale="zh-TW")
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            response=page.goto(ROOT+"/",wait_until="domcontentloaded")
            wait_for_model(page)
            page.locator("[data-probabilistic]").scroll_into_view_if_needed()
            path=OUT/f"TWStock-CORE-v1-{width}.png"
            page.screenshot(path=path)
            item=dict(width=width,document_width=page.evaluate("document.documentElement.scrollWidth"),
                      status=response.status,errors=errors,screenshot=str(path))
            assert item["document_width"]<=width
            assert page.locator("[data-prob='open']").inner_text()=="—"
            if width==1440:
                with page.expect_response(lambda r:"/api/v4/forecasts/5347/" in r.url) as event:
                    page.evaluate("""() => {
                        document.dispatchEvent(new CustomEvent("core:instrument",{detail:{symbol:"2303",market:"TWSE"}}));
                        document.dispatchEvent(new CustomEvent("core:instrument",{detail:{symbol:"5347",market:"TPEX"}}));
                    }""")
                assert event.value.json()["status"]=="model_unavailable"
                page.wait_for_function("document.querySelector('[data-prob-status]').textContent.includes('尚無模型')")
                assert page.locator("[data-prob='open']").inner_text()=="—"
                item["rapid_symbol_isolation"]=True
                page.goto(ROOT+"/research/?symbol=2330&market=TWSE",wait_until="domcontentloaded")
                wait_for_model(page)
                summary=page.locator(".probability-quality summary")
                summary.focus()
                page.keyboard.press("Enter")
                assert page.locator(".probability-quality").get_attribute("open") is not None
                page.wait_for_function("""window.Chart && [...document.querySelectorAll('[data-prob-chart]')]
                    .every(canvas => window.Chart.getChart(canvas)?.data.datasets.length > 0)""")
                page.screenshot(path=OUT/"TWStock-CORE-v1-quality.png")
                item["quality_rows"]=page.locator("[data-prob-validation] li").count()
                item["keyboard_opened_quality"]=True
                item["historical_charts_rendered"]=2
            assert not errors,errors
            result.append(item)
            page.close()
        browser.close()
    path=Path(__file__).resolve().parent/"probabilistic-core-v1"/"browser-check.json"
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print([(r["width"],r["document_width"],r["status"]) for r in result])


if __name__=="__main__":
    main()
