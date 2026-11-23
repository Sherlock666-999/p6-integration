const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../market/static/market/js/v3-status.js"), "utf8");

class Node {
  constructor() { this.children = []; this._text = ""; this.disabled = false; this.attributes = {}; this.events = {}; }
  set textContent(value) { this.children = []; this._text = String(value); }
  get textContent() { return this._text + this.children.map((item) => item.textContent).join(""); }
  replaceChildren() { this.children = []; this._text = ""; }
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
  const document = { hidden: false, getElementById: get, createElement: () => new Node(), addEventListener: (name, callback) => events.set(name, callback) };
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
    if (!url.includes("research-observations")) return null;
    const horizon = Number(new URL(url, "http://test").searchParams.get("horizon").slice(0, -1));
    const data = observations(horizon);
    data.prospective = horizon === 3
      ? [{ result_status: "pending_maturity_or_evidence" }, { result_status: "settled_research" }]
      : [{ result_status: "blocked_data" }];
    return response(data);
  });
  r.window.TWStockV3.select(stock()); await flush();
  assert.equal(r.get("v3-progress-3d").textContent, "觀測2筆 · 結算1筆");
  assert.equal(r.get("v3-progress-5d").textContent, "觀測1筆 · 結算0筆");
  assert.ok(r.get("v3-observations").textContent.includes("排程觸發方式未驗證"));
  assert.ok(!r.get("v3-observations").textContent.includes("自然事前觀測"));
  assert.ok(r.get("v3-research-progress-note").textContent.includes("預檢通過也不代表正式買進勝率"));
  assert.equal(r.get("v3-now-return").textContent, "—");
  assert.equal(r.get("v3-limit-price").textContent, "—");
  r.window.TWStockV3.clear();
  assert.equal(r.get("v3-research-progress").hidden, true);
}
(async () => {
  for (const test of [testRepeatedSelectionSharesReadAndNeverDisplaysFixturePredictions, testLateOldResponseAndClearCannotOverwriteNewStock,
    testMarketIsPartOfIdentityAndCacheKey, testFailureLabelsOnlyOwnOlderCacheAndDoesNotBorrowOtherStock,
    testRetryAfterIsSharedAcrossStockSwitchAndManualRefresh, testHiddenPagePausesAndVisiblePageReadsExpiredStatus,
    testTimeoutAndWrongIdentityRemainUnverified, testSafeTextAndBoundedThirtyStockCache,
    testAutomaticPollDisplaysNewFixtureVersionWithoutReload, testObservationsSeparateReplayAndReuseWithoutExtraSelectionRequests,
    testLateObservationResponseNeverLeaksIntoAnotherStock, testVisibleProgressSeparatesNaturalMaturityAndKeepsRecommendationsDisabled]) await test();
  console.log("V3 frontend status checks passed (12 suites)");
})().catch((error) => { console.error(error); process.exitCode = 1; });
