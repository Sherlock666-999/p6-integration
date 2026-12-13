const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../market/static/market/js/v3-status.js"), "utf8");

class Node {
  constructor() { this.children = []; this._text = ""; this.disabled = false; this.attributes = {}; this.events = {}; }
  set textContent(value) { this.children = []; this._text = String(value); }
  get textContent() { return this._text + this.children.map((item) => item.textContent).join(""); }
  replaceChildren(...nodes) { this.children = [...nodes]; this._text = ""; }
  appendChild(node) { this.children.push(node); }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(key, value) { this.attributes[key] = value; }
  addEventListener(key, callback) { this.events[key] = callback; }
}
const flush = async () => { for (let index = 0; index < 24; index++) await Promise.resolve(); };
function stock(symbol = "2330", exchange = "TWSE") { return { symbol, exchange, name: `${exchange}-${symbol}` }; }
function payload(item) {
  const data = { symbol: item.symbol, exchange: item.exchange, name: item.name, as_of: "2026-11-20T07:00:00+00:00", products: {},
    model_status: { registered_artifacts: 1, models: [{ version: `${item.symbol}-fixture`, horizon: 3, artifact_kind: "evaluation_report", blockers: ["brier_improvement"] }] } };
  for (const [key, horizon] of Object.entries({ intraday: "3d", next_limit: "1d", "3d": "3d", "5d": "5d", "6m": "6m", "12m": "12m" })) {
    data.products[key] = { symbol: item.symbol, exchange: item.exchange, horizon, reason: `${item.symbol}-reason`, missing: ["no_approved_serving_model"], probability: "0.99", expected_net_return: "99", data_as_of: null };
  }
  return data;
}
function response(data, status = 200, retryAfter = null) {
  return { ok: status === 200, status, headers: { get: (key) => key === "Retry-After" ? retryAfter : "application/json" }, json: async () => data };
}
function observations(horizon = 3) {
  return { symbol: "2330", exchange: "TWSE", horizon, prospective: [], historical_replay: [{ mode: "historical_replay" }],
    runtime_status: [{ selected_for_next_job: true, model_id: "2330-C1-logistic-runtime-v1", model_version: "isolated-C1-v1", status: "cost_calendar_preflight_ready" }],
    research_only: true, servable: false };
}
function runtime(handler = null) {
  const nodes = new Map(), events = new Map(), calls = [], timers = new Map();
  let now = Date.parse("2026-11-20T07:00:00Z"), timerId = 0;
  const get = (id) => { if (!nodes.has(id)) nodes.set(id, new Node()); return nodes.get(id); };
  const document = { hidden: false, getElementById: get, createElement: () => new Node(), createElementNS: (_ns, tag) => { const node = new Node(); node.tag = tag; return node; }, addEventListener: (name, callback) => events.set(name, callback) };
  const window = { setTimeout: (fn, delay) => { const id = ++timerId; timers.set(id, { fn, at: now + delay }); return id; }, clearTimeout: (id) => timers.delete(id) };
  class FakeDate extends Date { constructor(...args) { super(...(args.length ? args : [now])); } static now() { return now; } }
  const fetch = async (url, options) => {
    calls.push(url);
    if (handler) { const result = handler(url, options, calls); if (result) return result; }
    if (url.includes("data-coverage")) return response({ research_archives: {} });
    const parsed = new URL(url, "http://test");
    if (url.includes("research-observations")) return response(observations(Number(parsed.searchParams.get("horizon").slice(0, -1))));
    return response(payload(stock(parsed.pathname.split("/").filter(Boolean).at(-1), parsed.searchParams.get("market"))));
  };
  vm.runInNewContext(source, { window, document, fetch, AbortController, Date: FakeDate, Intl, Map, Set, Object, Number, String, Error, encodeURIComponent });
  return { window, document, get, calls,
    overviewCalls: () => calls.filter((url) => url.includes("/overview/")),
    visibility: (hidden) => { document.hidden = hidden; events.get("visibilitychange")(); },
    advance: async (ms) => {
      const until = now + ms;
      for (let guard = 0; guard < 100; guard++) {
        const next = [...timers.entries()].sort((a, b) => a[1].at - b[1].at)[0];
        if (!next || next[1].at > until) break;
        timers.delete(next[0]); now = next[1].at; await next[1].fn(); await flush();
      }
      now = until; await flush();
    },
  };
}

async function testRepeatedSelectionSharesReadAndNeverDisplaysFixturePredictions() {
  const r = runtime();
  for (let count = 0; count < 10; count++) r.window.TWStockV3.select(stock());
  await flush();
  for (let count = 0; count < 10; count++) r.window.TWStockV3.select(stock());
  await flush();
  assert.equal(r.overviewCalls().length, 1);
  assert.equal(r.get("v3-now-return").textContent, "—");
  assert.equal(r.get("v3-now-risk").textContent, "—");
  assert.ok(r.get("v3-now-status").textContent.includes("待驗證"));
}
async function testLateOldResponseAndClearCannotOverwriteNewStock() {
  let release;
  const r = runtime((url) => url.includes("2603/") ? new Promise((resolve) => { release = resolve; }) : null);
  r.window.TWStockV3.select(stock("2603"));
  r.window.TWStockV3.select(stock("2618")); await flush();
  r.window.TWStockV3.select(stock("2881")); await flush();
  release(response(payload(stock("2603")))); await flush();
  assert.ok(r.get("v3-stock").textContent.includes("2881"));
  assert.equal(r.get("v3-now-reason").textContent, "2881-reason");
  assert.ok(r.get("v3-model-reasons").textContent.includes("2881-fixture"));
  r.window.TWStockV3.clear(); await flush();
  assert.equal(r.get("v3-now-status").textContent, "等待選股");
}
async function testMarketIsPartOfIdentityAndCacheKey() {
  const r = runtime();
  r.window.TWStockV3.select(stock("2330", "TWSE")); await flush();
  r.window.TWStockV3.select(stock("2330", "TPEX")); await flush();
  assert.equal(r.overviewCalls().length, 2);
  assert.ok(r.get("v3-stock").textContent.includes("上櫃"));
}
async function testFailureLabelsOnlyOwnOlderCacheAndDoesNotBorrowOtherStock() {
  let fail = false;
  const r = runtime((url) => fail && url.includes("/overview/") ? response({}, 503) : null);
  r.window.TWStockV3.select(stock()); await flush(); fail = true;
  await r.advance(60_000);
  assert.ok(r.get("v3-feedback").textContent.includes("較舊紀錄"));
  r.window.TWStockV3.select(stock("2881")); await flush();
  assert.equal(r.get("v3-now-status").textContent, "暫無法驗證");
  assert.ok(!r.get("v3-checked-at").textContent.includes("沿用"));
}
async function testRetryAfterIsSharedAcrossStockSwitchAndManualRefresh() {
  let limited = false;
  const r = runtime((url) => limited && url.includes("/overview/") ? response({}, 429, "120") : null);
  r.window.TWStockV3.select(stock()); await flush(); limited = true;
  r.get("v3-refresh").events.click(); await flush();
  const count = r.overviewCalls().length;
  r.window.TWStockV3.select(stock("2881")); r.get("v3-refresh").events.click(); await flush();
  await r.advance(119_000); assert.equal(r.overviewCalls().length, count);
  limited = false; await r.advance(1000); assert.equal(r.overviewCalls().length, count + 1);
}
async function testHttpDateRetryAfterBlocksManualAndAutomaticRefresh() {
  const retryUntil = new Date(Date.parse("2026-11-20T07:00:00Z") + 120_000).toUTCString();
  let rateLimited = true;
  const r = runtime(url => rateLimited && url.includes("/overview/") ? response({}, 429, retryUntil) : null);
  r.window.TWStockV3.select(stock()); await flush();
  const count = r.overviewCalls().length;
  rateLimited = false;
  r.get("v3-refresh").events.click();
  r.window.TWStockV3.select(stock("2881"));
  await r.advance(119_000);
  assert.equal(r.overviewCalls().length, count);
  await r.advance(1000);
  assert.equal(r.overviewCalls().length, count + 1);
}
async function testEvery429KeepsTheLongestBackoffAcrossConcurrentEndpoints() {
  const r = runtime(url => {
    if (url.includes("data-coverage")) return response({}, 429, "30");
    if (url.includes("research-observations") && url.includes("3d")) return response({}, 429, "120");
    if (url.includes("research-observations") && url.includes("5d")) return response({}, 429, "10");
    return null;
  });
  r.window.TWStockV3.select(stock()); await flush();
  const count = r.overviewCalls().length;
  assert.equal(count, 1);
  r.get("v3-refresh").events.click();
  r.window.TWStockV3.select(stock("2881"));
  await r.advance(119_000);
  assert.equal(r.overviewCalls().length, count);
  await r.advance(1000);
  assert.equal(r.overviewCalls().length, count + 1);
}
async function testHiddenPagePausesAndVisiblePageReadsExpiredStatus() {
  const r = runtime(); r.window.TWStockV3.select(stock()); await flush();
  r.visibility(true); await r.advance(180_000); assert.equal(r.overviewCalls().length, 1);
  r.visibility(false); await flush(); assert.equal(r.overviewCalls().length, 2);
}
async function testTimeoutAndWrongIdentityRemainUnverified() {
  const r = runtime((url, options) => url.includes("/overview/") ? new Promise((_resolve, reject) => options.signal.addEventListener("abort", () => reject(new Error("aborted")))) : null);
  r.window.TWStockV3.select(stock()); await r.advance(8000);
  assert.ok(r.get("v3-feedback").textContent.includes("逾時"));
  assert.equal(r.get("v3-refresh").disabled, false);
  const mismatch = runtime((url) => url.includes("/overview/") ? response(payload(stock("2603"))) : null);
  mismatch.window.TWStockV3.select(stock()); await flush();
  assert.equal(mismatch.get("v3-now-status").textContent, "暫無法驗證");
}
async function testSafeTextAndBoundedThirtyStockCache() {
  const r = runtime();
  r.window.TWStockV3.select({ ...stock(), name: "<script>unsafe</script>" }); await flush();
  assert.ok(r.get("v3-stock").textContent.includes("<script>"));
  assert.equal(r.get("v3-stock").children.length, 0);
  for (let number = 1000; number < 1031; number++) { r.window.TWStockV3.select(stock(String(number))); await flush(); }
  const count = r.overviewCalls().length;
  r.window.TWStockV3.select(stock()); await flush(); assert.equal(r.overviewCalls().length, count + 1);
}
async function testAutomaticPollDisplaysNewFixtureVersionWithoutReload() {
  let revised = false;
  const r = runtime((url) => {
    if (!url.includes("/overview/")) return null;
    const data = payload(stock());
    data.model_status.models[0].version = revised ? "isolated-revision-v2" : "isolated-original-v1";
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  assert.ok(r.get("v3-model-reasons").textContent.includes("isolated-original-v1"));
  revised = true; await r.advance(60_000);
  assert.ok(r.get("v3-model-reasons").textContent.includes("isolated-revision-v2"));
  assert.equal(r.overviewCalls().length, 2);
}
async function testObservationsSeparateReplayAndReuseWithoutExtraSelectionRequests() {
  const r = runtime(); r.window.TWStockV3.select(stock()); await flush();
  assert.ok(r.get("v3-observations").textContent.includes("事前研究觀測 0 筆"));
  assert.equal(r.get("v3-research-progress").hidden, false);
  assert.equal(r.get("v3-progress-3d").textContent, "觀測0筆 · 結算0筆");
  assert.equal(r.get("v3-progress-5d").textContent, "觀測0筆 · 結算0筆");
  assert.ok(r.get("v3-research-progress-note").textContent.includes("歷史重播不是事前預測"));
  assert.ok(r.get("v3-observations").textContent.includes("工程重播 1 筆（非事前預測）"));
  assert.ok(r.get("v3-observations").textContent.includes("isolated-C1-v1"));
  for (let i = 0; i < 10; i++) r.window.TWStockV3.select(stock());
  await flush();
  assert.equal(r.calls.filter((url) => url.includes("research-observations")).length, 2);
  assert.ok(r.get("v3-observations").textContent.includes("isolated-C1-v1"));
  r.window.TWStockV3.select(stock("2881")); await flush();
  assert.equal(r.get("v3-research-progress").hidden, true);
  assert.ok(!r.get("v3-observations").textContent.includes("isolated-C1-v1"));
  assert.equal(r.get("v3-observation-links").hidden, true);
  r.window.TWStockV3.select(stock()); await flush();
  assert.ok(r.get("v3-observations").textContent.includes("isolated-C1-v1"));
}
async function testLateObservationResponseNeverLeaksIntoAnotherStock() {
  const releases = [];
  const r = runtime((url) => url.includes("research-observations") ? new Promise((resolve) => releases.push({ url, resolve })) : null);
  r.window.TWStockV3.select(stock()); await flush(); assert.equal(releases.length, 2);
  r.window.TWStockV3.select(stock("2881")); await flush();
  for (const item of releases) item.resolve(response(observations(item.url.includes("5d") ? 5 : 3)));
  await flush();
  assert.ok(r.get("v3-stock").textContent.includes("2881"));
  assert.ok(!r.get("v3-observations").textContent.includes("isolated-C1-v1"));
  assert.equal(r.get("v3-observation-links").hidden, true);
  r.window.TWStockV3.select(stock()); await flush();
  assert.equal(releases.length, 4, "A cached overview without observations must retry the interrupted observation read");
  for (const item of releases.slice(2)) item.resolve(response(observations(item.url.includes("5d") ? 5 : 3)));
  await flush();
  assert.ok(r.get("v3-observations").textContent.includes("isolated-C1-v1"));
}

async function testVisibleProgressSeparatesNaturalMaturityAndKeepsRecommendationsDisabled() {
  const r = runtime((url) => {
    if (url.includes("/overview/2330/")) {
      const data = payload(stock());
      data.evening_schedule = { status: "scheduled", next_fixed_at: "2026-11-30T19:55:00+08:00" };
      data.minute_permissions = {
        m1: { status: "verified", expires_at: "2026-12-05T20:27:06+08:00" },
        fixed: { status: "unverified" },
        daily: { status: "verified", expires_at: "2026-01-01T20:27:06+08:00" },
      };
      data.evening_cycle = { status: "completed_with_blocks", can_shutdown: true, updated_at: data.as_of,
        phases: [
          { name: "official_daily", state: "blocked", reason: "current_2330_daily_bar_unconfirmed" },
          { name: "minute_and_fixed_settlement", state: "complete", reason: "pending_maturity", verified_minutes: 266,
            outcome_states_by_horizon: { 3: { observed_price_only_proxy: 3 }, 5: { pending_maturity: 2 } } },
          { name: "market_news", state: "blocked", reason: "approved_news_scope_missing",
            source_checks: { news: "committed", market: "cooldown", institutional: "committed", revenue: "not_due" } },
          { name: "daily_settlement_and_learning", state: "blocked", reason: "accumulating_mature_candidate_outcomes",
            training_checks: { cash: { horizons: { 3: { status: "blocked_data" } } }, adaptive: { horizons: {
              3: { status: "forward_adaptive_candidate_registered" }, 5: { status: "accumulating_mature_candidate_outcomes" },
            } } } },
        ] };
      return response(data);
    }
    if (!url.includes("research-observations")) return null;
    const horizon = Number(new URL(url, "http://test").searchParams.get("horizon").slice(0, -1));
    const data = observations(horizon);
    data.prospective = horizon === 3
      ? [{ result_status: "pending_maturity_or_evidence" }, { result_status: "settled_research" }]
      : [{ result_status: "blocked_data" }];
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  const phases = r.get("v3-evening-phases").textContent;
  assert.match(r.get("v3-evening-schedule").textContent, /19:55:00.*休市時略過行情作業/);
  assert.match(r.get("v3-minute-permission-list").textContent, /M1 盤中 · 已通過本機預檢.*20:27:06/);
  assert.match(r.get("v3-minute-permission-list").textContent, /固定日期盤後 · 未通過本機預檢/);
  assert.match(r.get("v3-minute-permission-list").textContent, /每日盤後 · 本機授權紀錄已到期/);
  for (const line of ["等待當日 2330 日 K", "266 根分鐘 K 已確認", "等待持有期到期", "新聞來源授權未設定", "成熟樣本不足"]) {
    assert.ok(phases.includes(line), line);
  }
  assert.match(phases, /3 日研究結算 · 已結算 3 個情境/);
  assert.match(phases, /5 日研究結算 · 待到期 2 個情境/);
  assert.match(phases, /現金報酬模型 · 3 日 證據不足/);
  assert.match(phases, /自適應選價 · 3 日 已保存研究候選/);
  assert.match(phases, /自適應選價 · 5 日 累積成熟樣本/);
  assert.match(phases, /公司公告 · 已保存/);
  assert.match(phases, /含息大盤 · 等候來源重試/);
  assert.match(phases, /前一交易日法人 · 已保存/);
  assert.match(phases, /月營收 · 未到更新時間/);
  assert.ok(r.get("v3-evening-updated").textContent.includes("可關機"));
  assert.equal(r.get("v3-progress-3d").textContent, "觀測2筆 · 結算1筆");
  assert.equal(r.get("v3-progress-5d").textContent, "觀測1筆 · 結算0筆");
  assert.ok(r.get("v3-observations").textContent.includes("排程觸發方式未驗證"));
  assert.ok(!r.get("v3-observations").textContent.includes("自然事前觀測"));
  assert.ok(r.get("v3-research-progress-note").textContent.includes("預檢通過也不代表正式買進勝率"));
  assert.equal(r.get("v3-now-return").textContent, "—");
  assert.equal(r.get("v3-limit-price").textContent, "—");
  r.window.TWStockV3.clear();
  assert.equal(r.get("v3-evening-cycle").hidden, true);
  assert.equal(r.get("v3-evening-schedule").hidden, true);
  assert.equal(r.get("v3-minute-permissions").hidden, true);
  assert.equal(r.get("v3-research-progress").hidden, true);
}

function chartFixture(horizon, model = "C0", opts = {}) {
  const date = opts.date || "2026-11-18";
  const signal = date + "T12:00:00+00:00";
  return {
    symbol: "2330", horizon, model_id: model === "C1" ? "2330-C1-logistic-runtime-v1" : "2330-raw-logistic-runtime-v1",
    model_version: "isolated-" + model + "-v1", mode: "prospective_shadow",
    signal_at: signal, prediction_created_at: date + "T12:00:01+00:00",
    output: { probability: model === "C0" ? "0.42" : "0.61", expected_net_return: "0.012", max_adverse_proxy: "-0.021" },
    result_status: "pending_maturity", realized_label: null,
    record_sha256: (model === "C0" ? "a" : "b").repeat(56) + date.replaceAll("-", ""),
    research_only: true, servable: false, is_prospective_prediction: true, ...opts.row,
  };
}
function chartResponse(url, rows) {
  const horizon = Number(new URL(url, "http://test").searchParams.get("horizon").slice(0, -1));
  const data = observations(horizon);
  data.prospective = rows(horizon);
  data.historical_replay = [{ output: { probability: "0.9999" }, realized_label: { net_total_return: "1" }, is_prospective_prediction: false }];
  return response(data);
}
function descendants(node) { return [node, ...node.children.flatMap(descendants)]; }
async function testChartDisplaysOnlySavedResearchValuesAndSeparateHorizons() {
  const r = runtime((url) => url.includes("research-observations") ? chartResponse(url, (h) => h === 3
    ? [chartFixture(h, "C0"), chartFixture(h, "C1")]
    : [chartFixture(h, "C0", { row: { output: { probability: "0.27", expected_net_return: "-0.003", max_adverse_proxy: "-0.04" } } })]) : null);
  r.window.TWStockV3.select(stock()); await flush();
  const three = r.get("v3-chart-3d"), five = r.get("v3-chart-5d");
  assert.equal(r.get("v3-observation-dashboard").hidden, false);
  assert.ok(three.textContent.includes("42.00%") && three.textContent.includes("61.00%"));
  assert.ok(three.textContent.includes("+1.20%") && three.textContent.includes("-2.10%"));
  assert.ok(three.textContent.includes("未結算") && three.textContent.includes("不足兩個訊號時間"));
  assert.ok(five.textContent.includes("27.00%") && !five.textContent.includes("61.00%"));
  assert.ok(!three.textContent.includes("99.99%") && !three.textContent.includes("100.00%"));
  assert.ok(descendants(three).some(n => n.attributes.style === "width:42.0000%"));
  assert.equal(r.get("v3-now-return").textContent, "—");
  assert.equal(r.get("v3-limit-price").textContent, "—");
  r.window.TWStockV3.select(stock("2881")); await flush();
  assert.equal(r.get("v3-observation-dashboard").hidden, true);
  assert.ok(!three.textContent.includes("61.00%"));
}
async function testChartMissingAndPendingValuesAreNotZeroOrSettledReturns() {
  const r = runtime((url) => url.includes("research-observations") ? chartResponse(url, (h) => [
    chartFixture(h, "C0", { row: { output: { probability: null, expected_net_return: "", max_adverse_proxy: true },
      realized_label: { status: "ready_research_label", net_total_return: ".77" } } }),
    chartFixture(h, "C1", { row: { output: { probability: "1.2", expected_net_return: "NaN", max_adverse_proxy: "0.05" },
      result_status: "settled_research", realized_label: { status: "ready_research_label", net_total_return: "-0.006" } } }),
  ]) : null);
  r.window.TWStockV3.select(stock()); await flush();
  const node = r.get("v3-chart-3d"), content = node.textContent;
  assert.ok(content.includes("機率缺值或無效") && content.includes("-0.60%"));
  assert.ok(!content.includes("77.00%") && !content.includes("120.00%") && !content.includes("0.00%"));
  assert.ok(!descendants(node).some(n => n.attributes.class === "v3-chart-segment v3-chart-c0"));
  assert.ok(content.includes("已結算1") || content.includes("已結算 1"));
}
async function testChartTrendDoesNotConnectAcrossVersionOrMissingObservation() {
  const r = runtime((url) => url.includes("research-observations") ? chartResponse(url, (h) => [
    chartFixture(h, "C0", { date: "2026-11-16" }),
    chartFixture(h, "C1", { date: "2026-11-16" }),
    chartFixture(h, "C0", { date: "2026-11-17", row: { model_version: "isolated-C0-v2" } }),
    chartFixture(h, "C1", { date: "2026-11-17", row: { output: { probability: null } } }),
    chartFixture(h, "C0", { date: "2026-11-18", row: { model_version: "isolated-C0-v2" } }),
    chartFixture(h, "C1", { date: "2026-11-18" }),
  ]) : null);
  r.window.TWStockV3.select(stock()); await flush();
  const nodes = descendants(r.get("v3-chart-3d"));
  assert.equal(nodes.filter(n => n.tag === "svg").length, 1);
  assert.equal(nodes.filter(n => n.attributes.class === "v3-chart-line v3-chart-c0").length, 1);
  assert.equal(nodes.filter(n => n.attributes.class === "v3-chart-line v3-chart-c1").length, 0);
  assert.equal(nodes.filter(n => n.tag === "circle").length, 5);
  assert.ok(r.get("v3-chart-3d").textContent.includes("查閱圖表數值與結算紀錄"));
}
async function testChartStaleCacheAndMalformedIdentityFailClosed() {
  let fail = false;
  const r = runtime((url) => url.includes("research-observations") ? (fail ? response({}, 503)
    : chartResponse(url, (h) => [chartFixture(h)])) : null);
  r.window.TWStockV3.select(stock()); await flush(); fail = true;
  await r.advance(60_000);
  assert.ok(r.get("v3-chart-status").textContent.includes("沿用較舊"));
  assert.ok(r.get("v3-chart-3d").textContent.includes("42.00%"));
  const invalid = runtime((url) => url.includes("research-observations") ? chartResponse(url, (h) => [
    chartFixture(h, "C0", { row: { symbol: "2881" } }),
  ]) : null);
  invalid.window.TWStockV3.select(stock()); await flush();
  assert.ok(invalid.get("v3-chart-3d").textContent.includes("暫不繪圖"));
  assert.ok(!invalid.get("v3-chart-3d").textContent.includes("42.00%"));
  const failed = runtime((url) => url.includes("research-observations") ? response({}, 503) : null);
  failed.window.TWStockV3.select(stock()); await flush();
  assert.ok(failed.get("v3-chart-status").textContent.includes("未知不算0"));
  assert.ok(!failed.get("v3-chart-3d").textContent.includes("0筆"));
}
async function testMinuteProxyIsSeparateFromDailyAndClearsOnSwitch() {
  const r = runtime((url) => {
    if (!url.includes("research-observations")) return null;
    const h = Number(new URL(url,"http://test").searchParams.get("horizon").slice(0,-1));
    const data = observations(h);
    data.intraday_bootstrap = {scope:"TWSE2330",horizon:h,research_only:true,servable:false,
      probability_calibrated:false,models:[{version:"a".repeat(64),trained_at:"2026-11-20T06:00:00+00:00",
        since:"2026-08-21",until:"2026-11-20",training_rows:81,beats_baselines:false,
        holdout:{rows:36,brier:.2637,baseline_brier:.1887,rmse:.0573,baseline_rmse:.049}}],forward_scores:[]};
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  assert.equal(r.get("v3-intraday-dashboard").hidden,false);
  assert.ok(r.get("v3-intraday-chart-3d").textContent.includes("0.2637"));
  assert.ok(r.get("v3-intraday-chart-3d").textContent.includes("尚未保存任何真實盤中事前分數"));
  assert.equal(r.get("v3-now-return").textContent,"—");
  r.window.TWStockV3.select(stock("2881")); await flush();
  assert.equal(r.get("v3-intraday-dashboard").hidden,true);
  assert.ok(!r.get("v3-intraday-chart-3d").textContent.includes("0.2637"));
}
function entryFixture(horizon,withScore=false) {
  const version="d".repeat(64), metrics=accuracy=>({rows:90,dates:30,brier:.21,baseline_brier:.23,
    logloss:.61,baseline_logloss:.63,rmse:.03,baseline_rmse:.04,accuracy});
  const policy={complete_signals:30,unknown_signals:0,selected:0,assumed_fills:0,mean_net_per_complete_signal:0};
  const data=observations(horizon);
  data.entry_research={schema:"2330-entry-forward-research-v1",scope:"TWSE2330",horizon,
    status:"research_only",research_only:true,servable:false,probability_calibrated:false,broker_fills_verified:false,
    automatic_selection:false,models:[{version,trained_at:"2026-11-20T05:00:00Z",holdout:{
      next_session:{...metrics(.6),rows:30},matched_intraday:{daily:metrics(.64),minute:metrics(.71),fused:metrics(.72)},
      price_policy:Object.fromEntries(["next_session","10:30","11:30","12:30"].map(s=>[s,policy]))}}],
    scores:[],forward_comparison:[]};
  if (withScore) {
    const scores=Object.fromEntries(["daily","minute","fused"].map(key=>[key,{
      raw_probability:horizon===3?.635:.425,net_return_score:.012,probability_calibrated:false}]));
    data.entry_research.scores=[{schema:data.entry_research.schema,scope:"TWSE2330",horizon,slot:"10:30",
      version,input_sha256:"e".repeat(64),artifact_sha256:"f".repeat(64),signal_at:"2026-11-20T02:30:00Z",
      created_at:"2026-11-20T02:30:15Z",research_only:true,servable:false,context:{status:"ready"},
      output:{immediate_entry_scores:scores,limit_scenario:{status:"research_candidate",candidate_price:"995",
        research_only:true,servable:false,broker_fills_verified:false,tradability_verified:false,broker_fill_probability:null}},outcome:null}];
  }
  return data;
}
function entryResponse(url,withScore=false,mutate=x=>x) {
  if (!url.includes("research-observations")) return null;
  const h=Number(new URL(url,"http://test").searchParams.get("horizon").slice(0,-1));
  return response(mutate(entryFixture(h,withScore)));
}
async function testEntryHistoryWithoutAnyForwardScore() {
  const r=runtime(url=>entryResponse(url));r.window.TWStockV3.select(stock());await flush();
  const panel=r.get("v3-entry-chart-3d");
  assert.equal(r.get("v3-entry-dashboard").hidden,false);
  assert.ok(panel.textContent.includes("72.00%") && panel.textContent.includes("0.2100"));
  assert.ok(panel.textContent.includes("尚未保存任何真實整合模型事前分數"));
  assert.ok(panel.textContent.includes("選價0／完整30"));
  assert.ok(!panel.textContent.includes("當時保存研究候選價"));
  assert.equal(r.get("v3-limit-price").textContent,"—");
  assert.equal(r.calls.filter(url=>url.includes("research-observations")).length,2);
  r.window.TWStockV3.select(stock("2881"));await flush();
  assert.equal(r.get("v3-entry-dashboard").hidden,true);
  assert.ok(!panel.textContent.includes("72.00%"));
}
async function testEntryForwardScoresStaySeparateFromLiveRecommendation() {
  let fail=false;
  const r=runtime(url=>url.includes("research-observations")&&fail?response({},503):entryResponse(url,true));
  r.window.TWStockV3.select(stock());await flush();
  const three=r.get("v3-entry-chart-3d"),five=r.get("v3-entry-chart-5d");
  assert.ok(three.textContent.includes("63.50%") && three.textContent.includes("995 元／股"));
  assert.ok(five.textContent.includes("42.50%") && !five.textContent.includes("63.50%"));
  assert.ok(three.textContent.includes("非目前有效掛單") && three.textContent.includes("尚未成熟或未結算"));
  assert.equal(r.get("v3-now-return").textContent,"—");
  assert.equal(r.get("v3-limit-price").textContent,"—");
  fail=true;await r.advance(61000);
  assert.ok(r.get("v3-entry-chart-status").textContent.includes("沿用較舊"));
}
async function testEntryInvalidScopeAndMalformedScoresFailClosed() {
  const r=runtime(url=>entryResponse(url,true,data=>{
    if (data.horizon===3) data.entry_research.scores[0].output.immediate_entry_scores.minute.raw_probability=9;
    else data.entry_research.scope="TPEX2330";
    return data;
  }));
  r.window.TWStockV3.select(stock());await flush();
  assert.ok(r.get("v3-entry-chart-3d").textContent.includes("暫不顯示預測分數"));
  assert.ok(!r.get("v3-entry-chart-3d").textContent.includes("995 元／股"));
  assert.ok(r.get("v3-entry-chart-5d").textContent.includes("無法驗證"));
  assert.ok(!r.get("v3-entry-chart-5d").textContent.includes("72.00%"));
  assert.equal(r.get("v3-now-return").textContent,"—");
}
async function testHistoricalCashResultsAreScopedAndNotCurrentRecommendations() {
  const r = runtime((url) => {
    if (!url.includes("/overview/2330/")) return null;
    const data = payload(stock());
    data.model_status.historical_cash_results = {
      "3d": { count: 168, positive_count: 85, since: "2026-01-02", until: "2026-10-19" },
    };
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  assert.ok(r.get("v3-cash-results").textContent.includes("50.60%"));
  assert.ok(r.get("v3-cash-results").textContent.includes("策略成交勝率尚未驗證"));
  assert.equal(r.get("v3-now-return").textContent, "—");
  r.window.TWStockV3.select(stock("2881")); await flush();
  assert.ok(!r.get("v3-cash-results").textContent.includes("50.60%"));
}
async function testPreopenPriceIsInMainFieldAndStaysClearlyExpiredOnTargetDay() {
  const r = runtime((url) => {
    if (!url.includes("/overview/2330/")) return null;
    const data = payload(stock());
    const limit = data.products.next_limit;
    limit.research_preview = { research_only: true, servable: false, target_date: "2026-11-20",
      price_session: "2026-11-19", reference_price: "2180", expires_at: "2026-11-20T07:00:30Z",
      rows: [{ horizon: 3, limit_status: "wait", context_status: "ready", estimated_net_return: -0.0142 },
        { horizon: 5, limit_status: "blocked_context", context_status: "blocked_calendar" }] };
    limit.research_reference_prices = { research_only: true, servable: false, rows: [
      { horizon: 3, exploratory_price: "2110", exit_date: "2026-11-24", fixed_discount_price: "2165", expected_net_per_signal_score: 0.003, price_kind: "exploratory" },
      { horizon: 5, exploratory_price: null, exit_date: null, fixed_discount_price: null },
    ] };
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  assert.equal(r.get("v3-limit-status").textContent, "等待驗證");
  assert.match(r.get("v3-limit-title").textContent, /11\/20.*週五.*開盤掛單研究/);
  assert.equal(r.get("v3-limit-price").textContent, "2,110 元／股（3 日研究）");
  assert.match(r.get("v3-limit-detail").textContent, /開盤進場估計淨報酬為 3 日 -1\.42%/);
  assert.ok(r.get("v3-limit-reference-prices").textContent.includes("每訊號估計淨報酬"));
  assert.ok(r.get("v3-limit-reference-prices").textContent.includes("含未成交"));
  assert.ok(r.get("v3-limit-reference-prices").textContent.includes("5 日｜無研究掛單價（持有期資料待確認）"));
  await r.advance(60_000);
  assert.equal(r.get("v3-limit-status").textContent, "盤前紀錄已到期 · 等待驗證");
  assert.equal(r.get("v3-limit-price").textContent, "2,110 元／股（3 日研究）");
}
async function testCalendarGateDoesNotAppearAsFinished() {
  for (const [status, message] of [["blocked_calendar", "交易日曆無法驗證"], ["closed_session", "今日非交易日"],
    ["interrupted_or_stale", "狀態久未更新"], ["completed_with_blocks", "已結束，部分等資料或授權"]]) {
    const r = runtime((url) => {
      if (!url.includes("/overview/2330/")) return null;
      const data = payload(stock());
      data.evening_cycle = { status, can_shutdown: false, updated_at: data.as_of, phases: [] };
      if (status === "interrupted_or_stale") data.evening_cycle.phases = [
        { name: "official_daily", state: "unconfirmed" }, { name: "prediction", state: "not_started" },
      ];
      if (status === "completed_with_blocks") data.evening_cycle.phases = [
        { name: "official_daily", state: "complete", reason: "official_daily_after_prediction_cutoff" },
      ];
      return response(data);
    });
    r.window.TWStockV3.select(stock()); await flush();
    assert.equal(r.get("v3-evening-cycle").hidden, false);
    assert.ok(r.get("v3-evening-summary").textContent.includes(message));
    assert.ok(!r.get("v3-evening-updated").textContent.includes("可關機"));
    if (status === "interrupted_or_stale") {
      assert.match(r.get("v3-evening-phases").textContent, /官方日 K · 執行狀態待確認/);
      assert.match(r.get("v3-evening-phases").textContent, /20:00 研究預測 · 尚未開始/);
    }
    if (status === "completed_with_blocks") assert.match(r.get("v3-evening-phases").textContent, /日 K 已入庫，20:00 後才可用/);
  }
}

(async () => {
  const tests = [testCalendarGateDoesNotAppearAsFinished, testRepeatedSelectionSharesReadAndNeverDisplaysFixturePredictions, testLateOldResponseAndClearCannotOverwriteNewStock,
    testMarketIsPartOfIdentityAndCacheKey, testFailureLabelsOnlyOwnOlderCacheAndDoesNotBorrowOtherStock,
    testRetryAfterIsSharedAcrossStockSwitchAndManualRefresh, testHttpDateRetryAfterBlocksManualAndAutomaticRefresh,
    testEvery429KeepsTheLongestBackoffAcrossConcurrentEndpoints, testHiddenPagePausesAndVisiblePageReadsExpiredStatus,
    testTimeoutAndWrongIdentityRemainUnverified, testSafeTextAndBoundedThirtyStockCache,
    testAutomaticPollDisplaysNewFixtureVersionWithoutReload, testObservationsSeparateReplayAndReuseWithoutExtraSelectionRequests,
    testLateObservationResponseNeverLeaksIntoAnotherStock, testVisibleProgressSeparatesNaturalMaturityAndKeepsRecommendationsDisabled,
    testChartDisplaysOnlySavedResearchValuesAndSeparateHorizons, testChartMissingAndPendingValuesAreNotZeroOrSettledReturns,
    testChartTrendDoesNotConnectAcrossVersionOrMissingObservation, testChartStaleCacheAndMalformedIdentityFailClosed, testMinuteProxyIsSeparateFromDailyAndClearsOnSwitch,
    testEntryHistoryWithoutAnyForwardScore, testEntryForwardScoresStaySeparateFromLiveRecommendation, testEntryInvalidScopeAndMalformedScoresFailClosed,
    testHistoricalCashResultsAreScopedAndNotCurrentRecommendations, testPreopenPriceIsInMainFieldAndStaysClearlyExpiredOnTargetDay];
  for (const test of tests) await test();
  console.log("V3 frontend status checks passed (" + tests.length + " suites)");
})().catch((error) => { console.error(error); process.exitCode = 1; });
