const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "..");
const appSource = fs.readFileSync(path.join(root, "market/static/market/js/app.js"), "utf8");

class Clock {
  // Keep the virtual clock aligned with the dated quote/history fixtures.
  constructor() { this.now = Date.parse("2026-11-19T04:20:00Z"); this.nextId = 0; this.timers = new Map(); }
  setTimeout(fn, delay = 0) {
    const id = ++this.nextId;
    this.timers.set(id, { id, fn, at: this.now + Math.max(0, Number(delay) || 0) });
    return id;
  }
  clearTimeout(id) { this.timers.delete(id); }
  async advance(ms) {
    const end = this.now + ms;
    for (let guard = 0; guard < 500; guard += 1) {
      const next = [...this.timers.values()].sort((a, b) => a.at - b.at || a.id - b.id)[0];
      if (!next || next.at > end) break;
      this.timers.delete(next.id);
      this.now = next.at;
      await next.fn();
      await flush();
    }
    this.now = end;
  }
}

async function flush() {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
}

class Element {
  constructor(tag = "div", id = "") {
    this.tagName = tag.toUpperCase(); this.id = id; this.children = []; this.parentNode = null;
    this.hidden = false; this.disabled = false; this.value = ""; this.dataset = {};
    this.attributes = new Map(); this.listeners = new Map(); this._text = ""; this.tabIndex = 0;
    this.width = 800; this.height = 265; this.className = "";
  }
  set textContent(value) { this.replaceChildren(); this._text = String(value); }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  get firstElementChild() { return this.children[0] || null; }
  get nextElementSibling() {
    if (!this.parentNode) return null;
    const list = this.parentNode.children, index = list.indexOf(this);
    return list[index + 1] || null;
  }
  get previousElementSibling() {
    if (!this.parentNode) return null;
    const list = this.parentNode.children, index = list.indexOf(this);
    return list[index - 1] || null;
  }
  append(...nodes) { nodes.forEach((node) => this.appendChild(node)); }
  appendChild(node) {
    if (node.parentNode) node.remove();
    node.parentNode = this; this.children.push(node); return node;
  }
  insertBefore(node, before) {
    if (node === before) return node;
    if (node.parentNode) node.remove();
    const index = before ? this.children.indexOf(before) : -1;
    node.parentNode = this;
    if (index < 0) this.children.push(node); else this.children.splice(index, 0, node);
    return node;
  }
  replaceChildren(...nodes) {
    this.children.forEach((child) => { child.parentNode = null; });
    this.children = []; this._text = "";
    nodes.forEach((node) => this.appendChild(node));
  }
  remove() {
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter((child) => child !== this);
    this.parentNode = null;
  }
  addEventListener(type, callback) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(callback);
  }
  async dispatch(type, event = {}) {
    const full = { target: this, key: "", pointerType: "mouse", clientX: 100, preventDefault() {}, ...event };
    for (const listener of this.listeners.get(type) || []) await listener(full);
  }
  async click() { if (!this.disabled) await this.dispatch("click"); }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.get(name) ?? null; }
  removeAttribute(name) { this.attributes.delete(name); }
  querySelectorAll(selector) {
    if (selector === '[role="option"]') return this.children.filter((child) => child.getAttribute("role") === "option");
    return [];
  }
  scrollIntoView() {}
  focus() { if (this.ownerDocument) this.ownerDocument.activeElement = this; }
  contains(node) { return this === node || this.children.some((child) => child.contains(node)); }
  getBoundingClientRect() { return { left: 0, top: 0, width: this.width, height: this.height }; }
  getContext() {
    const noop = () => {};
    return new Proxy({}, { get: (_target, key) => key === "setLineDash" ? noop : key === "measureText" ? (() => ({ width: 0 })) : noop, set: () => true });
  }
}

function response(status, payload, retryAfter = null) {
  return {
    ok: status >= 200 && status < 300, status,
    headers: { get(name) { return name === "Content-Type" ? "application/json" : name === "Retry-After" ? retryAfter : null; } },
    async json() { return payload; },
  };
}

const namesByCode = {"2330":"台積電","2409":"友達","2317":"鴻海","2603":"長榮","2618":"長榮航",
  "2881":"富邦金","2886":"兆豐金","6488":"環球晶","2303":"聯電","6770":"力積電","2454":"聯發科","3711":"日月光投控"};
async function choose(elements, symbol) {
  const picker = elements.get("stock-select");
  picker.value = symbol;
  await picker.dispatch("change");
  await flush();
}

function makeRuntime({ choices = ["2330","2409","2317","2886","6488"], ranked = [], rateLimitedNews = new Set(), rateLimitedEntry = new Set(), delayedRangeSymbols = new Set(), closedQuoteSymbols = new Set(), readonlyNewsSymbols = new Set() } = {}) {
  const clock = new Clock();
  const elements = new Map();
  const element = (id, tag = "div") => {
    if (!elements.has(id)) elements.set(id, new Element(tag, id));
    return elements.get(id);
  };
  const app = element("market-app", "main");
  app.dataset = { intradayMode: "fugle", defaultSymbol: "2330", defaultMarket: "TWSE" };
  const ids = [
    "quote-title", "quote-identity-label", "quote-price", "quote-change",
    "quote-market-state", "quote-status", "quote-details", "refresh-quote", "provider-label", "hot-list",
    "hot-list-status", "history-status", "history-source", "history-details", "chart-source", "history-chart",
    "chart-wrap", "chart-readout", "chart-unpin", "intraday-unavailable", "history-table-wrap", "history-table-body",
    "summary-open", "summary-high", "summary-low", "summary-close", "summary-volume", "market-daily-volume", "refresh-history",
    "overview-news-sentiment", "overview-news-reason", "news-overall-label", "news-overall-reason", "news-sync-status",
    "news-error-status", "news-source-status", "news-feed", "entry-title", "entry-explainer", "analysis-asof",
    "entry-preliminary", "entry-market-factor", "entry-institution-factor", "entry-news-factor", "entry-composite-validation", "entry-grade-track",
    "next-range-title", "next-range-value", "next-range-status", "next-range-backtest", "next-range-invalidation",
  ];
  ids.forEach((id) => element(id, id.includes("list") || id.includes("results") || id.includes("body") ? "ul" : "div"));
  ["極度不推薦", "不推薦", "普通", "推薦", "極度推薦"].forEach((label) => {
    const step = new Element("span"); step.textContent = label; element("entry-grade-track").append(step);
  });
  element("history-chart", "canvas");
  element("hot-list", "ol");
  const picker = element("stock-select", "select");
  picker.options = choices.map(value => ({value, dataset:{market:value === "6488" ? "TPEX" : "TWSE", name:namesByCode[value]}}));
  element("market-link", "a"); element("research-link", "a");
  element("refresh-quote", "button");
  element("refresh-history", "button");
  const sourceIndicator = element("provider-indicator", "span");
  Object.defineProperty(element("provider-label"), "previousElementSibling", { value: sourceIndicator, configurable: true });
  const tabs = ["overview", "market", "news", "holdings", "legacy"].map((name) => {
    const node = element(`tab-${name}`, "button"); node.dataset = { tab: name }; return node;
  });
  const panels = ["overview", "market", "news", "holdings", "legacy"].map((name) => {
    const node = element(`panel-${name}`, "section"); node.dataset = { panel: name }; node.hidden = name !== "overview"; return node;
  });
  const openTab = ["market", "news", "holdings"].map((name) => {
    const node = new Element("button"); node.dataset = { openTab: name }; return node;
  });
  const periods = ["intraday", "5d", "1m"].map((name) => {
    const node = new Element("button"); node.dataset = { period: name }; return node;
  });
  const chartModes = ["candle", "trend"].map((name) => {
    const node = new Element("button"); node.dataset = { chartMode: name }; return node;
  });
  const document = {
    hidden: false, activeElement: null, documentElement: new Element("html"),
    getElementById: element,
    createElement: (tag) => { const node = new Element(tag); node.ownerDocument = document; return node; },
    querySelectorAll(selector) {
      if (selector === "[data-tab]") return tabs;
      if (selector === "[data-panel]") return panels;
      if (selector === "[data-open-tab]") return openTab;
      if (selector === "[data-period]") return periods;
      if (selector === "[data-chart-mode]") return chartModes;
      return [];
    },
    addEventListener(type, callback) { this.listeners ??= new Map(); this.listeners.set(type, callback); },
    dispatchEvent(event) {
      const callback = this.listeners?.get(event.type);
      if (callback) callback.call(this, event);
      return true;
    },
  };
  for (const node of elements.values()) node.ownerDocument = document;
  const listeners = new Map();
  const window = {
    devicePixelRatio: 1, setTimeout: clock.setTimeout.bind(clock), clearTimeout: clock.clearTimeout.bind(clock),
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    addEventListener(type, callback) { listeners.set(type, callback); },
    scrollTo() {},
  };
  globalThis.__runtimeFetches = [];
  const delayedNews = new Map();
  const delayedEntry = new Map();
  const delayedRange = new Map();
  const quoteCalls = new Map();
  const historicalRows = (symbol) => symbol === "2330" ? [
    { trade_date: "2026-11-16", open: "2100.00", high: "2120.00", low: "2090.00", close: "2110.00", volume_shares: 12345000, source: "FugleHistoricalProvider" },
    { trade_date: "2026-11-17", open: "2110.00", high: "2160.00", low: "2100.00", close: "2150.00", volume_shares: 15234000, source: "FugleHistoricalProvider" },
  ] : [
    { trade_date: "2026-11-16", open: "27.00", high: "27.50", low: "26.80", close: "27.20", volume_shares: 1234500, source: "FugleHistoricalProvider" },
    { trade_date: "2026-11-17", open: "27.20", high: "28.00", low: "27.00", close: "27.60", volume_shares: 1523400, source: "FugleHistoricalProvider" },
  ];
  const quotePayload = (symbol, price) => ({
    symbol, price, trade_date: "2026-11-18", provider_date: "2026-11-18",
    last_trade_at: "2026-11-18T04:20:00Z", provider_asof: "2026-11-18T04:20:00Z",
    fetched_at: "2026-11-18T04:20:02Z", expires_at: new Date(clock.now + 60_000).toISOString(),
    source: "FugleRestProvider", data_mode: "realtime", status: "ok", refresh_status: "updated",
    market_state: "open", is_trial: false, is_close: false, is_delayed_close: false,
  });
  const newsPayload = (symbol, market = "TWSE") => {
    const tsmc = symbol === "2330";
    const names = { "2330": "台積電", "2317": "鴻海", "2603": "長榮", "2618": "長榮航", "2881": "富邦金" };
    const name = names[symbol] || "其他股票";
    const reason = tsmc
      ? "原文指出 NVIDIA 使用台積電 5／3 奈米及 CoWoS；沒有台積電訂單金額。"
      : symbol === "2317"
        ? "原文指出鴻海加深次世代 GPU 合作；未公布鴻海訂單或營收金額。"
        : symbol === "2603"
          ? "長榮評估理由：燃油成本影響海運營運，尚無公司訂單證據。"
          : symbol === "2618"
            ? "長榮航評估理由：燃油成本影響航空營運，尚無公司訂單證據。"
            : symbol === "2881"
              ? "富邦金評估理由：目前沒有可核實的本股供應鏈或政策關聯。"
        : "目前沒有可核實的本股供應鏈或政策關聯。";
    return {
      symbol, market, overall_sentiment: tsmc || symbol === "2317" ? "偏多" : "資料不足", overall_explanation: reason,
      evaluation: {
        news: { status: "ready", version: 1, calculation_count: 1, data_as_of: "2026-11-18T14:00:00+08:00", evaluated_at: "2026-11-18T14:01:00+08:00" },
        entry: { status: "unavailable", version: 1, calculation_count: 1, evaluated_at: "2026-11-18T14:01:00+08:00", result: { status: "暫不評級", reasons: ["缺分鐘K", "缺已驗證模型"] } },
      },
      latest_successful_sync_at: "2026-11-18T14:00:00+08:00",
      sources: [{ key: "nvidia", name: "NVIDIA 投資人關係新聞室", landing_url: "https://investor.nvidia.com/investor-resources/rss/default.aspx", last_success_at: "2026-11-18T14:00:00+08:00", last_inserted_count: 0 }],
      results: [{
        title: "NVIDIA Expands Commitments With Supply Chain Partners to Support AI Infrastructure Buildout",
        category: "supply_chain_ai", summary_zh: "NVIDIA公布AI供應鏈擴產及台積電、鴻海合作。",
        published_at: "2026-11-18T06:18:00+08:00", relation_status: tsmc || symbol === "2317" ? "relevant" : "insufficient",
        sentiment: tsmc || symbol === "2317" ? "偏多" : "與本股關聯不足", confidence: tsmc || symbol === "2317" ? "中" : "低",
        reason, sources: [{ key: "nvidia", name: "NVIDIA", title: "NVIDIA Expands Commitments With Supply Chain Partners to Support AI Infrastructure Buildout", url: "https://nvidianews.nvidia.com/news/nvidia-expands-commitments-with-supply-chain-partners-to-support-ai-infrastructure-buildout" }],
      }],
    };
  };
  const entryPayload = (symbol, market = "TWSE") => {
    const noData = symbol === "2330";
    const crossConflict = symbol === "2317";
    const names = { "2330": "台積電", "2603": "長榮", "2618": "長榮航", "2881": "富邦金", "6488": "環球晶" };
    const name = names[symbol] || "測試股票";
    return {
      symbol, market, instrument_name: name, poll_after_seconds: 20,
      evaluation: {
          status: noData ? "unavailable" : "ready", version: 1, calculation_count: 1,
        evaluated_at: "2026-11-18T14:01:00+08:00", data_as_of: "2026-11-18T13:31:00+08:00",
        change_reason: "completed_minute_candle",
          result: {
          rating: noData ? null : crossConflict ? "極度不推薦" : "普通", status: noData ? "暫不評級" : "已評級",
          preliminary_rating: noData ? null : "推薦", preliminary_last_session_rating: null,
          preliminary_status: noData ? "個股量價暫估不可用" : "個股量價暫估",
          confidence: "待驗證", confidence_reason: "樣本外樣本不足30筆。",
          rules_version: "minute-entry-v1", reasons: [noData ? "缺分鐘K" : name + "盤中評估理由"],
          main_risks: ["歷史樣本仍不足。"], continuation_risk: noData ? "無法判定" : "一般",
          market: { status: "missing", missing: ["IX0001 指數分鐘資料"] },
          institutions: { status: "partial", data_date: "2026-11-17", release_status: "today_after_close_pending", missing: ["今日正式法人資料待公布"] },
          news_signal: { status: "ready", direction: "neutral", reason: "近7日無可採用的短期個股新聞事件。" },
          composite: noData ? { rules_version: "entry-composite-v3", status: "資料不足", confidence: "待驗證", missing: ["IX0001 指數分鐘資料"] } : crossConflict ? {
            rules_version: "entry-composite-v3", status: "綜合級別未經樣本外驗證", confidence: "待驗證",
            rating: "極度不推薦", rating_code: 1, base_rating: "極度不推薦", base_rating_code: 1,
            adjustment_reason: "跨因子多空方向相反；不按同向因子加減級，啟用普通級上限。",
            cross_factor_conflict: true, news_conflict: false,
            risk_cap_effects: [{ name: "跨因子多空相反上限：普通", cap_code: 3, affected: false, from_code: 1, to_code: 1 }],
            missing: [],
          } : { rules_version: "entry-composite-v3", status: "綜合級別未經樣本外驗證", confidence: "待驗證", missing: [] },
          composite_backtest: { status: "未驗證", sample_count: 0, reason: "歷史新聞版本不足。" },
          missing: noData ? ["完整分鐘 OHLCV"] : [], data_as_of: "2026-11-18T13:31:00+08:00",
          backtest: { rules_version: "minute-entry-v1", signal_time: "10:30", training_count: 2, out_of_sample_count: 0,
            training_period: { from: "2026-11-10", to: "2026-11-12" }, out_of_sample_period: null,
            holding_assumption: "持有訊號後首根成交K起的 30 根有效分鐘K",
            levels: { "普通": { training: { count: 2 }, out_of_sample: { count: 0, mean_return: null, mean_max_adverse: null, worst_max_adverse: null } } } },
        },
      },
      sync: { status: noData ? "waiting" : "ok", row_count: noData ? 0 : 3300, volume_unit: "張（整股分鐘K）" },
    };
  };
  const holdingsPayload = (symbol, market = "TWSE") => {
    const names = { "2330": "台積電", "6488": "環球晶", "2882": "國泰金", "2886": "兆豐金" };
    return {
      symbol, exchange: market, instrument_name: names[symbol] || "測試股票",
      fundamental_sync: { status: "ok", last_success_at: "2026-11-19T08:00:00Z" },
      short_term: {
        status: "維持觀察", period: "未來 1–5 個交易日", rules_version: "holding-observation-v1",
        data_as_of: "2026-11-19", evaluated_at: "2026-11-19T08:01:00Z", source: "FugleHistoricalProvider",
        five_day_return_pct: "2.50", same_day_volume_ratio: "1.10", news: "偏多 1 件",
        institutional: "截至 2026-11-18 最近 5 日三大法人合計 +1000 股",
        reasons: [`${symbol} 近 5 個交易日資料`], risks: [], missing: [], invalidation: "跌破近 5 日支撐 90 元時重新評估",
      },
      long_term: {
        status: "資料待補齊", period: "未來 6–12 個月", target: "追蹤後續官方財報；不提供未驗證目標價",
        monthly_revenue: { period: "11510", revenue_thousand_twd: "100000", year_over_year_pct: "10.00", source_date: "2026-11-17" },
        profit: { accounting_type: "ci", periods: [{ period: "115Q3", net_income_thousand_twd: "1000", eps_twd: "1.00" }] },
        valuation: { date: "2026-11-18", pe: "20.00", pb: "2.00", dividend_yield_pct: "2.00" },
        dividend: { source_date: "2026-11-18", fiscal_year_roc: "114", cash_dividend_twd_per_share: "2.00" },
        source_urls: { monthly_revenue: "https://openapi.twse.com.tw/v1/opendata/t187ap05_L" },
        source_dates: { monthly_revenue: "2026-11-17" }, data_as_of: "2026-11-18", fetched_at: "2026-11-19T08:00:00Z",
        reasons: [`${symbol} 最近已公布營收與季度資料`], risks: ["財報期數不足"], missing: ["至少 4 季損益"],
        invalidation: "下一期官方報表公布後重新評估", evaluated_at: "2026-11-19T08:01:00Z",
      },
      dip_buy: {
        status: "尚未跌深", period: "每日收盤後評估", rules_version: "dip-observation-v1",
        drawdown_pct: "-5.00", lookback_sessions: 25, data_as_of: "2026-11-19", evaluated_at: "2026-11-19T08:01:00Z",
        reasons: [`${symbol} 回檔幅度未達規則門檻`], risks: ["回檔不代表便宜"], missing: [],
        invalidation: "收盤跌破前 5 日低點時撤回觀察",
      },
    };
  };
  const intradayPayload = (symbol, market = "TWSE") => {
    if (symbol === "2886") return {
      symbol, market, instrument_name: "兆豐金", status: "missing", trade_date: null, data_as_of: null,
      source: null, rows: [], message: "此股票沒有已保存的同日分鐘K。",
    };
    const base = "2026-11-19T05:00:00Z";
    return {
      symbol, market, instrument_name: symbol === "6488" ? "環球晶" : "台積電",
      status: "closed_session", trade_date: "2026-11-19", data_as_of: "2026-11-19T05:31:00Z",
      fetched_at: "2026-11-19T05:31:05Z", source: "FugleMinuteCandleProvider", volume_unit: "張（分鐘整股成交量）",
      rows: [
        { started_at: base, gap: false, open: "100.00", high: "100.10", low: "99.90", close: "100.00", volume_lots: 10 },
        { started_at: "2026-11-19T05:01:00Z", gap: false, open: "100.00", high: "100.30", low: "100.00", close: "100.20", volume_lots: 20 },
        { started_at: "2026-11-19T05:02:00Z", gap: true, open: null, high: null, low: null, close: null, volume_lots: null },
        { started_at: "2026-11-19T05:03:00Z", gap: false, open: "100.20", high: "100.50", low: "100.10", close: "100.40", volume_lots: 15 },
      ],
      message: "缺分鐘已標示為空隙，沒有補造K線。",
    };
  };
  const nextRangePayload = (symbol, market = "TWSE") => {
    const today = Object.fromEntries(new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(new Date(clock.now)).map((part) => [part.type, part.value]));
    return ({
    symbol, market, status: "ready", rules_version: "next-session-zone-v1", trial_status: "試用規則；信心待驗證",
    valid_for_date: `${today.year}-${today.month}-${today.day}`, basis_date: "2026-11-18", source: "FugleHistoricalProvider",
    data_fetched_at: "2026-11-19T01:30:00Z", calendar_sources: [{ name: `${market} 年度行事曆`, year: 2026 }],
    range: { lower: "99.00", upper: "100.00", atr14: "2.00", tick: "0.01", basis: "收盤減半個 ATR(14)。", cost_assumption: "明示手續費與稅額。" },
    invalidation: "開盤低於下緣取消。", backtest: {
      status: "研究中", sample_count: 80, training_period: { from: "2026-01-01", to: "2026-08-01" },
      out_of_sample_period: { from: "2026-08-02", to: "2026-11-18" },
      training: { count: 56 }, out_of_sample: { count: 24, touch_count: 10, touch_rate: "41.67",
        plausible_fill_count: 6, plausible_fill_rate: "25.00", after_cost_mean_return: "0.38",
        mean_max_adverse: "-1.20", worst_max_adverse: "-3.40" },
      reason: "固定規則，不調整樣本外結果。",
    },
  });
  };
  const fetch = async (url) => {
    globalThis.__runtimeFetches.push(url);
    if (url.startsWith("/api/v1/news/")) {
      const query = new URL(url, "http://localhost").searchParams;
      const symbol = query.get("symbol");
      if (rateLimitedNews.has(symbol)) return response(429, { error: { code: "RATE_LIMITED", message: "請稍後重試。" } }, "12");
      if (delayedNews.has(symbol)) return new Promise((resolve) => delayedNews.set(symbol, () => resolve(response(200, newsPayload(symbol, query.get("market"))))));
      const payload = newsPayload(symbol, query.get("market"));
      if (["2303","6770","2454","3711"].includes(symbol)) {
        payload.news_intelligence = {weights:{coverage:"uncalibrated", announcements:symbol === "2303" ? 0 : null}};
      }
      if (readonlyNewsSymbols.has(symbol)) {
        payload.readonly_acceptance = true;
        payload.evaluation.news.stale = true;
        payload.yahoo_sync_status = "queued";
      }
      return response(200, payload);
    }
    if (url.startsWith("/api/v1/intraday/analysis/")) {
      const symbol = url.split("/")[5], query = new URL(url, "http://localhost").searchParams;
      if (rateLimitedEntry.has(symbol)) return response(429, { error: { code: "RATE_LIMITED", message: "請稍後重試。" } }, "12");
      if (delayedEntry.has(symbol)) return new Promise((resolve) => delayedEntry.set(symbol, () => resolve(response(200, entryPayload(symbol, query.get("market"))))));
      return response(200, entryPayload(symbol, query.get("market")));
    }
    if (url.startsWith("/api/v1/intraday/next-range/")) {
      const symbol = url.split("/")[5], query = new URL(url, "http://localhost").searchParams;
      if (delayedRangeSymbols.has(symbol)) return new Promise((resolve) => delayedRange.set(symbol, () => resolve(response(200, nextRangePayload(symbol, query.get("market"))))));
      return response(200, nextRangePayload(symbol, query.get("market")));
    }
    if (url.startsWith("/api/v1/holdings/")) {
      const symbol = url.split("/")[4], query = new URL(url, "http://localhost").searchParams;
      return response(200, holdingsPayload(symbol, query.get("market")));
    }
    if (url.startsWith("/api/v1/intraday/candles/")) {
      const symbol = url.split("/")[5], query = new URL(url, "http://localhost").searchParams;
      return response(200, intradayPayload(symbol, query.get("market")));
    }
    if (url.startsWith("/api/v1/intraday/hot/?scope=selected&")) return response(200, {
      count: ranked.length, rank_date: "2026-11-17", source: "OpenDataProvider", refresh_status: "cached", results: ranked,
    });
    if (url.startsWith("/api/v1/history/")) {
      const symbol = url.split("/")[4], query = new URL(url, "http://localhost").searchParams, rows = historicalRows(symbol);
      return response(200, { symbol, market: query.get("market"), count: rows.length, start_date: rows[0].trade_date, end_date: rows.at(-1).trade_date,
        available_count: rows.length, available_start_date: rows[0].trade_date, available_end_date: rows.at(-1).trade_date,
        source: "FugleHistoricalProvider", data_mode: "historical", status: "ok", refresh_status: "cached", results: rows });
    }
    if (url.startsWith("/api/v1/intraday/quotes/")) {
      const symbol = url.split("/")[5], call = (quoteCalls.get(symbol) || 0) + 1;
      quoteCalls.set(symbol, call);
      if (symbol === "2409" && call === 2) return response(503, { error: { code: "UPSTREAM_TIMEOUT", message: "來源暫時無法連線。" } }, "5");
      const payload = quotePayload(symbol, symbol === "2330" ? "2175.00" : call >= 3 ? "27.75" : "27.60");
      if (closedQuoteSymbols.has(symbol)) { payload.market_state = "closed"; payload.is_close = true; }
      return response(200, payload);
    }
    return response(404, { error: { code: "NOT_FOUND", message: "Not found" } });
  };
  class ResizeObserver { observe() {} disconnect() {} }
  class TestDate extends Date {
    constructor(...args) { super(...(args.length ? args : [clock.now])); }
    static now() { return clock.now; }
  }
  class TestCustomEvent {
    constructor(type, options = {}) { this.type = String(type); this.detail = options.detail ?? null; }
  }
  const context = {
    document, window, location: new URL("http://localhost/"), history: {
      pushState(_a, _b, url) { context.location.href = new URL(url, context.location); },
      replaceState(_a, _b, url) { context.location.href = new URL(url, context.location); },
    },
    fetch, AbortController, ResizeObserver, Date: TestDate, CustomEvent: TestCustomEvent,
    getComputedStyle: () => ({ getPropertyValue(name) { return ({ "--up": "#ef888c", "--down": "#73c8a4", "--flat": "#b7b7b7" })[name] || ""; } }),
    console, Intl, Map, Set, BigInt, Math, Number, String, Array, URL, URLSearchParams, encodeURIComponent, Promise,
  };
  vm.runInNewContext(appSource, context, { filename: "market/static/market/js/app.js" });
  return { clock, elements, tabs, panels, periods, chartModes, quoteCalls, location:context.location, delayedNews, delayedEntry, delayedRange, fetches: globalThis.__runtimeFetches, listeners };
}

async function testQuoteHistoryAndSymbolSwitching() {
  const runtime = makeRuntime();
  const { clock, elements, fetches } = runtime;
  await flush();
  await clock.advance(0);
  await flush();
  assert.equal(elements.get("quote-title").textContent, "2330 台積電");
  assert.match(elements.get("quote-change").textContent, /較 2026-11-17 收盤 2,150/);
  assert.equal(elements.get("quote-price").textContent, "2,175");
  assert.equal(elements.get("history-source").textContent, "Fugle 歷史日線");
  assert.ok(elements.get("chart-wrap").hidden === false, "real daily OHLC data should render the chart");
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-17"));

  await choose(elements, "2409");
  await clock.advance(2_100);
  await flush();
  assert.equal(elements.get("quote-title").textContent, "2409 友達");
  assert.equal(elements.get("quote-price").textContent, "27.6");
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-17"));
  assert.ok(fetches.some((url) => url.startsWith("/api/v1/history/2409/")));
  assert.ok(fetches.some((url) => url.startsWith("/api/v1/intraday/quotes/2409/")));
  assert.ok(fetches.filter((url) => url.startsWith("/api/v1/")).every((url) =>
    new URL(url, "http://localhost").searchParams.get("client_build") === "p6-holdings-intraday-20261119-v2"),
  "every API request should bypass cached redirects from the former HTTPS redirect");
  assert.ok(!fetches.some((url) => url.includes("calculate")), "v1.1 must not send calculator requests");
}

async function testOnlyConfiguredSymbolsCanBeSelectedOrPolled() {
  const ranked = [
    {symbol:"0000", exchange:"TWSE", name:"not configured", volume_shares:101},
    {symbol:"2303", exchange:"TPEX", name:"wrong market", volume_shares:99},
    {symbol:"2303", exchange:"TWSE", name:"stale name", volume_shares:73},
    {symbol:"2303", exchange:"TWSE", name:"duplicate", volume_shares:67},
    {symbol:"2454", exchange:"TWSE", volume_shares:-1},
  ];
  const {elements, fetches, clock, location, listeners} = makeRuntime({
    choices:["2330","2303","6770","2454","3711"], ranked,
  });
  await flush(); await clock.advance(0);
  const picker = elements.get("stock-select"), list = elements.get("hot-list");
  assert.equal(picker.value, "2330");
  assert.equal(list.children.length, 1);
  assert.equal(list.firstElementChild.firstElementChild.getAttribute("aria-label"), "選擇 2303 聯電，成交量排行第 1");
  await list.firstElementChild.firstElementChild.click(); await flush();
  assert.equal(picker.value, "2303");
  assert.equal(elements.get("quote-title").textContent,"2303 聯電");
  assert.equal(location.search, "?symbol=2303&market=TWSE");
  assert.equal(elements.get("overview-news-sentiment").textContent, "新聞未納入預測");
  assert.match(elements.get("overview-news-reason").textContent, /已確認 0 件公告/);
  assert.match(elements.get("overview-news-evidence-reason").textContent, /權重尚未驗證/);
  await elements.get("tab-news").click();
  await choose(elements, "3711");
  assert.equal(location.hash,"#news");
  assert.match(elements.get("overview-news-reason").textContent, /尚無可確認的公告資料/);
  assert.equal(elements.get("research-link").search,"symbol=3711&market=TWSE");
  const count=fetches.length;
  await choose(elements, "0000");
  assert.equal(picker.value,"3711");
  assert.equal(fetches.length,count);
  location.search="?symbol=2303&market=TWSE"; listeners.get("popstate")(); await flush();
  assert.equal(picker.value,"2303");
  assert.equal(elements.get("quote-title").textContent, "2303 聯電");
  location.search="?symbol=3711&market=TPEX"; listeners.get("popstate")(); await flush();
  assert.equal(picker.value,"2330");
  assert.equal(location.search,"?symbol=2330&market=TWSE");
  assert.equal(elements.get("market-link").search,"symbol=2330&market=TWSE");
  await clock.advance(22000);
  assert.ok(!fetches.some(url => /0000|market=TPEX|instruments/.test(url)));
  const single=makeRuntime({choices:["2330"],ranked});
  await flush();
  assert.ok(single.elements.get("hot-list").textContent.includes("沒有可核實"));
  await choose(single.elements, "2303");
  assert.equal(single.elements.get("stock-select").value,"2330");
}

async function testNewsSentimentFollowsSelectedSymbol() {
  const runtime = makeRuntime();
  const { clock, elements, fetches } = runtime;
  await flush(); await clock.advance(0); await flush();
  assert.ok(!fetches.some((url) => /\/api\/v3\/|intraday\/analysis|intraday\/next-range/.test(url)));
  assert.ok(elements.get("news-overall-reason").textContent.includes("台積電 5／3 奈米"));
  assert.ok(elements.get("news-overall-reason").textContent.includes("新聞評估 v1 · 計算 1 次"));
  await elements.get("tab-market").click(); await flush();
  assert.equal(elements.get("entry-title").textContent, "暫不評級");
  assert.ok(elements.get("entry-preliminary").textContent.includes("個股量價暫估"));
  assert.ok(elements.get("entry-market-factor").textContent.includes("IX0001"));
  assert.ok(elements.get("entry-institution-factor").textContent.includes("今日盤後資料待公布"));
  assert.ok(elements.get("entry-composite-validation").textContent.includes("未驗證"));
  assert.equal(elements.get("entry-grade-track").getAttribute("aria-label"), "五級進場模型：暫不評級");
  assert.ok(elements.get("analysis-asof").textContent.includes("進場評估 v1 · 計算 1 次"));
  assert.ok(elements.get("news-feed").textContent.includes("新聞發布時間"));
  assert.ok(elements.get("news-feed").textContent.includes("閱讀原文"));

  await choose(elements, "2317");
  assert.equal(elements.get("quote-title").textContent, "2317 鴻海");
  assert.equal(elements.get("entry-grade-track").getAttribute("aria-label"), "綜合評級：極度不推薦");
  assert.equal(elements.get("entry-grade-track").children.find((step) => step.textContent === "極度不推薦").dataset.active, "true");
  assert.ok(elements.get("entry-explainer").textContent.includes("起評 1 級"));
  assert.ok(elements.get("entry-explainer").textContent.includes("最終 極度不推薦"));
  assert.ok(elements.get("entry-composite-validation").textContent.includes("跨因子多空相反上限：普通已檢查，未改變級別"));
  assert.ok(elements.get("overview-news-reason").textContent.includes("鴻海加深次世代 GPU 合作"));
  assert.ok(elements.get("news-feed").textContent.includes("未公布鴻海訂單或營收金額"));
}

async function testDelayedOldNewsResponseCannotOverwriteRapidSymbolSwitch() {
  const runtime = makeRuntime({choices:["2330","2603","2618","2881"]});
  const { clock, elements, delayedNews, delayedEntry } = runtime;
  await flush(); await clock.advance(0); await flush();
  await elements.get("tab-market").click(); await flush();
  delayedNews.set("2603", null);
  delayedEntry.set("2603", null);
  const select = symbol => choose(elements, symbol);
  await select("2603");
  assert.equal(elements.get("news-source-status").children.length,0);
  assert.equal(elements.get("overview-news-evidence-label").textContent,"新聞證據：待評估");
  assert.equal(typeof delayedNews.get("2603"), "function", "first selected symbol should have an intentionally delayed response");
  await select("2618");
  await select("2881");
  assert.equal(elements.get("quote-title").textContent, "2881 富邦金");
  assert.ok(elements.get("overview-news-reason").textContent.includes("富邦金評估理由"));
  assert.ok(elements.get("entry-explainer").textContent.includes("富邦金盤中評估理由"));
  delayedNews.get("2603")();
  delayedEntry.get("2603")();
  await flush();
  assert.equal(elements.get("quote-title").textContent, "2881 富邦金");
  assert.ok(elements.get("overview-news-reason").textContent.includes("富邦金評估理由"), "late Evergreen response must not replace the final Fubon selection");
  assert.ok(!elements.get("overview-news-reason").textContent.includes("長榮評估理由"));
  assert.ok(elements.get("entry-explainer").textContent.includes("富邦金盤中評估理由"), "late Evergreen entry response must not replace the final Fubon selection");
}

async function testOverTheCounterSelectionUpdatesMarketLabelAndNews() {
  const runtime = makeRuntime();
  const { clock, elements, fetches } = runtime;
  await flush(); await clock.advance(0); await flush();
  await choose(elements, "6488");
  assert.equal(elements.get("quote-title").textContent, "6488 環球晶");
  assert.equal(elements.get("quote-identity-label").textContent, "上櫃普通股 · TWD");
  assert.ok(fetches.some((url) => url.includes("/api/v1/news/?symbol=6488&market=TPEX")), "stock selection should fetch market-scoped news");
}

async function testLastGoodQuoteFailureAndRecovery() {
  const runtime = makeRuntime();
  const { clock, elements } = runtime;
  await flush(); await clock.advance(0); await flush();
  await choose(elements, "2409");
  await clock.advance(2_100); await flush();
  assert.equal(elements.get("quote-price").textContent, "27.6");

  await elements.get("refresh-quote").click();
  await clock.advance(5_100); await flush();
  assert.equal(elements.get("quote-price").textContent, "27.6", "failed update must retain the last successful price");
  assert.equal(elements.get("quote-status").dataset.tone, "error");
  assert.ok(elements.get("quote-status").textContent.includes("保留最近有效報價"));
  assert.equal(elements.get("quote-trace").hidden, false);
  assert.match(elements.get("quote-asof").textContent, /成交 .*12:20:00/);
  assert.doesNotMatch(elements.get("quote-market-state").textContent, /即時來源/);

  await elements.get("refresh-quote").click();
  await clock.advance(5_100); await flush();
  assert.equal(elements.get("quote-price").textContent, "27.75", "successful response should replace the retained quote");
  assert.equal(elements.get("quote-status").dataset.tone, "success");
}

async function testTabsPeriodsChartKeyboardAndMissingMinuteData() {
  const runtime = makeRuntime();
  const { clock, elements, tabs, panels, periods, chartModes } = runtime;
  await flush(); await clock.advance(0); await flush();
  await tabs[1].click();
  assert.equal(panels[0].hidden, true);
  assert.equal(panels[1].hidden, false);
  await tabs[2].click();
  await tabs[3].click();
  assert.equal(panels[3].hidden, false, "all four sections should be reachable");
  await tabs[1].dispatch("keydown", { key: "ArrowLeft" });
  assert.equal(panels[0].hidden, false, "tab keyboard navigation should return to overview");
  await periods[0].click();
  await flush();
  assert.equal(elements.get("intraday-unavailable").hidden, true, "saved completed minute bars should render");
  assert.equal(elements.get("chart-wrap").hidden, false, "the stored minute chart should be visible");
  assert.ok(elements.get("chart-source").textContent.includes("FugleMinuteCandleProvider"));
  assert.ok(elements.get("chart-readout").textContent.includes("13:03:00"));
  await elements.get("history-chart").dispatch("pointermove", { clientX: 471 });
  assert.ok(elements.get("chart-readout").textContent.includes("缺少已保存資料"), "missing minute must remain a visible gap");
  await periods[1].click();
  assert.equal(elements.get("intraday-unavailable").hidden, true);
  assert.equal(periods[1].getAttribute("aria-pressed"), "true");
  const chart = elements.get("history-chart");
  await chart.dispatch("pointermove", { clientX: 0 });
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-16"));
  await periods[2].click();
  assert.equal(periods[2].getAttribute("aria-pressed"), "true");
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-17"), "period changes should return to the latest candle");
  await chartModes[0].click();
  assert.equal(chartModes[0].getAttribute("aria-pressed"), "true");
  await chart.dispatch("pointermove", { clientX: 0 });
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-16"), "hover should show the nearest real daily candle");
  await chart.dispatch("click", { clientX: 0 });
  assert.ok(elements.get("chart-readout").textContent.includes("已鎖定"), "click should lock the selected candle");
  await chart.dispatch("click", { clientX: 0 });
  assert.ok(!elements.get("chart-readout").textContent.includes("已鎖定"), "clicking the selected candle again should unlock it");
  await chart.dispatch("keydown", { key: "ArrowLeft" });
  assert.ok(elements.get("chart-readout").textContent.includes("已鎖定"));
  await chart.dispatch("keydown", { key: " " });
  assert.ok(!elements.get("chart-readout").textContent.includes("已鎖定"), "Space should toggle the point lock");
  await chart.dispatch("keydown", { key: " " });
  assert.ok(elements.get("chart-readout").textContent.includes("已鎖定"));
  await chart.dispatch("keydown", { key: "Escape" });
  assert.ok(!elements.get("chart-readout").textContent.includes("已鎖定"));
  assert.ok(elements.get("chart-readout").textContent.includes("2026-11-17"));
  assert.ok(elements.get("chart-readout").textContent.includes("開 "));

  await choose(elements, "2886");
  await periods[0].click(); await flush();
  assert.equal(elements.get("intraday-unavailable").hidden, false, "stocks without saved minute bars must show a clear missing-data state");
  assert.ok(elements.get("intraday-empty-message").textContent.includes("沒有已保存"));
}

async function testHoldingsSummaryFollowsMarketAndSymbol() {
  const runtime = makeRuntime();
  const { clock, elements } = runtime;
  await flush(); await clock.advance(0); await flush();
  assert.ok(elements.get("holding-short-summary").textContent.includes("2330"));
  assert.ok(elements.get("holding-long-summary").textContent.includes("2330"));
  assert.equal(elements.get("holding-short-title").textContent, "維持觀察");
  assert.equal(elements.get("holding-long-sources").children.length, 1, "official source should be clickable");
  await choose(elements, "6488");
  assert.ok(elements.get("holding-short-summary").textContent.includes("6488"));
  assert.ok(elements.get("holding-long-summary").textContent.includes("TPEX"));
  await choose(elements, "2330");
  assert.ok(elements.get("holding-long-summary").textContent.includes("2330"), "switching back reads the matching instrument snapshot");
}

async function testRateLimitsAreExplainedAndNotMisreportedAsDatabaseFailures() {
  const runtime = makeRuntime({ rateLimitedNews: new Set(["2330"]), rateLimitedEntry: new Set(["2330"]) });
  const { clock, elements } = runtime;
  await flush(); await clock.advance(0); await flush();
  await elements.get("tab-market").click(); await flush();
  assert.ok(elements.get("news-overall-reason").textContent.includes("頻率限制"));
  assert.ok(!elements.get("news-overall-reason").textContent.includes("資料庫讀取失敗"));
  assert.ok(elements.get("entry-explainer").textContent.includes("頻率限制"));
  assert.ok(!elements.get("entry-explainer").textContent.includes("資料庫讀取失敗"));
}

async function testNextSessionRangeShowsDateAssumptionsAndSwitchesWithStock() {
  const runtime = makeRuntime();
  const { clock, elements } = runtime;
  await flush(); await clock.advance(0); await flush();
  await elements.get("tab-legacy").click(); await flush();
  assert.equal(elements.get("next-range-value").textContent, "99 – 100 元");
  assert.equal(elements.get("next-range-title").textContent, "本日買入區間");
  assert.ok(elements.get("next-range-status").textContent.includes("2026-11-19"));
  assert.ok(elements.get("next-range-backtest").textContent.includes("觸及 10/24"));
  assert.ok(elements.get("next-range-backtest").textContent.includes("合理成交 6/24"));
  assert.ok(elements.get("next-range-backtest").textContent.includes("最大不利幅度"));
  await choose(elements, "6488");
  assert.ok(elements.get("next-range-status").textContent.includes("TPEX"));
}

async function testDelayedOldRangeCannotOverwriteNewSelectedStock() {
  const runtime = makeRuntime({ delayedRangeSymbols: new Set(["2330"]) });
  const { clock, elements, delayedRange } = runtime;
  await flush(); await clock.advance(0); await flush();
  await elements.get("tab-legacy").click(); await flush();
  await choose(elements, "6488");
  assert.ok(elements.get("next-range-status").textContent.includes("TPEX"));
  delayedRange.get("2330")(); await flush();
  assert.ok(elements.get("next-range-status").textContent.includes("TPEX"));
  assert.equal(elements.get("next-range-value").textContent, "99 – 100 元");
}

async function testNoCalculatorRoutesInMarkupOrFrontend() {
  const html = fs.readFileSync(path.join(root, "market/templates/market/home.html"), "utf8");
  const urls = fs.readFileSync(path.join(root, "market/urls.py"), "utf8");
  assert.doesNotMatch(html, /calculator-form|calculator-card|交易成本試算/);
  assert.doesNotMatch(urls, /calculate|csrf/);
  assert.doesNotMatch(appSource, /api\/v1\/calculate|calculator-form/);
}

// Execute the actual V4 controller, without any network, registry or model files.
async function forecastRuntime(overview, fixture) {
  const source = fs.readFileSync(path.join(root, "market/static/market/js/probabilistic.js"), "utf8");
  const now = Date.parse("2026-12-14T10:32:00+08:00");
  class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : [now])); }
    static now() { return now; }
  }
  class Control extends Element {
    constructor() {
      super(); this.nodes = new Map();
      this.classList = { add() {}, remove() {}, toggle() {} };
      this.style = { setProperty() {} };
    }
    querySelector(selector) {
      if (!this.nodes.has(selector)) this.nodes.set(selector, new Control());
      return this.nodes.get(selector);
    }
    get options() { return this.children; }
  }
  const board = new Control(), get = s => board.querySelector(s);
  board.dataset = { symbol: "2330", market: "TWSE" };
  const absent = overview ? ["[data-prob-api]", "[data-prob-quality-slot]"] :
    ["[data-intraday-history]", "[data-opening-version]"];
  for (const selector of absent) board.nodes.set(selector, null);
  if (overview) {
    get("[data-open-direction]").append(new Control(), new Control(), new Control());
    get("[data-opening-version]").value = "evening";
    const rail = get("[data-open-rail]");
    const buttons = ["estimate", "reference", "actual"].map((marker) => {
      const button = new Control();
      button.dataset.openMarker = marker;
      button.querySelector("span").textContent = marker;
      return button;
    });
    rail.querySelectorAll = s => s === "button" ? buttons : [];
    board.querySelectorAll = s => s === "[data-open-marker]" ? buttons :
      s === "[data-prob]" ? [...board.nodes].filter(([selector])=>selector.startsWith("[data-prob=")).map(([,node])=>node) : [];
  } else get("[data-prob-quality-slot]").value = "10:30";
  const calls = [];
  const handlers=new Map();
  const active={value:"2330",dataset:{market:"TWSE"}};
  const document = {querySelector: () => board, createElement: () => new Control(),
    getElementById: () => ({selectedOptions:[active]}),
    addEventListener(type,handler) { handlers.set(type,handler); }, dispatchEvent() {}};
  const window = {matchMedia: () => ({matches:true}), setInterval() {}};
  const fetch = async url => {
    calls.push(url);
    if (typeof fixture === "function") return fixture({...board.dataset});
    return response(200, {...board.dataset, ...fixture});
  };
  class Option extends Control {
    constructor(text, value) { super(); this.value = value; this.textContent = text; }
  }
  vm.runInNewContext(source, { document, window, fetch, Option, Intl, AbortController, URLSearchParams,
    CustomEvent: class {}, Date: FixedDate });
  await new Promise(resolve => setImmediate(resolve));
  assert.doesNotMatch(get("[data-prob-status]").textContent, /讀取失敗|讀取預測紀錄/);
  const dispatch = (symbol,market="TWSE") => handlers.get("core:instrument")({detail:{symbol,market}});
  return {get, calls, dispatch, select:(symbol,market="TWSE") => {
    active.value=symbol;
    active.dataset.market=market;
    dispatch(symbol,market);
  }};
}

async function testRapidForecastSwitchCannotLeakAcrossSymbols() {
  const opening={forecast:{predicted_open:100,returns:{"3":{win_probability:.75, mean:.01}}}};
  let late;
  const {get,select,dispatch,calls}=await forecastRuntime(true, stock => {
    const data={...stock, status:"available", forecasts:{opening:{...stock,...opening}}};
    if (stock.symbol==="2303") return new Promise(resolve=>{late=()=>resolve(response(200,data));});
    if (stock.symbol==="2454") return response(200,{...stock,status:"model_unavailable",forecasts:{}});
    if (stock.symbol==="3711") data.forecasts.opening.symbol="2330";
    return response(200,data);
  });
  const read=()=>get('[data-prob="opening-3-win"]').textContent;
  assert.equal(read(),"75.0%");
  dispatch("9999"); dispatch("2330","TPEX"); await flush();
  assert.equal(calls.length,1);
  select("2303");
  assert.equal(read(),"—");
  select("2454"); await flush();
  assert.equal(read(),"—");
  assert.equal(get("[data-prob-status]").textContent,"此股票尚無模型");
  late(); await flush();
  assert.equal(read(),"—");
  assert.equal(get("[data-prob-status]").textContent,"此股票尚無模型");
  select("3711"); await flush();
  assert.equal(read(),"—");
  assert.match(get("[data-prob-status]").textContent,/讀取失敗/);
  select("2330"); await flush();
  assert.equal(read(),"75.0%");
}

async function testProspectiveCountsAndSelectedSlotAreNotInterchangeable() {
  const {get, calls} = await forecastRuntime(false, {status: "available", historical_validation: {cohort: 9},
    prospective_counts: {settled: 2, no_assumed_entry: 1}});
  const slot = get("[data-prob-quality-slot]");
  for (const value of ["09:05", "10:30", "12:00", "13:00"]) {
    slot.value = value; await slot.dispatch("change");
    const url = get("[data-prob-api]").href;
    assert.equal(url, calls.at(-1));
    assert.equal(new URL(url, "http://test").searchParams.get("intraday_slot"), value);
    assert.match(get("[data-prob-evidence]").textContent, /全版本、全時點累計.*皆已結算 2 筆.*未假設進場 1 筆.*待結算 — 筆/);
  }
  const empty = await forecastRuntime(false, {status:"model_unavailable", npa_research:{forecasts:0}});
  assert.match(empty.get("[data-npa-study]").querySelector("[data-npa-status]").textContent, /已記錄 0 筆.*—／— 筆.*尚無可用的 CORE 模型/);
}

async function testForecastLabelsDistinguishPreviewOldResearchAndTerminalResults() {
  const row = {target_session:"2026-12-14", data_cutoff:"2026-12-14T10:30:00+08:00", forecast:{}};
  const {get} = await forecastRuntime(true, {status:"forecast_not_generated",
    forecasts:{intraday:{...row, track:"current_preview", publication_mode:"manual_intraday_current"}},
    preopen_research:{status:"available", record:{...row, target_session:"2026-12-11"}}});
  const intraday = '[data-prob-label="intraday"]';
  assert.match(get("[data-prob-status]").textContent, /尚待首筆排程預測/);
  assert.match(get(intraday).textContent, /盤中試算/);
  assert.doesNotMatch(get(intraday).textContent, /前瞻/);
  const version = get("[data-opening-version]");
  version.value = "preopen"; await version.dispatch("change");
  assert.match(get('[data-prob-label="opening"]').textContent, /2026-12-11.*舊紀錄.*08:45/);
  for (const [state, expected] of [["no_assumed_entry","未穿價，未假設進場"], ["price_only_settled","僅價格已結算"],
    ["settled","已結算"], ["partial","部分已結算"], ["pending","前瞻驗證中"]]) {
    const result = await forecastRuntime(true, {status:"available", forecasts:{intraday:{...row, settlement_status:state}}});
    assert.ok(result.get(intraday).textContent.endsWith(" ／ " + expected));
  }
}


async function testOpeningSummaryOnlySurfacesActionableStates() {
  const forecast={predicted_open:2010,reference:2010,opening_price_quantiles:{p10:1978.47,p90:2049.80},
    reference_conditional_on_known_actions:true,reference_action_coverage:"missing"};
  const row={target_session:"2026-12-14",forecast,settlement_status:"pending"};
  const label='[data-prob-label="opening"]';
  const field='[data-prob="openingEvidence"]';
  const getFor=async opening=>(await forecastRuntime(true,{status:"available",forecasts:{opening}})).get;
  const clean=await getFor(row);
  assert.equal(clean(label).textContent,"2026-12-14");
  assert.equal(clean(label).dataset.tone,"");
  assert.match(clean(field).textContent,/前瞻驗證中.*公司行動資料未確認/);
  assert.equal(clean('[data-prob="range"]').textContent,"1,978.47–2,049.8 元");
  const old=await getFor({...row,target_session:"2026-12-11"});
  assert.match(old(label).textContent,/2026-12-11 · 舊紀錄/);
  assert.equal(old(label).dataset.tone,"warning");
  const noRange=await getFor({...row,forecast:{predicted_open:2010}});
  assert.match(noRange(label).textContent,/區間資料不足/);
  const blocked=await getFor({...row,forecast:null,blocked_reason:"SOURCE_DETAIL"});
  assert.match(blocked(label).textContent,/資料不足/);
  assert.doesNotMatch(blocked(label).textContent,/SOURCE_DETAIL/);
  assert.match(blocked(field).textContent,/SOURCE_DETAIL/);
  const absent=await getFor(null);
  assert.equal(absent(label).textContent,"尚無開盤預測");
  assert.equal(absent(field).hidden,true);
}

async function testOpeningReturnsComparePeriodsAndClearMissingValues() {
  const forecast = {predicted_open:2010, opening_price_quantiles:{p10:1978,p90:2049},
    opening_direction:{up:.494,flat:.099,down:.407}, returns:{
      "3":{win_probability:.41346, mean:-.004648, quantiles:{p10:-.0379}, samples:832},
      "5":{win_probability:.46497, mean:-.001115, quantiles:{p10:-.0445}, samples:828}}};
  const opening={target_session:"2026-12-14",forecast};
  const trial={...forecast,returns:{"3":{win_probability:0,mean:0},"5":{win_probability:null,mean:null}}};
  const {get}=await forecastRuntime(true,{status:"available",forecasts:{opening},
    preopen_research:{status:"available",record:{...opening,forecast:trial}}});
  const read=(period,key)=>get('[data-prob="opening-' + period + '-' + key + '"]').textContent;
  assert.deepEqual([read(3,"win"),read(3,"net"),read(5,"win"),read(5,"net")],
    ["41.3%","-0.46%","46.5%","-0.11%"]);
  assert.deepEqual([read(3,"tail"),read(5,"tail"),read(3,"samples"),read(5,"samples")],
    ["-3.79%","-4.45%","832","828"]);
  const version=get("[data-opening-version]");
  version.value="preopen"; await version.dispatch("change");
  assert.deepEqual([read(3,"win"),read(3,"net"),read(5,"win"),read(5,"net"),read(3,"tail")],
    ["0.0%","0.00%","—","—","—"]);
  version.value="evening"; await version.dispatch("change");
  assert.equal(read(5,"win"),"46.5%");
  for (const row of [null,{...opening,blocked_reason:"not available"},{...opening,forecast:{...forecast,returns:null}}]) {
    const empty=await forecastRuntime(true,{status:"available",forecasts:{opening:row}});
    for (const metric of ["3-win","3-net","5-win","5-net"]) {
      assert.equal(empty.get('[data-prob="opening-' + metric + '"]').textContent,"—");
    }
  }
}

async function testOpeningRailAndStudyNeverLeakAcrossVersions() {
  const forecast = {predicted_open:101, reference:101, opening_price_quantiles:{p10:98,p90:104}};
  const opening = {target_session:"2026-12-14", generated_at:"2026-12-11T20:00:04+08:00",
    data_cutoff:"2026-12-11T20:00:00+08:00", forecast, settlements:{opening:{actual_open:101}}};
  const comparison = {forecast:{predicted_open:102,reference:101}, target_session:opening.target_session,
    research_only:true, servable:false};
  const fixture = {status:"available", forecasts:{opening}, opening_context:{comparison},
    preopen_research:{status:"available", record:{target_session:"2026-12-11",forecast}}};
  const {get} = await forecastRuntime(true, fixture);
  assert.equal(get('[data-prob="open"]').textContent, "101");
  assert.equal(get('[data-prob="researchOpen"]').textContent, "102");
  assert.match(get('[data-prob="researchTitle"]').textContent, /研究/);
  assert.match(get('[data-prob="researchNote"]').textContent, /尚無比較資料/);
  assert.doesNotMatch(get('[data-prob="comparisonMethod"]').textContent, /undefined|Invalid Date/);
  assert.match(get('[data-prob="openingGenerated"]').textContent, /20:00:04/);
  assert.equal(get('[data-prob-label="opening"]').textContent, "2026-12-14");
  assert.doesNotMatch(get('[data-prob-label="opening"]').textContent, /發布/);
  assert.match(get('[data-prob="openingCutoff"]').textContent, /20:00:00/);
  const rail = get("[data-open-rail]");
  const markers = rail.querySelectorAll("button");
  for (const marker of markers) {
    assert.equal(marker.hidden, false);
    assert.equal(marker.querySelector("strong").textContent, "101");
    await marker.dispatch("focus");
    assert.equal(rail.dataset.selected, marker.dataset.openMarker);
    assert.equal(get("[data-open-marker-readout]").textContent, marker.getAttribute("aria-label"));
  }
  const version = get("[data-opening-version]");
  version.value = "preopen"; await version.dispatch("change");
  assert.equal(markers[2].hidden, true);
  assert.equal(markers[2].getAttribute("aria-label"), null);
  assert.equal(rail.dataset.selected, undefined);
  assert.equal(get("[data-opening-comparison]").hidden, true);
  assert.equal(get('[data-prob="researchOpen"]').textContent, "—");
  assert.equal(get('[data-prob="openingGenerated"]').textContent, "—");
  assert.equal(get('[data-prob-label="opening"]').dataset.tone, "warning");
  assert.match(get('[data-prob-label="opening"]').textContent, /08:45 研究版/);
  version.value = "evening"; await version.dispatch("change");
  assert.equal(markers[2].hidden, false);
  assert.equal(get("[data-opening-comparison]").hidden, false);
  assert.equal(get('[data-prob-label="opening"]').dataset.tone, "");
  for (const mismatch of [{target_session:"2026-12-15"}, {servable:true}, {research_only:false}]) {
    const other = await forecastRuntime(true, {...fixture, opening_context:{comparison:{...comparison,...mismatch}}});
    assert.equal(other.get("[data-opening-comparison]").hidden, true);
    assert.equal(other.get('[data-prob="open"]').textContent, "101");
  }
}


(async () => {
  const closedRuntime = makeRuntime({ closedQuoteSymbols: new Set(["2330"]) });
  await flush(); await closedRuntime.clock.advance(0); await flush();
  assert.ok(closedRuntime.elements.get("provider-label").textContent.includes("已收盤"));
  assert.ok(!closedRuntime.elements.get("provider-label").textContent.includes("即時更新中"));
  const readonlyRuntime = makeRuntime({ readonlyNewsSymbols: new Set(["2330"]) });
  await flush(); await readonlyRuntime.clock.advance(0); await flush();
  assert.ok(readonlyRuntime.elements.get("overview-news-reason").textContent.includes("未啟動背景重算"));
  assert.ok(!readonlyRuntime.elements.get("news-sync-status").textContent.includes("背景更新中"));
  await testQuoteHistoryAndSymbolSwitching();
  await testNewsSentimentFollowsSelectedSymbol();
  await testDelayedOldNewsResponseCannotOverwriteRapidSymbolSwitch();
  await testOverTheCounterSelectionUpdatesMarketLabelAndNews();
  await testLastGoodQuoteFailureAndRecovery();
  await testTabsPeriodsChartKeyboardAndMissingMinuteData();
  await testHoldingsSummaryFollowsMarketAndSymbol();
  await testRateLimitsAreExplainedAndNotMisreportedAsDatabaseFailures();
  await testNextSessionRangeShowsDateAssumptionsAndSwitchesWithStock();
  await testDelayedOldRangeCannotOverwriteNewSelectedStock();
  await testNoCalculatorRoutesInMarkupOrFrontend();
  await testProspectiveCountsAndSelectedSlotAreNotInterchangeable();
  await testForecastLabelsDistinguishPreviewOldResearchAndTerminalResults();
  await testOpeningRailAndStudyNeverLeakAcrossVersions();
  await testOpeningSummaryOnlySurfacesActionableStates();
  await testOpeningReturnsComparePeriodsAndClearMissingValues();
  await testOnlyConfiguredSymbolsCanBeSelectedOrPolled();
  await testRapidForecastSwitchCannotLeakAcrossSymbols();
  process.stdout.write("frontend market regression checks passed (19 suites)\n");
})().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
});
