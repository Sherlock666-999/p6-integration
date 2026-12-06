import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

now=datetime.now(timezone(timedelta(hours=8)))
out=Path.home()/"Desktop"/"codex生成"/now.date().isoformat()
out.mkdir(parents=True,exist_ok=True)
records=[]
with sync_playwright() as p:
    browser=p.chromium.launch(channel="msedge",headless=True)
    for width in (1440,390):
        page=browser.new_page(viewport={"width":width,"height":950},locale="zh-TW")
        for endpoint in ("/api/v1/intraday/quotes/","/api/v1/intraday/hot/","/api/v1/quotes/"):
            page.route("**"+endpoint+"**",lambda r:r.abort())
        errors=[]
        requests=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("request",lambda r:requests.append(r.url))
        url="http://127.0.0.1:8125/"
        with page.expect_response(lambda r:"/api/v4/forecasts/2330/" in r.url) as initial:
            response=page.goto(url,wait_until="domcontentloaded")
        assert response.status==200 and initial.value.ok
        assert response.headers.get("x-data-write-policy")=="read-only-acceptance"
        forecast=initial.value.json()
        assert "npa_research" not in forecast and not page.locator("[data-npa-study]").count()
        control=page.locator("[data-opening-version]")
        control.wait_for(state="visible")
        assert forecast["preopen_research"]["status"]=="not_observed"
        assert page.locator('[data-prob="open"]').inner_text()=="2,260"
        pathname=out/f"TWStock-CORE-V2-8125-{width}-{now:%H%M%S}.png"
        page.screenshot(path=pathname,full_page=True)
        control.focus()
        control.press("End")
        page.wait_for_function("document.querySelector('[data-prob-label=opening]').textContent.includes('等待首筆')")
        assert page.locator('[data-prob="open"]').inner_text()=="—"
        preopen=out/f"TWStock-CORE-V2-8125-preopen-{width}-{now:%H%M%S}.png"
        page.locator(".forecast-open").screenshot(path=preopen)
        control.press("Home")
        assert page.locator('[data-prob="open"]').inner_text()=="2,260"
        assert len([u for u in requests if "/api/v4/forecasts/" in u])==1
        geometry=page.evaluate("""() => {
          const box=(selector) => {
            const node=document.querySelector(selector);
            if (!node) return null;
            const {x,y,width,height}=node.getBoundingClientRect();
            return {x,y,width,height};
          };
          return {documentWidth:document.documentElement.scrollWidth, chart:box('#chart-title'),
            canvas:box('.trading-workspace canvas'), version:box('[data-opening-version]'),
            panel:box('.forecast-open')};
        }""")
        assert geometry["documentWidth"]==width and geometry["version"]["height"]>=44
        assert geometry["version"]["x"]+geometry["version"]["width"]<=geometry["panel"]["x"]+geometry["panel"]["width"]
        if width==1440:
            with page.expect_response(lambda r:"/api/v4/forecasts/5347/" in r.url) as changed:
                page.evaluate("""() => document.dispatchEvent(new CustomEvent("core:instrument",
                    {detail:{symbol:"5347",market:"TPEX"}}))""")
            assert changed.value.json()["preopen_research"]["status"]=="instrument_unavailable"
            control.wait_for(state="hidden")
            assert page.locator('[data-prob="open"]').inner_text()=="—"
            research=page.goto(url+"research/?symbol=2330&market=TWSE",wait_until="domcontentloaded")
            assert research.ok
            panel=page.locator("[data-cadence-block]")
            panel.wait_for(state="visible")
            panel.locator("summary").focus()
            panel.locator("summary").press("Enter")
            assert panel.get_attribute("open") is not None
            assert panel.locator("[data-cadence-metrics] li").count()==3
            assert panel.locator("[data-cadence-conditional] li").count()==3
            npa=page.locator("[data-npa-study]")
            npa.wait_for(state="visible")
            npa.locator(":scope > summary").press("Enter")
            assert npa.get_attribute("open") is not None
            assert "正式獲利機率沿用 CORE" in npa.locator("[data-npa-status]").inner_text()
            assert "已記錄 0 筆" in npa.locator("[data-npa-status]").inner_text()
            page.goto(url,wait_until="domcontentloaded")
            page.locator("#tab-news").click()
            page.wait_for_function("document.querySelector('[data-news-health-summary]').textContent.includes('排程休息')")
        assert not errors,errors
        records.append(dict(width=width,status=response.status,geometry=geometry,
                            screen=str(pathname),preopen=str(preopen),page_errors=errors,
                            extra_forecast_requests_on_switch=0))
        page.close()
    browser.close()
Path("work/core-v2/browser-8125.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(records,ensure_ascii=True))
