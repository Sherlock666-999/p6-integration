(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const app = $("market-app");
  const researchLink = $("research-link");
  if (location.hash === "#research" && researchLink) {
    location.replace(researchLink.href);
    return;
  }
  const mode = app.dataset.intradayMode;
  const realtimeEnabled = mode === "fugle" || mode === "fixture";
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const api = {
    search: "/api/v1/instruments/",
    quote: (symbol) => `/api/v1/quotes/${encodeURIComponent(symbol)}/`,
    realtime: (symbol) => `/api/v1/intraday/quotes/${encodeURIComponent(symbol)}/`,
    hot: "/api/v1/intraday/hot/",
    history: (symbol, market) => `/api/v1/history/${encodeURIComponent(symbol)}/?limit=60&market=${encodeURIComponent(market || "")}`,
    intradayCandles: (symbol, market) => `/api/v1/intraday/candles/${encodeURIComponent(symbol)}/?market=${encodeURIComponent(market || "")}`,
    holdings: (symbol, market) => `/api/v1/holdings/${encodeURIComponent(symbol)}/?market=${encodeURIComponent(market || "")}`,
    nextRange: (symbol, market) => `/api/v1/intraday/next-range/${encodeURIComponent(symbol)}/?market=${encodeURIComponent(market || "")}`,
    news: (symbol, market) => `/api/v1/news/?symbol=${encodeURIComponent(symbol)}&market=${encodeURIComponent(market || "")}&limit=30`,
    entry: (symbol, market) => `/api/v1/intraday/analysis/${encodeURIComponent(symbol)}/?market=${encodeURIComponent(market || "")}`,
  };
  const API_CLIENT_BUILD = "p6-holdings-intraday-20261119-v2";
  const ui = {
    search: $("stock-search"), results: $("search-results"), searchStatus: $("search-status"),
    quoteTitle: $("quote-title"), quoteIdentityLabel: $("quote-identity-label"),
    quotePrice: $("quote-price"), quoteChange: $("quote-change"), quoteState: $("quote-market-state"),
    quoteStatus: $("quote-status"), quoteDetails: $("quote-details"), refreshQuote: $("refresh-quote"),
    providerLabel: $("provider-label"), hot: $("hot-list"), hotStatus: $("hot-list-status"),
    historyStatus: $("history-status"), historySource: $("history-source"), historyDetails: $("history-details"),
    chartSource: $("chart-source"), chart: $("history-chart"), chartWrap: $("chart-wrap"),
    chartReadout: $("chart-readout"), chartUnpin: $("chart-unpin"), intradayUnavailable: $("intraday-unavailable"),
    intradayEmptyTitle: $("intraday-empty-title"), intradayEmptyMessage: $("intraday-empty-message"),
    historyTable: $("history-table-wrap"), historyBody: $("history-table-body"),
    newsOverviewSentiment: $("overview-news-sentiment"), newsOverviewReason: $("overview-news-reason"),
    newsOverviewEvidenceLabel: $("overview-news-evidence-label"), newsOverviewEvidenceReason: $("overview-news-evidence-reason"),
    newsOverallLabel: $("news-overall-label"), newsOverallReason: $("news-overall-reason"),
    newsEvidenceLabel: $("news-evidence-label"), newsEvidenceReason: $("news-evidence-reason"),
    newsSyncStatus: $("news-sync-status"), newsErrorStatus: $("news-error-status"),
    newsSourceStatus: $("news-source-status"), newsFeed: $("news-feed"),
    entryTitle: $("entry-title"), entryExplainer: $("entry-explainer"),
    entryPreliminary: $("entry-preliminary"), entryMarketFactor: $("entry-market-factor"),
    entryInstitutionFactor: $("entry-institution-factor"), entryNewsFactor: $("entry-news-factor"),
    entryCompositeValidation: $("entry-composite-validation"),
    entryConfidenceLabel: $("entry-confidence-label"), entryConfidenceReason: $("entry-confidence-reason"),
    entryRisk: $("entry-risk"), entryValidationSummary: $("entry-validation-summary"),
    entryGradeTrack: $("entry-grade-track"),
    nextRangeValue: $("next-range-value"), nextRangeStatus: $("next-range-status"),
    nextRangeBacktest: $("next-range-backtest"), nextRangeInvalidation: $("next-range-invalidation"),
    nextRangeTitle: $("next-range-title"),
    entryModelStatusTitle: $("entry-model-status-title"), entryModelStatusText: $("entry-model-status-text"),
    entryContinuationTitle: $("entry-continuation-title"), entryContinuationText: $("entry-continuation-text"),
    analysisAsof: $("analysis-asof"),
    holdingOverviewStatus: $("overview-holding-status"), holdingOverviewReason: $("overview-holding-reason"),
    holdingShortTitle: $("holding-short-title"), holdingShortSummary: $("holding-short-summary"),
    holdingShortReturn: $("holding-short-return"), holdingShortVolume: $("holding-short-volume"),
    holdingShortNews: $("holding-short-news"), holdingShortInstitutional: $("holding-short-institutional"),
    holdingShortDate: $("holding-short-date"), holdingShortReasons: $("holding-short-reasons"), holdingShortRisks: $("holding-short-risks"),
    holdingLongTitle: $("holding-long-title"), holdingLongSummary: $("holding-long-summary"),
    holdingLongRevenue: $("holding-long-revenue"), holdingLongProfit: $("holding-long-profit"),
    holdingLongValuation: $("holding-long-valuation"), holdingLongDividend: $("holding-long-dividend"),
    holdingLongDate: $("holding-long-date"), holdingLongReasons: $("holding-long-reasons"),
    holdingLongRisks: $("holding-long-risks"), holdingLongSources: $("holding-long-sources"),
    holdingDipTitle: $("holding-dip-title"), holdingDipSummary: $("holding-dip-summary"),
    holdingDipLookback: $("holding-dip-lookback"), holdingDipDrawdown: $("holding-dip-drawdown"),
    holdingDipDate: $("holding-dip-date"), holdingDipReasons: $("holding-dip-reasons"), holdingDipRisks: $("holding-dip-risks"),
    marketSameTimeRatio: $("market-same-time-ratio"), marketInstitutionalSummary: $("market-institutional-summary"),
    marketIndexSummary: $("market-index-summary"), marketInstitutionalDate: $("market-institutional-date"),
  };
  const state = {
    selected: null, quote: null, quoteStale: false, history: null, searchResults: [], activeOption: -1,
    searchTimer: null, searchController: null, quoteController: null, historyController: null, newsController: null, entryController: null,
    intradayController: null, holdingsController: null,
    searchRequest: 0, quoteRequest: 0, historyRequest: 0, newsRequest: 0, entryRequest: 0, intradayRequest: 0, holdingsRequest: 0, rangeRequest: 0, quoteDetailNodes: new Map(),
    newsPollTimer: null, entryPollTimer: null, rangePollTimer: null, holdingsPollTimer: null,
    intradayPollTimer: null, rangeController: null,
    hotItems: [], hotQuotes: new Map(), hotErrors: new Map(), hotNodes: new Map(), hotEmpty: null,
    hotController: null, hotRequest: 0, quoteTimer: null, hotTimer: null, nextHotAt: 0,
    pollDue: new Map(), pollInFlight: new Set(), pollAbort: null, nextProviderAt: 0,
    period: "1m", chartMode: "trend", chartRows: [], intraday: null, holdings: null, point: -1, locked: false,
    animation: null, tabVersion: 0, activeTab: "overview",
  };

  class ApiFailure extends Error {
    constructor(message, response, payload) {
      super(message);
      this.status = response.status;
      this.code = payload?.error?.code || "";
      this.retryAfter = response.headers.get("Retry-After");
    }
  }

  function setStatus(node, message, tone = "") {
    node.textContent = message;
    if (tone) node.dataset.tone = tone;
    else delete node.dataset.tone;
  }

  function apiFailureText(subject, error) {
    if (error instanceof ApiFailure && error.code === "RATE_LIMITED") {
      return `${subject}查詢達到頻率限制，${error.retryAfter || "稍後"} 秒後自動重試。`;
    }
    if (error instanceof ApiFailure && error.code === "DATABASE_UNAVAILABLE") {
      return `${subject}資料庫暫時不可用，稍後自動重試。`;
    }
    const code = error instanceof ApiFailure ? error.code : "";
    return `${subject}暫時無法取得${code ? `（${code}）` : ""}，稍後重試。`;
  }

  function retryDelayMs(error, fallbackSeconds = 30) {
    const requested = Number(error instanceof ApiFailure ? error.retryAfter : null);
    return Math.max(10, Number.isFinite(requested) && requested > 0 ? requested : fallbackSeconds) * 1000;
  }

  async function fetchJson(url, options = {}) {
    // Avoid stale browser-cached permanent redirects from the previous HTTPS
    // redirect configuration on this local HTTP-only development server.
    const separator = url.includes("?") ? "&" : "?";
    const response = await fetch(`${url}${separator}client_build=${API_CLIENT_BUILD}`, { credentials: "same-origin", ...options });
    if (!/^application\/(?:json|[a-z0-9.+-]+\+json)(?:\s*;|$)/i.test(response.headers.get("Content-Type") || "")) {
      throw new ApiFailure("伺服器回應格式不是 JSON。", response, null);
    }
    let payload;
    try { payload = await response.json(); }
    catch { throw new ApiFailure("伺服器回應的 JSON 格式錯誤。", response, null); }
    if (!response.ok) throw new ApiFailure(payload?.error?.message || `請求失敗（HTTP ${response.status}）。`, response, payload);
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("伺服器回應資料不完整。");
    return payload;
  }

  function grouped(value, maxScale = 4) {
    if (value === null || value === undefined || value === "") return "—";
    const raw = String(value);
    if (!/^-?\d+(?:\.\d+)?$/.test(raw)) return "—";
    const [whole, fraction = ""] = raw.split(".");
    const decimals = fraction.slice(0, maxScale).replace(/0+$/, "");
    return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}${decimals ? `.${decimals}` : ""}`;
  }
  const priceText = (value) => value == null ? "—" : grouped(value, 2);
  const integerText = (value) => Number.isSafeInteger(value) ? value.toLocaleString("zh-TW") : grouped(value, 0);
  function lotsText(shares) {
    try {
      const count = typeof shares === "string" ? BigInt(shares) : Number.isSafeInteger(shares) ? BigInt(shares) : null;
      if (count === null || count < 0n) return "—";
      const whole = count / 1000n;
      const remainder = String(count % 1000n).padStart(3, "0").replace(/0+$/, "");
      return `${whole.toLocaleString("zh-TW")}${remainder ? `.${remainder}` : ""}`;
    } catch { return "—"; }
  }
  const taipeiTime = (value) => {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : new Intl.DateTimeFormat("zh-TW", {
      timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).format(date);
  };
  function taipeiDate() {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(new Date());
    const fields = Object.fromEntries(parts.map((part) => [part.type, part.value]));
    return `${fields.year}-${fields.month}-${fields.day}`;
  }

  function validPrice(value) {
    if (typeof value !== "string" || !/^\d+(?:\.\d{1,2})?$/.test(value)) return false;
    const [whole, fraction = ""] = value.split(".");
    const cents = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
    if (cents <= 0n || cents > 100_000_000n) return false;
    const n = Number(cents) / 100;
    const tick = n < 10 ? 1n : n < 50 ? 5n : n < 100 ? 10n : n < 500 ? 50n : n < 1000 ? 100n : 500n;
    return cents % tick === 0n;
  }

  function quoteIsFresh(quote) {
    if (!realtimeEnabled || !quote || quote.status !== "ok" || quote.is_trial === true || !validPrice(quote.price)) return false;
    if (!quote.trade_date || quote.trade_date !== quote.provider_date) return false;
    if (!["cached", "updated", "active_symbol_limit"].includes(quote.refresh_status)) return false;
    const expiresAt = Date.parse(quote.expires_at || "");
    return Number.isFinite(expiresAt) && expiresAt >= Date.now();
  }

  function quoteStatusText(key) {
    return ({
      demo: "示範資料", realtime: "即時行情", after_hours: "盤後日行情",
      open: "交易中", closed: "已收盤", unknown: "市場狀態未知",
      no_trade: "來源目前無成交", ok: "有成交資料", stale: "舊資料",
      updated: "已更新", cached: "使用已保存資料", cooldown: "來源冷卻中",
      provider_cooldown: "來源冷卻中", rate_limited: "來源頻率限制中",
      failed: "更新失敗", busy: "更新處理中", active_symbol_limit: "活躍標的數已達上限",
    })[key] || (key ? String(key) : "未提供");
  }

  function cents(value) {
    if (typeof value !== "string" || !/^\d+(?:\.\d{1,4})?$/.test(value)) return null;
    const [whole, fraction = ""] = value.split(".");
    const firstTwo = fraction.padEnd(2, "0").slice(0, 2);
    const rest = fraction.slice(2);
    let result = BigInt(whole) * 100n + BigInt(firstTwo);
    if (rest && Number(rest[0]) >= 5) result += 1n;
    return result;
  }

  function renderQuoteChange() {
    const last = cents(state.quote?.price || "");
    const quoteDate = state.quote?.trade_date;
    const daily = state.officialDay;
    const savedClose = daily?.trade_date === quoteDate ? daily?.previous : null;
    const cached = quoteDate
      ? state.history?.results?.findLast((row) => row.trade_date && row.trade_date < quoteDate)
      : null;
    const reference = savedClose || (daily?.trade_date < quoteDate &&
      (!cached || daily.trade_date > cached.trade_date) ? daily : cached);
    const base = cents(reference?.close || "");
    if (last === null || base === null || base === 0n) {
      ui.quoteChange.textContent = last === null ? "—" : "尚無可比較的日線收盤價";
      ui.quoteChange.dataset.direction = "flat";
      return;
    }
    const difference = last - base;
    const magnitude = difference < 0n ? -difference : difference;
    const percentHundredths = (magnitude * 10_000n + base / 2n) / base;
    const wholePercent = percentHundredths / 100n;
    const fraction = String(percentHundredths % 100n).padStart(2, "0");
    const sign = difference > 0n ? "+" : difference < 0n ? "−" : "";
    const arrow = difference > 0n ? "▲" : difference < 0n ? "▼" : "▬";
    const centsMagnitude = magnitude.toString().padStart(3, "0");
    const delta = `${centsMagnitude.slice(0, -2)}.${centsMagnitude.slice(-2)}`;
    ui.quoteChange.textContent = `${arrow} ${sign}${delta}　${sign}${wholePercent}.${fraction}% · 較 ${reference.trade_date} 收盤 ${priceText(reference.close)}`;
    ui.quoteChange.dataset.direction = difference > 0n ? "up" : difference < 0n ? "down" : "flat";
  }

  function renderQuote() {
    const instrument = state.selected;
    const quote = state.quote;
    ui.quoteTitle.textContent = instrument ? `${instrument.symbol} ${instrument.name}` : "尚未選擇股票";
    ui.quoteIdentityLabel.textContent = `${instrument?.exchange === "TPEX" ? "上櫃" : "上市"}普通股 · TWD`;
    ui.quotePrice.textContent = quote?.price ? priceText(quote.price) : "—";
    ui.quoteDetails.hidden = !instrument || !quote;
    $("quote-trace").hidden = !instrument || !quote;
    $("quote-asof").textContent = quote?.last_trade_at ? "成交 " + taipeiTime(quote.last_trade_at) :
      quote?.trade_date ? "交易日 " + quote.trade_date : "成交時間未提供";
    renderQuoteChange();
    const live = quoteIsFresh(quote) && !state.quoteStale;
    const closed = ["closed", "delayed_close"].includes(quote?.market_state);
    const quoteMode = quote?.data_mode === "realtime"
      ? (live ? "即時來源" : "非即時報價") : quoteStatusText(quote?.data_mode);
    ui.quoteState.textContent = !instrument ? "等待選股" : quote?.market_state
      ? `${quoteStatusText(quote.market_state)} · ${closed ? "來源最後成交" : quoteMode}`
      : "等待行情";
    $("provider-label").textContent = quote?.source
      ? `${quote.source}${closed ? " · 已收盤（來源最後成交）" : live ? " · 即時更新中" : " · 顯示最近有效資料"}`
      : realtimeEnabled ? "即時行情來源待確認" : "目前顯示盤後日行情";
    $("provider-label").previousElementSibling.dataset.state = live && !closed ? "live" : "idle";
    if (!instrument || !quote) {
      ui.quoteDetails.replaceChildren();
      state.quoteDetailNodes.clear();
      return;
    }
    const values = [
      ["trade_date", "交易日", quote.trade_date || "未提供"],
      ["last_trade_at", "最後成交時間", taipeiTime(quote.last_trade_at)],
      ["provider_asof", "來源時間", taipeiTime(quote.provider_asof)],
      ["fetched_at", "擷取時間", taipeiTime(quote.fetched_at)],
      ["source", "來源", quote.source || "未提供"],
      ["refresh", "更新狀態", quoteStatusText(quote.refresh_status || quote.service_status || quote.status)],
    ];
    const activeKeys = new Set();
    values.forEach(([key, label, value]) => {
      activeKeys.add(key);
      let record = state.quoteDetailNodes.get(key);
      if (!record) {
        const wrap = document.createElement("div");
        const term = document.createElement("dt");
        const description = document.createElement("dd");
        wrap.append(term, description);
        record = { wrap, term, description };
        state.quoteDetailNodes.set(key, record);
      }
      if (record.term.textContent !== label) record.term.textContent = label;
      if (record.description.textContent !== value) record.description.textContent = value;
      ui.quoteDetails.append(record.wrap);
    });
    for (const [key, record] of state.quoteDetailNodes) if (!activeKeys.has(key)) { record.wrap.remove(); state.quoteDetailNodes.delete(key); }
    ui.quoteDetails.hidden = false;
  }

  function closeSearch() {
    ui.results.hidden = true;
    ui.search.setAttribute("aria-expanded", "false");
    ui.search.removeAttribute("aria-activedescendant");
    state.activeOption = -1;
  }

  function renderSearch(items) {
    ui.results.replaceChildren();
    state.searchResults = items;
    state.activeOption = -1;
    items.forEach((item, index) => {
      const option = document.createElement("li");
      option.id = `stock-option-${index}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.tabIndex = -1;
      const name = document.createElement("span");
      name.className = "search-result-name";
      name.textContent = `${item.symbol} ${item.name}`;
      const meta = document.createElement("span");
      meta.className = "search-result-meta";
      meta.textContent = `${item.exchange || "上市"} · 普通股`;
      option.append(name, meta);
      option.addEventListener("pointerdown", (event) => event.preventDefault());
      option.addEventListener("click", () => selectInstrument(item));
      ui.results.append(option);
    });
    ui.results.hidden = items.length === 0;
    ui.search.setAttribute("aria-expanded", items.length ? "true" : "false");
  }

  async function search(query, id, controller) {
    try {
      const data = await fetchJson(`${api.search}?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      if (id !== state.searchRequest || controller.signal.aborted) return;
      if (!Array.isArray(data.results)) throw new Error("股票搜尋回應不完整。");
      renderSearch(data.results.filter((row) => row && typeof row.symbol === "string" && typeof row.name === "string"));
      setStatus(ui.searchStatus, state.searchResults.length ? `找到 ${state.searchResults.length} 檔股票，請選擇。` : "查無符合的上市或上櫃普通股。", state.searchResults.length ? "success" : "warning");
    } catch (error) {
      if (controller.signal.aborted || id !== state.searchRequest) return;
      renderSearch([]);
      setStatus(ui.searchStatus, error instanceof ApiFailure && error.code === "RATE_LIMITED"
        ? `搜尋頻率已達上限，${error.retryAfter || "稍後"} 秒後再試。`
        : "目前無法查詢股票清單，請稍後再試。", "error");
    }
  }

  function clearSelection() {
    state.selected = null;
    state.officialDay = null;
    document.dispatchEvent(new CustomEvent("core:instrument", {detail: null}));
    stopMarketAnalysis();
    if (researchLink) researchLink.href = "/research/";
    state.quote = null;
    state.quoteStale = false;
    state.history = null;
    state.pollDue.clear();
    ui.refreshQuote.disabled = true;
    if (state.quoteController) state.quoteController.abort();
    if (state.historyController) state.historyController.abort();
    if (state.rangeController) state.rangeController.abort();
    if (state.rangePollTimer) window.clearTimeout(state.rangePollTimer);
    state.quoteRequest += 1;
    state.historyRequest += 1;
    renderQuote();
    clearHistoryView("選擇股票後載入真實日線資料。");
    scheduleQuotePoll();
  }

  function onSearchInput() {
    if (state.searchTimer) window.clearTimeout(state.searchTimer);
    if (state.searchController) state.searchController.abort();
    state.searchRequest += 1;
    closeSearch();
    clearSelection();
    const query = ui.search.value.trim();
    if (!query) {
      renderSearch([]);
      setStatus(ui.searchStatus, "輸入代碼或名稱搜尋上市、上櫃普通股。");
      return;
    }
    if (query.length > 50) {
      setStatus(ui.searchStatus, "搜尋內容最多 50 個字元。", "error");
      return;
    }
    setStatus(ui.searchStatus, "正在搜尋…");
    const id = state.searchRequest;
    state.searchTimer = window.setTimeout(() => {
      const controller = new AbortController();
      state.searchController = controller;
      search(query, id, controller);
    }, 250);
  }

  function setActiveOption(index) {
    const options = Array.from(ui.results.querySelectorAll('[role="option"]'));
    if (!options.length) return;
    state.activeOption = (index + options.length) % options.length;
    options.forEach((option, i) => option.setAttribute("aria-selected", String(i === state.activeOption)));
    ui.search.setAttribute("aria-activedescendant", options[state.activeOption].id);
    options[state.activeOption].scrollIntoView({ block: "nearest" });
  }

  function selectInstrument(instrument) {
    closeSearch();
    stopMarketAnalysis();
    if (state.holdingsPollTimer) window.clearTimeout(state.holdingsPollTimer);
    if (state.intradayPollTimer) window.clearTimeout(state.intradayPollTimer);
    ui.search.value = instrument.symbol;
    if (state.selected?.symbol !== instrument.symbol || state.selected?.exchange !== instrument.exchange) {
      state.officialDay = null;
    }
    state.selected = instrument;
    document.dispatchEvent(new CustomEvent("core:instrument", {detail: {symbol: instrument.symbol, market: instrument.exchange}}));
    if (researchLink) {
      researchLink.href = "/research/?" + new URLSearchParams({
        symbol: instrument.symbol, market: instrument.exchange,
      });
    }
    state.quote = null;
    state.quoteStale = false;
    state.history = null;
    state.intraday = null;
    state.holdings = null;
    state.quoteRequest += 1;
    state.historyRequest += 1;
    state.intradayRequest += 1;
    state.holdingsRequest += 1;
    if (state.quoteController) state.quoteController.abort();
    if (state.historyController) state.historyController.abort();
    if (state.intradayController) state.intradayController.abort();
    if (state.holdingsController) state.holdingsController.abort();
    ui.refreshQuote.disabled = false;
    renderQuote();
    clearHistoryView("正在載入來源日線…");
    renderNextRange(null);
    setStatus(ui.quoteStatus, "正在向行情來源查詢最後成交價…");
    state.pollDue.set(instrument.symbol, Date.now());
    renderHoldings(null);
    loadHistory(instrument.symbol, instrument.exchange);
    loadHoldings(instrument.symbol, instrument.exchange);
    if (state.period === "intraday") loadIntraday(instrument.symbol, instrument.exchange);
    loadNews(instrument.symbol);
    loadMarketAnalysis();
    if (realtimeEnabled) scheduleQuotePoll();
    else loadQuote(instrument.symbol, false);
  }

  function renderHot() {
    const wanted = new Set();
    if (!state.hotItems.length) {
      state.hotNodes.forEach((node) => node.row.remove());
      if (!state.hotEmpty) {
        state.hotEmpty = document.createElement("li");
        state.hotEmpty.className = "hot-list-empty";
        state.hotEmpty.textContent = "最近可用日資料沒有可核實的成交量排名。";
      }
      if (state.hotEmpty.parentNode !== ui.hot) ui.hot.append(state.hotEmpty);
      return;
    }
    if (state.hotEmpty?.parentNode === ui.hot) state.hotEmpty.remove();
    const ordered = [];
    state.hotItems.forEach((item, index) => {
      wanted.add(item.symbol);
      const quote = state.hotQuotes.get(item.symbol);
      let record = state.hotNodes.get(item.symbol);
      if (!record) {
        const row = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "hot-stock-button";
        const identity = document.createElement("span");
        identity.className = "hot-stock-identity";
        const name = document.createElement("span");
        name.className = "hot-stock-name";
        const meta = document.createElement("span");
        meta.className = "hot-stock-meta";
        identity.append(name, meta);
        const price = document.createElement("span");
        price.className = "hot-stock-price";
        const main = document.createElement("span"); main.className = "hot-stock-price-main";
        const detail = document.createElement("span"); detail.className = "hot-stock-price-detail";
        const status = document.createElement("span"); status.className = "hot-stock-price-state";
        price.append(main, detail, status);
        button.append(identity, price); row.append(button);
        record = { row, button, name, meta, main, detail, status, item };
        button.addEventListener("click", () => selectInstrument(record.item));
        state.hotNodes.set(item.symbol, record);
      }
      record.item = item;
      record.button.setAttribute("aria-label", `選擇 ${item.symbol} ${item.name}，成交量排行第 ${index + 1}`);
      record.name.textContent = `${index + 1}. ${item.symbol} ${item.name}`;
      record.meta.textContent = `${item.exchange || "上市"} · ${lotsText(item.volume_shares)} 張 · ${item.rank_date || "排名日未提供"}`;
      if (quote?.price && validPrice(quote.price)) {
        record.main.textContent = `${priceText(quote.price)} 元 · ${quote.data_mode === "demo" ? "示範行情" : "即時行情"}`;
        record.detail.textContent = quote.fetched_at ? `更新 ${taipeiTime(quote.fetched_at)}` : "更新時間未提供";
        record.status.textContent = state.hotErrors.get(item.symbol) || (!quoteIsFresh(quote) ? "保留最近有效行情" : "");
      } else if (item.close != null) {
        record.main.textContent = `${priceText(item.close)} 元 · 日收盤`;
        record.detail.textContent = `排名日 ${item.rank_date || "未提供"}`;
        record.status.textContent = state.hotErrors.get(item.symbol) || "尚無有效盤中報價";
      } else {
        record.main.textContent = state.hotErrors.get(item.symbol) || "尚無可用價格";
        record.detail.textContent = ""; record.status.textContent = "";
      }
      ordered.push(record.row);
    });
    state.hotNodes.forEach((record, symbol) => {
      if (!wanted.has(symbol)) { record.row.remove(); state.hotNodes.delete(symbol); }
    });
    let cursor = ui.hot.firstElementChild;
    ordered.forEach((row) => {
      if (row !== cursor) ui.hot.insertBefore(row, cursor);
      cursor = row.nextElementSibling;
    });
    for (const symbol of state.hotQuotes.keys()) if (!wanted.has(symbol)) state.hotQuotes.delete(symbol);
    for (const symbol of state.hotErrors.keys()) if (!wanted.has(symbol)) state.hotErrors.delete(symbol);
  }

  async function loadHot({ silent = false } = {}) {
    const id = ++state.hotRequest;
    if (state.hotController) state.hotController.abort();
    const controller = new AbortController();
    state.hotController = controller;
    if (!silent) setStatus(ui.hotStatus, "正在讀取最近可用的官方成交量排名…");
    try {
      const data = await fetchJson(api.hot, { signal: controller.signal });
      if (controller.signal.aborted || id !== state.hotRequest) return;
      if (!Array.isArray(data.results) || data.results.length > 5) throw new Error("成交量排名回應不完整。");
      const seen = new Set();
      state.hotItems = data.results.filter((item) => {
        if (typeof item?.symbol !== "string" || seen.has(item.symbol) || !Number.isInteger(item.volume_shares)) return false;
        seen.add(item.symbol);
        return true;
      }).map((item) => ({ ...item, rank_date: data.rank_date }));
      renderHot();
      const stale = ["failed", "provider_cooldown", "busy", "lease_lost"].includes(data.refresh_status);
      setStatus(ui.hotStatus, data.rank_date
        ? `依 ${data.rank_date} 日成交量排序，共 ${state.hotItems.length} 檔；此清單不是盤中熱度。${stale ? "更新未完成，保留來源已保存的排名。" : ""}`
        : "沒有可核實的日成交量排名，未使用示範資料。", stale ? "warning" : state.hotItems.length ? "success" : "warning");
      const retry = Number(data.retry_after_seconds);
      state.nextHotAt = Date.now() + Math.max(90_000, Number.isFinite(retry) ? retry * 1000 : 0);
      scheduleHotRefresh();
      scheduleQuotePoll();
    } catch (error) {
      if (controller.signal.aborted || id !== state.hotRequest) return;
      setStatus(ui.hotStatus, state.hotItems.length ? "排名更新失敗；保留上次已核實的資料。" : "目前無法載入成交量排名。", "error");
      state.nextHotAt = Date.now() + Math.max(90_000, retryAfterMs(error?.retryAfter));
      renderHot();
      scheduleHotRefresh();
    }
  }

  function retryAfterMs(value) {
    if (!value) return 0;
    const text = String(value).trim();
    if (/^\d+$/.test(text)) {
      const ms = Number(text) * 1000;
      return Number.isFinite(ms) ? ms : Number.MAX_SAFE_INTEGER;
    }
    const date = Date.parse(text);
    return Number.isFinite(date) ? Math.max(0, date - Date.now()) : 0;
  }

  function scheduleHotRefresh() {
    if (state.hotTimer) window.clearTimeout(state.hotTimer);
    state.hotTimer = null;
    if (document.hidden || !state.nextHotAt) return;
    state.hotTimer = window.setTimeout(() => {
      if (Date.now() < state.nextHotAt) return scheduleHotRefresh();
      loadHot({ silent: true });
    }, Math.min(Math.max(0, state.nextHotAt - Date.now()), 2_147_000_000));
  }

  function quoteTargets() {
    const targets = new Map();
    if (state.selected) targets.set(state.selected.symbol, state.selected);
    state.hotItems.forEach((item) => { if (!targets.has(item.symbol)) targets.set(item.symbol, item); });
    return targets;
  }

  function scheduleQuotePoll() {
    if (state.quoteTimer) window.clearTimeout(state.quoteTimer);
    state.quoteTimer = null;
    if (!realtimeEnabled || document.hidden) return;
    const now = Date.now();
    const targets = quoteTargets();
    for (const symbol of state.pollDue.keys()) if (!targets.has(symbol)) state.pollDue.delete(symbol);
    targets.forEach((_item, symbol) => {
      if (!state.pollDue.has(symbol)) state.pollDue.set(symbol, now + (state.selected?.symbol === symbol ? 5_000 : 18_000));
    });
    const due = [...targets.keys()].filter((symbol) => !state.pollInFlight.has(symbol));
    if (!due.length) return;
    const next = Math.min(...due.map((symbol) => state.pollDue.get(symbol) ?? now));
    const wait = Math.max(0, next - now, state.nextProviderAt - now);
    state.quoteTimer = window.setTimeout(runQuotePoll, Math.min(wait, 2_147_000_000));
  }

  function backoff(ms) {
    const deadline = Date.now() + Math.max(2_000, ms || 5_000);
    state.nextProviderAt = Math.max(state.nextProviderAt, deadline);
    state.pollDue.forEach((due, symbol) => state.pollDue.set(symbol, Math.max(due, deadline)));
    scheduleQuotePoll();
  }

  async function runQuotePoll() {
    state.quoteTimer = null;
    if (document.hidden || !realtimeEnabled) return;
    const now = Date.now();
    const targets = quoteTargets();
    const due = [...targets.keys()].filter((symbol) => !state.pollInFlight.has(symbol) && (state.pollDue.get(symbol) ?? 0) <= now);
    if (!due.length || now < state.nextProviderAt) return scheduleQuotePoll();
    due.sort((a, b) => (state.pollDue.get(a) - state.pollDue.get(b)) || Number(b === state.selected?.symbol) - Number(a === state.selected?.symbol));
    const symbol = due[0];
    const item = targets.get(symbol);
    state.pollInFlight.add(symbol);
    state.pollDue.set(symbol, now + (state.selected?.symbol === symbol ? 5_000 : 18_000));
    state.nextProviderAt = now + 2_000;
    try {
      if (state.selected?.symbol === symbol) await loadQuote(symbol, true, { silent: true });
      else await loadHotQuote(item);
    } finally {
      state.pollInFlight.delete(symbol);
      scheduleQuotePoll();
    }
  }

  async function loadHotQuote(instrument) {
    const controller = new AbortController();
    state.pollAbort = controller;
    try {
      const quote = await fetchJson(api.realtime(instrument.symbol), { signal: controller.signal });
      if (controller.signal.aborted || !quoteTargets().has(instrument.symbol) || quote.symbol !== instrument.symbol) return;
      if (quote.price !== null && !validPrice(quote.price)) throw new Error("行情價格格式不合法。");
      const retry = Number(quote.retry_after_seconds);
      if (Number.isFinite(retry) && retry > 0) backoff(retry * 1000);
      if (quoteIsFresh(quote)) {
        state.hotQuotes.set(instrument.symbol, quote);
        state.hotErrors.delete(instrument.symbol);
      } else state.hotErrors.set(instrument.symbol, quote.status === "no_trade" ? "來源目前無成交" : "即時行情更新失敗");
      renderHot();
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof ApiFailure) backoff(retryAfterMs(error.retryAfter));
      state.hotErrors.set(instrument.symbol, "行情更新失敗，保留最近有效資料");
      renderHot();
    } finally {
      if (state.pollAbort === controller) state.pollAbort = null;
    }
  }

  async function loadQuote(symbol, preserve, { silent = false } = {}) {
    const id = ++state.quoteRequest;
    if (state.quoteController) state.quoteController.abort();
    const controller = new AbortController();
    state.quoteController = controller;
    const previous = preserve ? state.quote : null;
    if (!preserve) { state.quote = null; state.quoteStale = false; renderQuote(); }
    if (!silent) setStatus(ui.quoteStatus, previous ? "行情更新中；保留最近有效報價。" : "正在向行情來源查詢…");
    try {
      const quote = await fetchJson(realtimeEnabled ? api.realtime(symbol) : api.quote(symbol), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.quoteRequest || state.selected?.symbol !== symbol || quote.symbol !== symbol) return;
      if (quote.price !== null && !validPrice(quote.price)) throw new Error("報價價格格式不合法。");
      state.quote = quote;
      state.quoteStale = realtimeEnabled ? !quoteIsFresh(quote) && quote.status !== "no_trade"
        : ["stale", "update_failed"].includes(quote.service_status);
      renderQuote();
      const retry = Number(quote.retry_after_seconds);
      if (Number.isFinite(retry) && retry > 0) backoff(retry * 1000);
      if (state.hotItems.some((item) => item.symbol === symbol)) {
        if (quoteIsFresh(quote)) { state.hotQuotes.set(symbol, quote); state.hotErrors.delete(symbol); }
        renderHot();
      }
      if (quote.status === "no_trade") setStatus(ui.quoteStatus, "來源目前沒有成交；畫面沒有以試撮或昨收代替。", "warning");
      else if (state.quoteStale) setStatus(ui.quoteStatus, "來源更新未完成；保留本次最後有效報價與時間。", "warning");
      else setStatus(ui.quoteStatus, quote.data_mode === "demo" ? "目前是後端示範行情，不是真實即時資料。" : "行情已由來源更新。", quote.data_mode === "demo" ? "warning" : "success");
    } catch (error) {
      if (controller.signal.aborted || id !== state.quoteRequest) return;
      if (error instanceof ApiFailure) backoff(retryAfterMs(error.retryAfter));
      if (previous) {
        state.quote = previous;
        state.quoteStale = true;
        renderQuote();
        setStatus(ui.quoteStatus, `更新失敗（${error.code || "連線錯誤"}）；保留最近有效報價、來源及時間。`, "error");
      } else {
        state.quote = null;
        renderQuote();
        setStatus(ui.quoteStatus, error instanceof ApiFailure && error.status === 503
          ? `目前無法取得報價（${error.code || "QUOTE_UNAVAILABLE"}）；資料恢復後會繼續刷新。`
          : "目前無法取得報價；請稍後重新載入。", "error");
      }
      if (state.hotItems.some((item) => item.symbol === symbol)) {
        state.hotErrors.set(symbol, "行情更新失敗，保留最近有效資料");
        renderHot();
      }
    } finally {
      if (id === state.quoteRequest) ui.refreshQuote.disabled = !state.selected;
    }
  }

  function selectRows() {
    if (!state.history?.results) return [];
    const rows = state.history.results;
    if (state.period === "5d") return rows.slice(-5);
    return rows.slice(-22);
  }

  function numberValue(value) {
    if (value == null || !/^-?\d+(?:\.\d+)?$/.test(String(value))) return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function setSummary(row) {
    const summary = [
      ["summary-open", row?.open], ["summary-high", row?.high], ["summary-low", row?.low],
      ["summary-close", row?.close], ["summary-volume", row?.volume_shares == null ? null : lotsText(row.volume_shares)],
    ];
    summary.forEach(([id, value]) => { $(id).textContent = id === "summary-volume" ? (value ?? "—") : priceText(value); });
    $("market-daily-volume").textContent = row?.volume_shares == null ? "待同步" : `${lotsText(row.volume_shares)} 張`;
  }

  function renderLatestDay() {
    const cached = state.history?.results?.at(-1);
    const day = state.officialDay;
    if (!day || (cached && cached.trade_date >= day.trade_date)) return;
    setSummary(day);
    ui.historySource.textContent = "TWSE 官方日線";
    const end = cached ? ` · 圖表與均線截至 ${cached.trade_date}` : "";
    setStatus(ui.historyStatus, `已核對日線 ${day.trade_date}${end}`, "success");
  }

  function renderDailyOverview(rows) {
    for (const length of [5, 20]) {
      const closes = rows.slice(-length).map((row) => numberValue(row.close));
      const average = closes.length === length && closes.every((value) => value !== null)
        ? (closes.reduce((sum, value) => sum + value, 0) / length).toFixed(2) : null;
      $("daily-overview-ma" + length).textContent = priceText(average);
    }
    const windowRows = rows.slice(-20);
    const highs = windowRows.map((row) => numberValue(row.high));
    const lows = windowRows.map((row) => numberValue(row.low));
    $("daily-overview-range").textContent = windowRows.length === 20 && [...highs, ...lows].every((value) => value !== null)
      ? priceText(Math.max(...highs)) + "／" + priceText(Math.min(...lows)) : "—";
  }

  function historyDescription(payload, rows) {
    const count = Number.isInteger(payload.available_count) ? payload.available_count : rows.length;
    const start = payload.available_start_date || payload.start_date || "未提供";
    const end = payload.available_end_date || payload.end_date || "未提供";
    const source = payload.source === "FugleHistoricalProvider" ? "Fugle 歷史日線"
      : payload.source === "OpenDataProvider" ? "TWSE 盤後日線" : payload.source || "來源未提供";
    ui.historySource.textContent = source;
    const update = payload.last_error_code === "READ_ONLY_ACCEPTANCE" ? "唯讀驗收：顯示已保存資料，未更新"
      : payload.last_error_code ? `更新失敗（${payload.last_error_code}），保留已保存資料`
      : quoteStatusText(payload.refresh_status || payload.status);
    const fetched = payload.fetched_at ? `；最後取得 ${taipeiTime(payload.fetched_at)}` : "";
    ui.historyDetails.textContent = `完整資料 ${integerText(count)} 筆，${start} 至 ${end}；圖表目前 ${rows.length} 筆。${update}${fetched}。`;
    ui.chartSource.textContent = `${source} · ${payload.data_mode === "historical" ? "歷史日線" : "盤後日線"} · ${payload.start_date || "未提供"} 至 ${payload.end_date || "未提供"} · 更新：${update}${fetched}`;
  }

  function clearHistoryView(message) {
    state.chartRows = [];
    state.point = -1;
    state.locked = false;
    ui.chartWrap.hidden = true;
    ui.intradayUnavailable.hidden = state.period !== "intraday";
    ui.historyTable.hidden = true;
    ui.historyBody.replaceChildren();
    ui.chartSource.textContent = "歷史來源、日期與資料量會在載入後顯示。";
    ui.historySource.textContent = "來源待查";
    ui.historyDetails.textContent = "資料日期與更新來源會在查詢後顯示。";
    setSummary(null);
    renderDailyOverview([]);
    setStatus(ui.historyStatus, message);
    renderLatestDay();
  }

  function renderHistoryTable(rows) {
    ui.historyBody.replaceChildren();
    rows.slice().reverse().forEach((row) => {
      const tr = document.createElement("tr");
      [row.trade_date || "未提供", priceText(row.open), priceText(row.high), priceText(row.low), priceText(row.close), row.volume_shares == null ? "—" : lotsText(row.volume_shares)]
        .forEach((value) => { const td = document.createElement("td"); td.textContent = value; tr.append(td); });
      ui.historyBody.append(tr);
    });
    ui.historyTable.hidden = rows.length === 0;
  }

  function chartContext(canvas, width, height) {
    const dpr = window.devicePixelRatio || 1;
    const pixelWidth = Math.round(width * dpr);
    const pixelHeight = Math.round(height * dpr);
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    return ctx;
  }

  function chartPlot(width, height) {
    const top = 12, gap = 10, volumeBottom = height - 24;
    const plotHeight = volumeBottom - top - gap;
    const priceBottom = top + plotHeight * .75;
    return {left:10, right:width-52, top, priceBottom, volumeTop:priceBottom+gap, volumeBottom};
  }

  function drawChart() {
    renderChartEvent();
    if (state.period === "intraday") return drawIntradayChart();
    const canvas = ui.chart;
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height || ui.chartWrap.hidden) return;
    const rows = state.chartRows;
    const w = rect.width, h = rect.height;
    const ctx = chartContext(canvas,w,h);
    if (!ctx) return;
    if (!rows.length) return;

    const {left,right,top,priceBottom,volumeTop,volumeBottom} = chartPlot(w,h);
    const candles = rows.map((row) => ({
      row, o: numberValue(row.open), h: numberValue(row.high), l: numberValue(row.low),
      c: numberValue(row.close), v: numberValue(row.volume_shares),
    })).filter((item) => item.c !== null && (state.chartMode === "trend" || [item.o, item.h, item.l].every((n) => n !== null)));
    if (!candles.length) return;
    state.chartRows = candles.map((item) => item.row);
    state.point = Math.max(0, Math.min(state.point, candles.length - 1));
    const values = candles.flatMap((d) => state.chartMode === "trend" ? [d.c] : [d.h, d.l]);
    let min = Math.min(...values), max = Math.max(...values);
    if (min === max) { min -= Math.max(.1, min * .005); max += Math.max(.1, max * .005); }
    const pad = (max - min) * .08;
    min -= pad; max += pad;
    const y = (value) => top + (max - value) / (max - min) * (priceBottom - top);
    const step = (right - left) / candles.length;
    const xs = candles.map((_d, index) => left + (index + .5) * step);
    const up = getComputedStyle(document.documentElement).getPropertyValue("--up").trim() || "#ef888c";
    const down = getComputedStyle(document.documentElement).getPropertyValue("--down").trim() || "#73c8a4";
    const flat = getComputedStyle(document.documentElement).getPropertyValue("--flat").trim() || "#b7b7b7";
    const baseline = candles[0].o ?? candles[0].c;
    const colorFor = (value) => value > baseline ? up : value < baseline ? down : flat;
    const line = (x1, y1, x2, y2, color, width = 1) => {
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke();
    };
    ctx.font = '10px "Segoe UI", "Microsoft JhengHei", sans-serif';
    ctx.textBaseline = "middle";
    for (let i = 0; i < 3; i += 1) {
      const value = max - (max - min) * i / 2;
      const yy = y(value);
      line(left, yy, right, yy, "#343434");
      ctx.fillStyle = "#aaa"; ctx.textAlign = "left"; ctx.fillText(value.toFixed(2), right + 5, yy);
    }
    const maxVolume = Math.max(1, ...candles.map((d) => d.v ?? 0));
    const barWidth = Math.max(1.5, Math.min(14, step * .56));
    candles.forEach((d, index) => {
      const x = xs[index];
      const direction = d.o === null || d.c === d.o ? "flat" : d.c > d.o ? "up" : "down";
      const color = direction === "up" ? up : direction === "down" ? down : flat;
      if (state.chartMode === "candle") {
        line(x, y(d.h), x, y(d.l), color, 1);
        const topBody = Math.min(y(d.o), y(d.c));
        const height = Math.max(1.5, Math.abs(y(d.o) - y(d.c)));
        ctx.fillStyle = direction === "up" ? "#101010" : color;
        ctx.strokeStyle = color; ctx.lineWidth = 1;
        ctx.fillRect(x - barWidth / 2, topBody, barWidth, height);
        ctx.strokeRect(x - barWidth / 2, topBody, barWidth, height);
      }
      if (d.v !== null && d.v > 0) {
        const volumeHeight = (d.v / maxVolume) * (volumeBottom - volumeTop);
        ctx.globalAlpha = .76; ctx.fillStyle = color;
        ctx.fillRect(x - barWidth / 2, volumeBottom - volumeHeight, barWidth, volumeHeight);
        ctx.globalAlpha = 1;
      }
    });
    if (state.chartMode === "trend") {
      for (let i = 1; i < candles.length; i += 1) {
        const a = candles[i - 1].c, b = candles[i].c;
        const color = colorFor(b);
        line(xs[i - 1], y(a), xs[i], y(b), color, 2);
      }
    }
    line(left, volumeBottom, right, volumeBottom, "#454545");
    ctx.fillStyle = "#aaa"; ctx.textAlign = "left"; ctx.fillText("張", right + 8, (volumeTop + volumeBottom) / 2);
    ctx.textAlign = "center";
    new Set([0, Math.floor((candles.length - 1) / 2), candles.length - 1]).forEach((i) => {
      const label = String(candles[i].row.trade_date || "").slice(5);
      ctx.fillStyle = "#aaa"; ctx.fillText(label, Math.max(18, Math.min(right - 12, xs[i])), h - 8);
    });
    const selected = candles[state.point];
    const x = xs[state.point];
    ctx.save(); ctx.setLineDash([3, 3]);
    line(x, top, x, volumeBottom, "#b7b7b7");
    line(left, y(selected.c), right, y(selected.c), "#888");
    ctx.restore();
    ctx.beginPath(); ctx.arc(x, y(selected.c), 3, 0, Math.PI * 2); ctx.fillStyle = "#eee"; ctx.fill();
    const forming = state.quote?.market_state === "open" && state.quote?.trade_date === selected.row.trade_date;
    updateReadout(selected.row, state.locked, forming);
  }

  function forecastChartPoints(rows, forecast) {
    if (!forecast) return [];
    const times = rows.map(row => Date.parse(row.started_at));
    const first = times.find(Number.isFinite);
    const last = times.findLast(Number.isFinite);
    const records = forecast.sessionHistory || [forecast];
    return records.flatMap(record => {
      const cutoff = Date.parse(record.data_cutoff);
      if (!(cutoff >= first && cutoff <= last + 60000)) return [];
      const index = times.findIndex(time => time >= cutoff);
      return [{record,index:index < 0 ? rows.length - 1 : index}];
    }).sort((a,b) => a.index-b.index);
  }

  function selectForecastAtPoint(point) {
    if (state.period !== "intraday") return;
    const current = state.probabilisticForecast;
    const match = forecastChartPoints(state.chartRows,current).find(mark => mark.index === point);
    if (match && match.record.forecast_id !== current.forecast_id) {
      document.dispatchEvent(new CustomEvent("core:forecast-select",{detail:match.record.forecast_id}));
    }
  }

  function drawIntradayChart() {
    const canvas = ui.chart;
    const rect = canvas.getBoundingClientRect();
    const rows = state.chartRows;
    if (!rect.width || !rect.height || ui.chartWrap.hidden || state.period !== "intraday" || !rows.length) return;
    const candles = rows.map((row, index) => ({ row, index, o: numberValue(row.open), h: numberValue(row.high), l: numberValue(row.low), c: numberValue(row.close), v: numberValue(row.volume_lots) }));
    const valid = candles.filter((item) => !item.row.gap && item.c !== null && [item.o, item.h, item.l].every((n) => n !== null));
    if (!valid.length) return;
    state.point = Math.max(0, Math.min(state.point, rows.length - 1));
    const w = rect.width, h = rect.height;
    const ctx = chartContext(canvas,w,h);
    if (!ctx) return;
    const {left,right,top,priceBottom,volumeTop,volumeBottom} = chartPlot(w,h);
    let min = Math.min(...valid.map((item) => item.l));
    let max = Math.max(...valid.map((item) => item.h));
    const target = state.probabilisticForecast;
    const sameSession = target && state.intraday?.trade_date === target.target_session;
    const observedReference = sameSession ? numberValue(target.forecast?.reference_buy) : null;
    const marks = sameSession ? forecastChartPoints(rows,target) : [];
    const trajectory = marks.filter(({record})=>Number.isFinite(record.forecast?.reference_buy) &&
      (!target.selectedHistorical || record.data_cutoff<=target.data_cutoff));
    if (observedReference !== null) {
      min = Math.min(min, observedReference);
      max = Math.max(max, observedReference);
    }
    for (const {record} of trajectory) {
      min = Math.min(min,record.forecast.reference_buy);
      max = Math.max(max,record.forecast.reference_buy);
    }
    if (min === max) { min -= Math.max(.1, min * .005); max += Math.max(.1, max * .005); }
    const pad = (max - min) * .08;
    min -= pad; max += pad;
    const y = (value) => top + (max - value) / (max - min) * (priceBottom - top);
    const step = (right - left) / Math.max(1, rows.length);
    const xs = rows.map((_row, index) => left + (index + .5) * step);
    const up = getComputedStyle(document.documentElement).getPropertyValue("--up").trim() || "#ef888c";
    const down = getComputedStyle(document.documentElement).getPropertyValue("--down").trim() || "#73c8a4";
    const flat = getComputedStyle(document.documentElement).getPropertyValue("--flat").trim() || "#b7b7b7";
    const line = (x1, y1, x2, y2, color, width = 1) => {
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke();
    };
    ctx.font = '10px "Segoe UI", "Microsoft JhengHei", sans-serif';
    ctx.textBaseline = "middle";
    for (let i = 0; i < 3; i += 1) {
      const value = max - (max - min) * i / 2;
      const yy = y(value);
      line(left, yy, right, yy, "#343434");
      ctx.fillStyle = "#aaa"; ctx.textAlign = "left"; ctx.fillText(value.toFixed(2), right + 5, yy);
    }
    const selectedMark = marks.find(mark=>mark.record.forecast_id===target?.forecast_id);
    for (const mark of marks) {
      ctx.setLineDash([2,3]);
      line(xs[mark.index],top,xs[mark.index],priceBottom,mark===selectedMark ? "#b5b5b5" : "#616161");
      ctx.setLineDash([]);
    }
    for (let index=1; index<trajectory.length; index+=1) {
      const a=trajectory[index-1], b=trajectory[index];
      const start=y(a.record.forecast.reference_buy), end=y(b.record.forecast.reference_buy);
      line(xs[a.index], start, xs[b.index], start,"#888");
      line(xs[b.index], start, xs[b.index], end,"#888");
    }
    const maxVolume = Math.max(1, ...valid.map((item) => item.v || 0));
    const barWidth = Math.max(1, Math.min(12, step * .56));
    candles.forEach((item) => {
      if (item.row.gap) return;
      const x = xs[item.index];
      const direction = item.c === item.o ? "flat" : item.c > item.o ? "up" : "down";
      const color = direction === "up" ? up : direction === "down" ? down : flat;
      if (state.chartMode === "candle") {
        line(x, y(item.h), x, y(item.l), color, 1);
        const bodyTop = Math.min(y(item.o), y(item.c));
        const bodyHeight = Math.max(1.5, Math.abs(y(item.o) - y(item.c)));
        ctx.fillStyle = direction === "up" ? "#101010" : color;
        ctx.strokeStyle = color; ctx.lineWidth = 1;
        ctx.fillRect(x - barWidth / 2, bodyTop, barWidth, bodyHeight);
        ctx.strokeRect(x - barWidth / 2, bodyTop, barWidth, bodyHeight);
      }
      if (item.v !== null && item.v > 0) {
        const volumeHeight = (item.v / maxVolume) * (volumeBottom - volumeTop);
        ctx.globalAlpha = .76; ctx.fillStyle = color;
        ctx.fillRect(x - barWidth / 2, volumeBottom - volumeHeight, barWidth, volumeHeight);
        ctx.globalAlpha = 1;
      }
    });
    if (state.chartMode === "trend") {
      for (let i = 1; i < candles.length; i += 1) {
        const a = candles[i - 1], b = candles[i];
        if (a.row.gap || b.row.gap || a.c === null || b.c === null) continue;
        line(xs[a.index], y(a.c), xs[b.index], y(b.c), "#ededed", 2);
      }
    }
    if (observedReference !== null) {
      ctx.save();
      ctx.setLineDash([5, 4]);
      line(selectedMark ? xs[selectedMark.index] : left, y(observedReference), right, y(observedReference), "#b5b5b5", 1);
      ctx.restore();
      ctx.fillStyle = "#d0d0d0"; ctx.textAlign = "left";
      ctx.fillText("參考買入價", left + 4, Math.max(top + 7, y(observedReference) - 8));
    }
    line(left, volumeBottom, right, volumeBottom, "#454545");
    ctx.fillStyle = "#aaa"; ctx.textAlign = "left"; ctx.fillText("張", right + 8, (volumeTop + volumeBottom) / 2);
    ctx.textAlign = "center";
    new Set([0, Math.floor((rows.length - 1) / 2), rows.length - 1]).forEach((i) => {
      const value = rows[i]?.started_at;
      const label = value ? new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(value)) : "";
      ctx.fillStyle = "#aaa"; ctx.fillText(label, Math.max(18, Math.min(right - 12, xs[i])), h - 8);
    });
    const selected = rows[state.point];
    const x = xs[state.point];
    ctx.save(); ctx.setLineDash([3, 3]);
    line(x, top, x, volumeBottom, "#b7b7b7");
    if (!selected?.gap && numberValue(selected?.close) !== null) line(left, y(numberValue(selected.close)), right, y(numberValue(selected.close)), "#888");
    ctx.restore();
    if (!selected?.gap && numberValue(selected?.close) !== null) {
      ctx.beginPath(); ctx.arc(x, y(numberValue(selected.close)), 3, 0, Math.PI * 2); ctx.fillStyle = "#eee"; ctx.fill();
    }
    updateReadout(selected, state.locked, false);
  }

  function updateReadout(row, locked, forming = false) {
    if (!row) { ui.chartReadout.textContent = "尚無 OHLCV 資料。"; return; }
    if (state.period === "intraday") {
      const stamp = taipeiTime(row.started_at);
      if (row.gap) { ui.chartReadout.textContent = `${stamp}　· 此分鐘缺少已保存資料（圖表保留空隙，沒有補造 K 線）${locked ? "　· 已鎖定" : ""}`; return; }
      ui.chartReadout.textContent = `${stamp}　開 ${priceText(row.open)}　高 ${priceText(row.high)}　低 ${priceText(row.low)}　收 ${priceText(row.close)}　量 ${row.volume_lots == null ? "—" : `${integerText(row.volume_lots)} 張`}${locked ? "　· 已鎖定" : ""}`;
      ui.chartUnpin.hidden = !locked;
      return;
    }
    ui.chartReadout.textContent = `${row.trade_date || "日期未提供"}${forming ? "　· 形成中" : ""}　開 ${priceText(row.open)}　高 ${priceText(row.high)}　低 ${priceText(row.low)}　收 ${priceText(row.close)}　量 ${row.volume_shares == null ? "—" : `${lotsText(row.volume_shares)} 張`}${locked ? "　· 已鎖定" : ""}`;
    ui.chartUnpin.hidden = !locked;
  }

  function nearestPoint(event) {
    const rows = state.chartRows;
    if (!rows.length) return -1;
    const rect = ui.chart.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const {left,right} = chartPlot(rect.width,rect.height);
    return Math.max(0, Math.min(rows.length - 1, Math.round((x - left) / (right - left) * rows.length - .5)));
  }

  function renderHistory() {
    const payload = state.history;
    if (!payload || !Array.isArray(payload.results)) {
      if (state.period === "intraday") {
        renderIntradayChart();
        return;
      }
      ui.chartWrap.hidden = true;
      ui.intradayUnavailable.hidden = state.period !== "intraday";
      ui.historyTable.hidden = true;
      return;
    }
    const allRows = payload.results;
    historyDescription(payload, allRows);
    const latest = allRows.at(-1) || null;
    setSummary(latest);
    renderDailyOverview(allRows);
    renderQuote();
    if (latest && latest.volume_shares != null) $("market-daily-volume").textContent = `${lotsText(latest.volume_shares)} 張`;
    if (latest) setStatus(ui.historyStatus, `最新日線 ${latest.trade_date || "日期未提供"}；資料來自 ${payload.source || "未提供來源"}。`, "success");
    else setStatus(ui.historyStatus, payload.last_error_code ? `沒有保存的日線可顯示（${payload.last_error_code}）。` : "來源目前沒有可用日線資料。", "warning");
    renderLatestDay();
    const rows = selectRows();
    renderHistoryTable(rows);
    if (state.period === "intraday") {
      renderIntradayChart();
      return;
    }
    ui.intradayUnavailable.hidden = true;
    const complete = rows.filter((row) => numberValue(row.close) !== null);
    state.chartRows = complete;
    state.point = complete.length - 1;
    state.locked = false;
    ui.chartWrap.hidden = complete.length === 0;
    if (complete.length) drawChart();
    else ui.chartReadout.textContent = "來源日線沒有足夠的收盤資料可繪製。";
  }

  async function loadHistory(symbol, market = state.selected?.exchange || "") {
    const id = ++state.historyRequest;
    if (state.historyController) state.historyController.abort();
    const controller = new AbortController();
    state.historyController = controller;
    setStatus(ui.historyStatus, "正在載入來源日線…");
    try {
      const payload = await fetchJson(api.history(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.historyRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.market !== market) return;
      state.history = payload;
      renderHistory();
    } catch (error) {
      if (controller.signal.aborted || id !== state.historyRequest) return;
      if (state.history && state.selected?.symbol === symbol) {
        setStatus(ui.historyStatus, "日線更新失敗；保留上次已載入的歷史資料。", "error");
      } else {
        clearHistoryView(`日線載入失敗（${error.code || "REQUEST_FAILED"}）。`);
        ui.historyDetails.dataset.tone = "error";
      }
    }
  }

  async function loadIntraday(symbol, market = state.selected?.exchange || "", { silent = false } = {}) {
    if (state.intradayPollTimer) {
      window.clearTimeout(state.intradayPollTimer);
      state.intradayPollTimer = null;
    }
    const id = ++state.intradayRequest;
    if (state.intradayController) state.intradayController.abort();
    const controller = new AbortController();
    state.intradayController = controller;
    if (!silent) {
      if (ui.intradayEmptyTitle) ui.intradayEmptyTitle.textContent = "正在讀取已保存分鐘 K";
      if (ui.intradayEmptyMessage) ui.intradayEmptyMessage.textContent = "只讀取同一股票與交易日已收完的資料，不使用最後成交價補 K 線。";
      ui.intradayUnavailable.hidden = false;
      ui.chartWrap.hidden = true;
    }
    try {
      const payload = await fetchJson(api.intradayCandles(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.intradayRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.market !== market) return;
      state.intraday = payload;
      renderIntradayChart();
      if (!document.hidden) state.intradayPollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === symbol && state.selected?.exchange === market && state.period === "intraday") {
          loadIntraday(symbol, market, { silent: true });
        }
      }, 30_000);
    } catch (error) {
      if (controller.signal.aborted || id !== state.intradayRequest) return;
      if (silent) {
        if (!document.hidden) state.intradayPollTimer = window.setTimeout(() => loadIntraday(symbol, market, { silent: true }), retryDelayMs(error, 30));
        return;
      }
      state.intraday = null;
      ui.chartWrap.hidden = true;
      ui.intradayUnavailable.hidden = false;
      if (ui.intradayEmptyTitle) ui.intradayEmptyTitle.textContent = "分鐘量價暫不可用";
      if (ui.intradayEmptyMessage) ui.intradayEmptyMessage.textContent = apiFailureText("分時資料", error);
      ui.chartSource.textContent = `${market} ${symbol} · 分時資料未取得。`;
    }
  }

  function renderIntradayChart() {
    const payload = state.intraday;
    const allRows = Array.isArray(payload?.rows) ? payload.rows : [];
    const span=Number($("chart-span")?.value);
    const end=Date.parse(allRows.at(-1)?.started_at);
    const rows = span && Number.isFinite(end)
      ? allRows.filter(row=>Date.parse(row.started_at)>end-span*60000) : allRows;
    const bars = rows.filter((row) => !row.gap && numberValue(row.close) !== null);
    if (!payload || !bars.length) {
      ui.chartWrap.hidden = true;
      ui.intradayUnavailable.hidden = false;
      if (ui.intradayEmptyTitle) ui.intradayEmptyTitle.textContent = payload?.status === "missing" ? "目前沒有已保存分鐘 K" : "分鐘量價待同步";
      if (ui.intradayEmptyMessage) ui.intradayEmptyMessage.textContent = payload?.message || "此股票目前沒有可顯示的已收完分鐘 OHLCV；不以逐筆報價拼接 K 線。";
      ui.chartSource.textContent = `${state.selected?.exchange || ""} ${state.selected?.symbol || ""} · 分時來源待同步。`;
      ui.chartReadout.textContent = "沒有已保存的分鐘 OHLCV。";
      return;
    }
    ui.intradayUnavailable.hidden = true;
    ui.chartWrap.hidden = false;
    state.chartRows = rows;
    state.point = rows.length - 1;
    state.locked = false;
    const delay = payload.status === "current_session" ? "盤中資料" : payload.status === "stale" ? "盤中資料延遲"
      : payload.status === "closed_session" ? "今日已收盤的保存資料" : "非當日最後保存交易日資料";
    ui.chartSource.textContent = `${payload.market} ${payload.symbol} · ${payload.trade_date} · ${payload.source || "分鐘來源未標示"} · ${delay}截至 ${taipeiTime(payload.data_as_of)} · 擷取 ${taipeiTime(payload.fetched_at)} · 成交量單位 ${payload.volume_unit}`;
    drawIntradayChart();
  }

  function safeNewsUrl(value) {
    try {
      const url = new URL(value);
      const host = url.hostname.toLowerCase();
      const allowed = ["federalreserve.gov", "ecb.europa.eu", "boj.or.jp", "nvidianews.nvidia.com", "investor.nvidia.com", "mopsfin.twse.com.tw", "openapi.twse.com.tw", "tpex.org.tw", "data.gov.tw", "tw.stock.yahoo.com", "legal.yahoo.com"];
      return url.protocol === "https:" && allowed.some((domain) => host === domain || host.endsWith(`.${domain}`)) ? url.href : "";
    } catch { return ""; }
  }

  const chartEventMarker = $("chart-event-marker");
  const chartEventDetail = $("chart-event-detail");
  let chartEvents = [];
  let shownEvent = null;
  function renderChartEvent() {
    if (!chartEventMarker || !chartEventDetail) return;
    const rows=state.chartRows;
    let visible=null;
    if (chartEvents.length && state.period==="intraday" && state.intraday?.trade_date && !ui.chartWrap.hidden) {
      const rect=ui.chart.getBoundingClientRect();
      for (const event of chartEvents) {
        const stamped=Math.floor(Date.parse(event.received_at)/60000);
        const index=rows.findIndex(row=>!row.gap && Math.floor(Date.parse(row.started_at)/60000)===stamped);
        if (index<0) continue;
        const {left,right}=chartPlot(rect.width,rect.height);
        const x=Math.min(right,Math.max(23,left+(index+.5)*(right-left)/rows.length));
        chartEventMarker.style.left=x+"px";
        chartEventMarker.setAttribute("aria-label","查看公告："+event.title);
        visible=event;
        break;
      }
    }
    chartEventMarker.hidden=!visible;
    if (visible?.input_hash!==shownEvent?.input_hash) {
      chartEventDetail.hidden=true;
      chartEventMarker.setAttribute("aria-expanded","false");
    }
    shownEvent=visible;
  }
  document.addEventListener("core:news-intelligence",event=>{
    chartEvents=event.detail?.symbol===state.selected?.symbol ? event.detail?.chart_events || [] : [];
    renderChartEvent();
  });
  chartEventMarker?.addEventListener("click",()=>{
    if (!shownEvent || !chartEventDetail) return;
    const show=chartEventDetail.hidden;
    chartEventDetail.hidden=!show;
    chartEventMarker.setAttribute("aria-expanded",String(show));
    if (!show) return;
    const event=shownEvent;
    const title=document.createElement("strong");
    title.textContent=event.title;
    const source=document.createElement("a");
    const url=safeNewsUrl(event.url);
    if (url) {
      source.href=url; source.textContent="官方來源"; source.target="_blank"; source.rel="noopener noreferrer";
    }
    const detail=document.createElement("p");
    const direction=event.direction_score==null ? "待確認" : event.direction_score>0 ? "正向" : event.direction_score<0 ? "負向" : "中性";
    detail.textContent="個股直接相關｜"+(event.event_impact==="financial_release" ? "財務發布" : "重要營運")+
      "｜方向"+direction+"｜發布 "+(event.published_at ? taipeiTime(event.published_at) : "未提供")+
      "｜取得 "+taipeiTime(event.received_at);
    const facts=document.createElement("p");
    facts.textContent=(event.financial_facts || []).map(fact=>fact.evidence).filter(Boolean).join("、") ||
      (event.facts?.revenue_thousand_twd ? "營收 "+event.facts.revenue_thousand_twd+" 仟元" : "尚無可核對的結構化數值");
    const reaction=document.createElement("p");
    const observed=Object.entries(event.reactions || {}).filter(([,row])=>row?.return_from_receipt!=null)
      .map(([minutes,row])=>minutes+" 分 "+(Number(row.return_from_receipt)*100).toFixed(2)+"%");
    reaction.textContent=observed.length ? "取得後價格變動（同期觀測） "+observed.join("、") : "尚無可配對的價格反應";
    chartEventDetail.replaceChildren(title,detail,facts,reaction,...(url ? [source] : []));
  });

  function newsCategoryLabel(category, relationStatus) {
    if (category === "company_announcement") return "個股重大訊息";
    if (relationStatus === "unconfirmed") return "待確認關聯";
    if (relationStatus === "direct") return "個股直接相關";
    if (relationStatus === "industry") return "產業間接影響";
    if (relationStatus === "relevant") return "全球市場背景";
    return ({
      supply_chain_ai: "AI 供應鏈", monetary_policy: "貨幣政策", policy_schedule: "政策會議資訊",
      central_bank_speech: "央行演說", economic_data: "經濟統計",
      yahoo_stock_news: "個股直接相關", industry_news: "產業間接影響",
    })[category] || "跨市場消息";
  }

  function describeNewsWeights(w) {
    if (!w) return null;
    if (w.coverage !== "usable") return {
      label:"新聞方向待確認", detail:"缺少可核對的最新來源。", reason:"暫不計分，資料缺漏不代表中性。"
    };
    const label = !w.active_stories ? "方向待確認" : w.positive && w.negative ? "多空並存"
      : w.positive ? "偏多" : "偏空";
    const counts = `近 7 日 · ${w.announcements} 件公告 · ${w.active_stories} 件有方向`;
    const reason = w.active_stories
      ? `正向 ${w.positive.toPrecision(3)}、負向 ${w.negative.toPrecision(3)}。分數表示證據強度，不能換算成上漲機率。`
      : "沒有足夠證據判定方向。只有標題、申報索引或單一營收數字均不直接計分。";
    const coverage = w.twse_covered ? "" : "上市公告來源未更新，涵蓋不完整。";
    return {label,detail:counts,reason:`${coverage}${reason} 同一事件只計一次，依公司關聯、事件重要性與發布時間加權，盤後每 24 小時權重減半。另有 ${w.structured_stories} 件可用的總經或營收數據，分開研究。評估於 ${taipeiTime(w.as_of)}。`};
  }

  function renderNews(payload) {
    const weightSummary=describeNewsWeights(payload.news_intelligence?.weights);
    document.dispatchEvent(new CustomEvent("core:news-intelligence",{detail:payload.news_intelligence ?
      {...payload.news_intelligence,symbol:payload.symbol,instrumentName:payload.instrument_name,weightSummary} : null}));
    const evaluation = payload.evaluation || {};
    const newsEvaluation = evaluation.news || {};
    const entryResult = (evaluation.entry || {}).result || {};
    const label = payload.overall_sentiment || "待確認";
    const eventCount = Number.isSafeInteger(payload.unique_event_count) ? payload.unique_event_count : 0;
    const evidence = payload.evidence_strength || (eventCount ? "弱" : "不足");
    const directCount = Number.isSafeInteger(payload.direct_count) ? payload.direct_count : 0;
    const industryCount = Number.isSafeInteger(payload.industry_count) ? payload.industry_count : 0;
    const labelWithEvidence = `${label}｜${eventCount} 件（直接 ${directCount}、間接 ${industryCount}）｜證據${evidence}`;
    const evidenceMeta = payload.news_evidence || {};
    const marketLabel = payload.market === "TPEX" ? "上櫃" : payload.market === "TWSE" ? "上市" : "市場未確認";
    const stockContext = `${payload.symbol || ""} ${payload.instrument_name || ""}｜${marketLabel} · ${payload.industry || "產業資料不足"}｜近 ${payload.period_days || 7} 日`;
    ui.newsOverallLabel.textContent = labelWithEvidence;
    const evaluationStamp = newsEvaluation.evaluated_at
      ? `新聞評估 v${newsEvaluation.version || 0} · 計算 ${newsEvaluation.calculation_count || 0} 次 · 資料截至 ${taipeiTime(newsEvaluation.data_as_of)} · 評估 ${taipeiTime(newsEvaluation.evaluated_at)}`
      : "新聞評估：待評估";
    const staleText = newsEvaluation.stale ? (payload.readonly_acceptance
      ? "；唯讀驗收：顯示上一版結果，未啟動背景重算" : "；顯示上一版結果，已有新資料，背景重算中") : "";
    ui.newsOverallReason.textContent = `${stockContext}｜${payload.overall_explanation || "尚無可追溯的個股新聞判讀。"}｜${evaluationStamp}${staleText}`;
    ui.newsOverviewSentiment.textContent = labelWithEvidence;
    ui.newsOverviewReason.textContent = `${stockContext}｜${payload.overall_explanation || "尚無可追溯的個股新聞判讀。"}｜${evaluationStamp}${staleText}`;
    ui.newsOverviewEvidenceLabel.textContent = `新聞證據：${evidenceMeta.level || evidence}｜點開查看理由`;
    ui.newsOverviewEvidenceReason.textContent = evidenceMeta.reason || "近七日沒有與本股有明確關聯且含原文支持句的事件；資料不足不代表中性。";
    const currentNews=(payload.news_intelligence?.events || [])
      .filter(item=>item.relation==="direct" || item.relation==="supply_chain");
    const directNews=currentNews.find(item=>item.relation==="direct");
    if (weightSummary) {
      ui.newsOverviewSentiment.textContent = weightSummary.label;
      ui.newsOverviewReason.textContent = weightSummary.detail;
      ui.newsOverviewEvidenceLabel.textContent = "新聞如何加權";
      ui.newsOverviewEvidenceReason.textContent = weightSummary.reason;
    } else if (payload.news_intelligence?.sources?.length) {
      ui.newsOverviewSentiment.textContent = currentNews.length ? `已保存 ${currentNews.length} 件關聯事件` : "本股方向待確認";
      ui.newsOverviewReason.textContent = directNews?.title || "目前無可顯示的本股官方事件。";
      ui.newsOverviewEvidenceLabel.textContent = "查閱前期判讀依據";
    }
    ui.newsEvidenceLabel.textContent = `新聞證據：${evidenceMeta.level || evidence}｜直接 ${directCount} 件、產業間接 ${industryCount} 件｜查看判定方式`;
    ui.newsEvidenceReason.textContent = evidenceMeta.reason || "近七日沒有與本股有明確關聯且含原文支持句的事件；資料不足不代表中性。";
    ui.newsSyncStatus.textContent = payload.latest_successful_sync_at
      ? `最近成功同步時間：${taipeiTime(payload.latest_successful_sync_at)}（台北時間）`
      : "最近成功同步時間：尚未同步";
    if (payload.readonly_acceptance) {
      ui.newsSyncStatus.textContent += " · 原有 MySQL 快取";
    } else if (payload.yahoo_sync_status === "queued" || payload.yahoo_sync_status === "running") {
      ui.newsSyncStatus.textContent += " · Yahoo 個股新聞背景更新中";
    } else if (payload.yahoo_sync_status === "failed") {
      ui.newsSyncStatus.textContent += " · Yahoo 個股 RSS 更新失敗，保留已取得內容";
    }

    const failedSources = (payload.sources || []).filter((source) => source.last_error_code);
    ui.newsErrorStatus.hidden = failedSources.length === 0;
    ui.newsErrorStatus.textContent = failedSources.length
      ? `${failedSources.map((source) => `${source.name} 更新失敗（${source.last_error_code}）`).join("；")}；保留上次成功同步的新聞。`
      : "";

    ui.newsSourceStatus.replaceChildren();
    (payload.sources || []).forEach((source) => {
      const pill = document.createElement("span");
      pill.className = "news-source-pill";
      const name = document.createElement("strong");
      name.textContent = source.name;
      const state = document.createElement("span");
      if (payload.readonly_acceptance) {
        state.textContent = source.last_success_at ? `唯讀：最近成功 ${taipeiTime(source.last_success_at)}` : "唯讀：尚無已保存同步紀錄";
      } else if (source.key === "yahoo-stock-rss" && (source.status === "queued" || source.status === "running")) {
        state.textContent = "依目前選股排入背景擷取";
      } else if (source.last_success_at) {
        state.textContent = `最近成功 ${taipeiTime(source.last_success_at)} · 新增 ${integerText(source.last_inserted_count || 0)}`;
      } else if (source.last_error_code) {
        state.textContent = `尚無成功資料 · ${source.last_error_code}`;
      } else state.textContent = "排程等待中";
      const linkUrl = safeNewsUrl(source.landing_url);
      pill.append(name, state);
      if (linkUrl) {
        const link = document.createElement("a");
        link.href = linkUrl;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "來源／條款";
        pill.append(link);
      }
      ui.newsSourceStatus.append(pill);
    });
    if (!(payload.sources || []).length) {
      const pendingSource = document.createElement("span");
      pendingSource.className = "news-source-pill";
      pendingSource.textContent = "來源同步狀態將隨首次評估載入";
      ui.newsSourceStatus.append(pendingSource);
    }

    ui.newsFeed.replaceChildren();
    const evaluationPending = ["queued", "running"].includes(newsEvaluation.status);
    if ((payload.yahoo_sync_pending || evaluationPending)
      && state.selected?.symbol === payload.symbol && state.selected?.exchange === payload.market) {
      if (state.newsPollTimer) window.clearTimeout(state.newsPollTimer);
      state.newsPollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === payload.symbol && state.selected?.exchange === payload.market) {
          loadNews(payload.symbol, { silent: true });
        }
      }, 2500);
    }
    const fingerprints=new Set((payload.news_intelligence?.events || []).filter(item=>item.published_at)
      .map(item=>`${item.title.trim()}|${Date.parse(item.published_at)}`));
    const articles=(payload.results || []).filter(item=>!fingerprints.has(
      `${(item.title || "").trim()}|${Date.parse(item.published_at)}`));
    if (!articles.length) {
      const empty = document.createElement("p");
      empty.className = "news-empty";
      empty.textContent = payload.overall_sentiment === "待確認"
        ? "近七日無可判讀事件。新聞不足不代表中性；背景工作會依來源排程同步。"
        : "目前沒有已同步的新聞。背景工作會依來源排程重試；尚未取得的內容不以示範新聞代替。";
      ui.newsFeed.append(empty);
      return;
    }
    articles.forEach((item) => {
      const card = document.createElement("article");
      card.className = "news-card";
      const heading = document.createElement("div");
      heading.className = "news-card-heading";
      const title = document.createElement("h3");
      title.textContent = item.title || "未提供標題";
      const category = document.createElement("span");
      category.className = "news-category";
      category.textContent = newsCategoryLabel(item.category, item.relation_status);
      heading.append(title, category);

      const metadata = document.createElement("div");
      metadata.className = "news-meta";
      const published = document.createElement("time");
      published.dateTime = item.published_at || "";
      published.textContent = `新聞發布時間：${taipeiTime(item.published_at)}（台北時間）`;
      const sourceNames = document.createElement("span");
      sourceNames.textContent = `來源：${(item.sources || []).map((source) => source.publisher && source.publisher !== source.name
        ? `${source.name}（供稿：${source.publisher}）` : source.name).join("、") || "未提供"}`;
      metadata.append(published, sourceNames);
      if (item.first_seen_at) {
        const firstSeen = document.createElement("span");
        firstSeen.textContent = `首次取得：${taipeiTime(item.first_seen_at)}（台北時間）`;
        metadata.append(firstSeen);
      }

      const links = document.createElement("div");
      links.className = "news-source-links";
      (item.sources || []).forEach((source) => {
        const url = safeNewsUrl(source.url);
        if (!url) return;
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.textContent = item.category === "company_announcement"
          ? `${source.name}｜查看官方每日彙總檔（檔案每日更新）`
          : `${source.name}｜${source.title || item.title}｜閱讀原文`;
        links.append(anchor);
      });

      const summary = document.createElement("p");
      summary.className = "news-summary";
      summary.textContent = item.summary_zh || "來源沒有提供足以整理的摘要，請閱讀原文。";

      const impact = document.createElement("div");
      impact.className = "news-impact";
      impact.dataset.status = item.relation_status || "insufficient";
      const impactTitle = document.createElement("strong");
      const confidence = item.confidence ? ` · 新聞方向信心${item.confidence}` : "";
      impactTitle.textContent = `${item.sentiment || "待確認"}${confidence}`;
      const reason = document.createElement("p");
      const claimStatus = item.claim_status ? `聲明：${({ reported: "報導內容待核實", confirmed: "內文稱已簽約", outlook: "公司前瞻展望", rumour: "市場傳聞待確認", denied: "公司否認／澄清" })[item.claim_status] || item.claim_status}。` : "";
      reason.textContent = `${claimStatus}${item.reason || "目前沒有可追溯的本股判讀理由。"}`;
      impact.append(impactTitle, reason);

      const evidence = item.evidence || {};
      const evidenceDetails = document.createElement("details");
      evidenceDetails.className = "indicator-detail event-evidence-detail";
      const evidenceSummary = document.createElement("summary");
      evidenceSummary.textContent = `新聞證據：${evidence.level || "不足"}｜${evidence.claim_label || "待確認"}`;
      evidenceDetails.append(evidenceSummary);
      const evidenceLines = [
        `公司／關聯：${evidence.company || payload.instrument_name || payload.symbol || "待確認"}；事件：${evidence.event_time || "事件時間未載明"}`,
        `原文角色：${evidence.source_role || "來源未確認"}；發布者：${evidence.source_name || sourceNames.textContent.replace(/^來源：/, "")}`,
        `原文支持句：${evidence.supporting_sentence || "目前取得內容沒有可引用的獨立支持句。"}`,
        `證據判定：${evidence.level_reason || "來源內容或個股關聯不足，暫緩方向評級。"}`,
        `個股影響：${evidence.impact || item.sentiment || "待確認"}；期間：${evidence.impact_period || item.impact_period || "未載明"}`,
        `判讀理由：${evidence.impact_reason || item.reason || "尚無可追溯的個股傳導理由。"}`,
        ...(evidence.decision_status ? [`事件階段：${evidence.decision_status} ${evidence.production_status || ""}`] : []),
        ...(evidence.long_term_impact ? [`長期營運影響：${evidence.long_term_impact}`] : []),
      ];
      evidenceLines.forEach((line) => {
        const paragraph = document.createElement("p");
        paragraph.textContent = line;
        evidenceDetails.append(paragraph);
      });

      const entryConfidence = document.createElement("details");
      entryConfidence.className = "indicator-detail event-entry-confidence";
      const entrySummary = document.createElement("summary");
      entrySummary.textContent = `短線進場信心：${entryResult.confidence || "待驗證"}`;
      const entryReason = document.createElement("p");
      entryReason.textContent = entryResult.confidence_reason
        || "短線信心依量價與同期間樣本外驗證；新聞情緒及標題本身不會提高進場信心。";
      entryConfidence.append(entrySummary, entryReason);

      card.append(heading, metadata, links, summary, impact, evidenceDetails, entryConfidence);
      ui.newsFeed.append(card);
    });
  }

  async function loadNews(symbol, { silent = false } = {}) {
    const market = state.selected?.symbol === symbol ? state.selected.exchange : "";
    if (state.newsPollTimer) {
      window.clearTimeout(state.newsPollTimer);
      state.newsPollTimer = null;
    }
    const id = ++state.newsRequest;
    if (state.newsController) state.newsController.abort();
    const controller = new AbortController();
    state.newsController = controller;
    if (!silent) {
    document.dispatchEvent(new CustomEvent("core:news-intelligence",{detail:null}));
    ui.newsOverallLabel.textContent = "載入中";
    ui.newsOverallReason.textContent = "正在讀取已保存的新聞與分析。";
    ui.newsOverviewSentiment.textContent = "載入中";
    ui.newsOverviewReason.textContent = "正依所選股票更新新聞情緒。";
    ui.newsSyncStatus.textContent = "最近成功同步時間：讀取中";
    ui.newsErrorStatus.hidden = true;
    ui.newsFeed.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "news-empty";
    loading.textContent = "正在載入已保存新聞。";
    ui.newsFeed.append(loading);
    }
    try {
      const payload = await fetchJson(api.news(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.newsRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.market !== market) return;
      renderNews(payload);
    } catch (error) {
      if (controller.signal.aborted || id !== state.newsRequest) return;
      const retryDelay = retryDelayMs(error);
      if (silent) {
        if (!document.hidden) state.newsPollTimer = window.setTimeout(() => loadNews(symbol, { silent: true }), retryDelay);
        return;
      }
      ui.newsOverallLabel.textContent = "資料暫不可用";
      ui.newsOverallReason.textContent = apiFailureText("新聞", error);
      ui.newsOverviewSentiment.textContent = "資料暫不可用";
      ui.newsOverviewReason.textContent = apiFailureText("新聞", error) + " 行情報價與歷史圖獨立運作。";
      ui.newsSyncStatus.textContent = error instanceof ApiFailure && error.code === "RATE_LIMITED"
        ? `查詢受限；${error.retryAfter || "稍後"} 秒後自動重試。`
        : "最近成功同步時間：請稍後重試";
      ui.newsFeed.replaceChildren();
      const failure = document.createElement("p");
      failure.className = "news-empty";
      failure.textContent = apiFailureText("新聞", error) + " 背景同步不會改動行情服務。";
      ui.newsFeed.append(failure);
      if (!document.hidden) state.newsPollTimer = window.setTimeout(() => loadNews(symbol, { silent: true }), retryDelay);
    }
  }

  function renderEntry(payload) {
    const meta = payload.evaluation || {};
    const result = meta.result || {};
    const sync = payload.sync || {};
    const savedSessionRating = result.last_session_rating ? "｜最近交易日 " + result.last_session_rating : "";
    const ratingTitle = result.rating || (result.status ? result.status + savedSessionRating
      : (meta.status === "queued" || meta.status === "running" ? "待評估" : "暫不評級"));
    if (ui.entryTitle) ui.entryTitle.textContent = ratingTitle;
    if (ui.entryGradeTrack) {
      const grade = result.rating || result.last_session_rating || "";
      const gradeContext = result.rating ? "綜合評級" : result.last_session_rating ? "最近交易日綜合參考" : "五級進場模型";
      ui.entryGradeTrack.setAttribute("aria-label", grade ? `${gradeContext}：${grade}` : `${gradeContext}：暫不評級`);
      Array.from(ui.entryGradeTrack.children || []).forEach((step) => {
        const active = Boolean(grade) && step.textContent.trim() === grade;
        if (active) {
          step.dataset.active = "true";
          step.setAttribute("aria-current", "true");
        } else {
          delete step.dataset.active;
          step.removeAttribute("aria-current");
        }
      });
    }
    if (ui.entryExplainer) {
      const reasons = result.reasons || [];
      const composite = result.composite || {};
      const baseCode = composite.base_rating_code ?? result.base_rating_code;
      const finalRating = result.rating || result.last_session_rating || composite.rating;
      const gradeTrace = baseCode ? `起評 ${baseCode} 級（${composite.base_rating || result.base_rating}）；${composite.adjustment_reason || result.adjustment_reason || "無規則異動"}；最終 ${finalRating || "暫不評級"}。` : "";
      ui.entryExplainer.textContent = [gradeTrace, ...reasons].filter(Boolean).join(" ")
        || (result.missing || ["等待背景工作取得分鐘資料。"]).join("；");
    }
    if (ui.entryRisk) {
      const risk = result.main_risks || [];
      ui.entryRisk.textContent = "續跌風險：" + (result.continuation_risk || "待資料") + (risk.length ? "｜" + risk.join(" ") : "");
    }
    const preliminary = result.preliminary_rating || result.preliminary_last_session_rating;
    if (ui.entryPreliminary) ui.entryPreliminary.textContent = "個股量價暫估："
      + (preliminary || result.preliminary_status || "資料不足")
      + (result.preliminary_rating ? "（盤中）" : result.preliminary_last_session_rating ? "（最近交易日參考）" : "");
    const marketFactor = result.market || {};
    if (ui.entryMarketFactor) ui.entryMarketFactor.textContent = "大盤基準："
      + (marketFactor.reason || ((marketFactor.missing || []).join("；") || "指數分鐘資料待更新"));
    const institutionFactor = result.institutions || {};
    if (ui.entryInstitutionFactor) ui.entryInstitutionFactor.textContent = "法人實績："
      + (institutionFactor.reason || ((institutionFactor.missing || []).join("；") || "正式盤後資料待更新"))
      + (institutionFactor.release_status === "today_after_close_pending" ? "（今日盤後資料待公布）" : "");
    const metrics = result.metrics || {};
    if (ui.marketSameTimeRatio) ui.marketSameTimeRatio.textContent = metrics.same_time_volume_ratio == null
      ? "缺少足量歷史同時段日量"
      : `${Number.isFinite(Number(metrics.same_time_volume_ratio)) ? Number(metrics.same_time_volume_ratio).toFixed(2) : "資料錯誤"} 倍（個股分鐘量；資料截至 ${taipeiTime(result.data_as_of)}）`;
    if (ui.marketInstitutionalSummary) ui.marketInstitutionalSummary.textContent = institutionFactor.reason
      || ((institutionFactor.missing || []).join("；") || "尚無已保存法人資料");
    if (ui.marketInstitutionalDate) ui.marketInstitutionalDate.textContent = institutionFactor.latest_trade_date
      ? `${institutionFactor.latest_trade_date}（最近已公布交易日）`
      : "官方最近發布日期待同步";
    if (ui.marketIndexSummary) ui.marketIndexSummary.textContent = marketFactor.reason
      || ((marketFactor.missing || []).join("；") || "未取得同時段市場指數");
    const newsFactor = result.news_signal || {};
    if (ui.entryNewsFactor) ui.entryNewsFactor.textContent = "新聞因素："
      + (newsFactor.reason || ((newsFactor.missing || []).join("；") || "沒有符合條件的已保存短期個股事件"));
    const composite = result.composite || {};
    const compositeBacktest = result.composite_backtest || {};
    const capTrace = (composite.risk_cap_effects || result.risk_cap_effects || [])
      .map((item) => `${item.name}${item.affected ? `已影響（${item.from_code}→${item.to_code}）` : "已檢查，未改變級別"}`).join("；");
    const newsConflictText = composite.news_conflict ? "新聞多空並存：不因新聞分歧上調；" : "";
    if (ui.entryCompositeValidation) ui.entryCompositeValidation.textContent = [
      "綜合規則 " + (composite.rules_version || result.composite_rules_version || result.rules_version || "entry-composite-v3") + "；信心：" + (composite.confidence || result.confidence || "待驗證") + "。",
      newsConflictText + (composite.cross_factor_conflict ? "跨因子方向相反；普通級上限" : "") + (capTrace ? "；風險上限：" + capTrace : ""),
      "同批歷史比較：" + (compositeBacktest.status || "未驗證") + "，樣本 " + (compositeBacktest.sample_count || 0) + "；" + (compositeBacktest.reason || "尚無可用的樣本外驗證資料。"),
      (composite.missing || []).length ? "缺項：" + composite.missing.join("、") : "分數是可追溯規則暫估，不是上漲機率。",
    ].join(" ");
    if (ui.entryConfidenceLabel) ui.entryConfidenceLabel.textContent = "進場信心：" + (result.confidence || "待驗證") + "｜點開查看依據";
    if (ui.entryConfidenceReason) ui.entryConfidenceReason.textContent = result.confidence_reason
      || "缺少相近條件、時間向前的樣本外驗證；不提供上漲機率。";
    const evaluated = meta.evaluated_at ? taipeiTime(meta.evaluated_at) : "待計算";
    const dataAsOf = result.data_as_of || meta.data_as_of;
    if (ui.analysisAsof) {
      ui.analysisAsof.textContent = "進場評估 v" + (meta.version || 0) + " · 計算 " + (meta.calculation_count || 0)
        + " 次 · 評估 " + evaluated + " · 分鐘資料截至 " + taipeiTime(dataAsOf);
    }
    if (ui.entryModelStatusTitle) ui.entryModelStatusTitle.textContent = result.rating || (result.status ? result.status + savedSessionRating : "待取得完整分鐘K");
    if (ui.entryModelStatusText) {
      const missing = result.missing || [];
      ui.entryModelStatusText.textContent = (result.market_state || "最近有效日盤資料")
        + "；同步 " + (sync.status || "等待中") + "，保存 " + integerText(sync.row_count || 0) + " 根完成K（" + (sync.volume_unit || "張") + "）"
        + (sync.historical_fetched_at ? "；歷史同步 " + taipeiTime(sync.historical_fetched_at) : "")
        + (sync.intraday_fetched_at ? "；盤中同步 " + taipeiTime(sync.intraday_fetched_at) : "")
        + (missing.length ? "；缺項：" + missing.join("、") : "");
    }
    if (ui.entryContinuationTitle) ui.entryContinuationTitle.textContent = "續跌風險：" + (result.continuation_risk || "待資料");
    if (ui.entryContinuationText) ui.entryContinuationText.textContent = result.invalidation
      || "放量跌破近20根低點且連續收低時，評級上限降至不推薦。";

    const backtest = result.backtest || {};
    const levelName = result.rating || result.last_session_rating;
    const level = levelName && backtest.levels ? backtest.levels[levelName] : null;
    const training = (level && level.training) || {};
    const oos = (level && level.out_of_sample) || {};
    const percent = (value) => value === null || value === undefined ? "—" : (Number(value) * 100).toFixed(2) + "%";
    const period = (value) => value && value.from ? value.from + " 至 " + value.to : "無樣本";
    const backtestText = [
      "固定規則 " + (backtest.rules_version || result.rules_version || "minute-entry-v1") + "；訊號 " + (backtest.signal_time || "10:30") + "，下一根可成交K開盤進場，持有 " + (backtest.holding_assumption || "30 根有效分鐘K") + "。",
      "訓練 " + (backtest.training_count || 0) + " 筆（" + period(backtest.training_period) + "）；樣本外 " + (backtest.out_of_sample_count || 0) + " 筆（" + period(backtest.out_of_sample_period) + "）。",
      "本級訓練 n=" + (training.count || 0) + "；樣本外 n=" + (oos.count || 0) + "，平均報酬 " + percent(oos.mean_return) + "，平均最大不利幅度 " + percent(oos.mean_max_adverse) + "，最差 " + percent(oos.worst_max_adverse) + "。"
    ];
    if (ui.entryValidationSummary) ui.entryValidationSummary.textContent = backtestText.join(" ");
  }

  function renderHoldings(payload) {
    if (!payload) {
      if (ui.holdingOverviewStatus) ui.holdingOverviewStatus.textContent = "待評估";
      if (ui.holdingOverviewReason) ui.holdingOverviewReason.textContent = "正在讀取所選股票已保存日線與官方基本面資料。";
      if (ui.holdingShortTitle) ui.holdingShortTitle.textContent = "待評估";
      if (ui.holdingShortSummary) ui.holdingShortSummary.textContent = "讀取所選股票已保存資料。";
      if (ui.holdingShortReturn) ui.holdingShortReturn.textContent = "—";
      if (ui.holdingShortVolume) ui.holdingShortVolume.textContent = "—";
      if (ui.holdingShortNews) ui.holdingShortNews.textContent = "—";
      if (ui.holdingShortInstitutional) ui.holdingShortInstitutional.textContent = "—";
      if (ui.holdingShortDate) ui.holdingShortDate.textContent = "—";
      if (ui.holdingShortReasons) ui.holdingShortReasons.textContent = "資料載入中。";
      if (ui.holdingShortRisks) ui.holdingShortRisks.textContent = "風險與失效條件載入中。";
      if (ui.holdingLongTitle) ui.holdingLongTitle.textContent = "等待官方資料";
      if (ui.holdingLongSummary) ui.holdingLongSummary.textContent = "以市場＋股票代碼讀取資料庫快照。";
      if (ui.holdingLongRevenue) ui.holdingLongRevenue.textContent = "—";
      if (ui.holdingLongProfit) ui.holdingLongProfit.textContent = "—";
      if (ui.holdingLongValuation) ui.holdingLongValuation.textContent = "—";
      if (ui.holdingLongDividend) ui.holdingLongDividend.textContent = "—";
      if (ui.holdingLongDate) ui.holdingLongDate.textContent = "—";
      if (ui.holdingLongReasons) ui.holdingLongReasons.textContent = "資料載入中。";
      if (ui.holdingLongRisks) ui.holdingLongRisks.textContent = "風險與重新評估條件載入中。";
      if (ui.holdingLongSources) ui.holdingLongSources.replaceChildren();
      if (ui.holdingDipTitle) ui.holdingDipTitle.textContent = "等待日線資料";
      if (ui.holdingDipSummary) ui.holdingDipSummary.textContent = "低接觀察與盤中評級分開計算。";
      if (ui.holdingDipLookback) ui.holdingDipLookback.textContent = "—";
      if (ui.holdingDipDrawdown) ui.holdingDipDrawdown.textContent = "—";
      if (ui.holdingDipDate) ui.holdingDipDate.textContent = "—";
      if (ui.holdingDipReasons) ui.holdingDipReasons.textContent = "資料載入中。";
      if (ui.holdingDipRisks) ui.holdingDipRisks.textContent = "風險與失效條件載入中。";
      return;
    }
    state.holdings = payload;
    const shortTerm = payload.short_term || {};
    const longTerm = payload.long_term || {};
    const dip = payload.dip_buy || {};
    const stock = `${payload.symbol || ""} ${payload.instrument_name || ""} · ${payload.exchange || "市場未確認"}`;
    const missingText = (items) => items?.length ? `；缺項：${items.join("、")}` : "";
    if (ui.holdingOverviewStatus) ui.holdingOverviewStatus.textContent = shortTerm.status || "資料不足";
    if (ui.holdingOverviewReason) ui.holdingOverviewReason.textContent = `${stock} · ${shortTerm.period || "1–5 個交易日"} · 基準 ${shortTerm.data_as_of || "—"}｜${shortTerm.reasons?.[0] || "資料不足"}`;
    if (ui.holdingShortTitle) ui.holdingShortTitle.textContent = shortTerm.status || "資料不足";
    if (ui.holdingShortSummary) ui.holdingShortSummary.textContent = `${stock} · ${shortTerm.period || "1–5 個交易日"} · 規則 ${shortTerm.rules_version || "—"} · 評估 ${taipeiTime(shortTerm.evaluated_at)}`;
    if (ui.holdingShortReturn) ui.holdingShortReturn.textContent = shortTerm.five_day_return_pct == null ? "缺資料" : `${shortTerm.five_day_return_pct}%`;
    if (ui.holdingShortVolume) ui.holdingShortVolume.textContent = shortTerm.same_day_volume_ratio == null ? "缺資料" : `${shortTerm.same_day_volume_ratio} 倍`;
    if (ui.holdingShortNews) ui.holdingShortNews.textContent = shortTerm.news || "待同步";
    if (ui.holdingShortInstitutional) ui.holdingShortInstitutional.textContent = shortTerm.institutional || "待同步";
    if (ui.holdingShortDate) ui.holdingShortDate.textContent = `${shortTerm.data_as_of || "—"} · ${shortTerm.source || "來源未提供"}`;
    if (ui.holdingShortReasons) ui.holdingShortReasons.textContent = `判讀：${(shortTerm.reasons || []).join("；") || "資料不足"}${missingText(shortTerm.missing)}`;
    if (ui.holdingShortRisks) ui.holdingShortRisks.textContent = `風險：${(shortTerm.risks || []).join("；") || "未觸發規則風險"}｜失效條件：${shortTerm.invalidation || "資料不足"}`;

    const monthly = longTerm.monthly_revenue || {};
    const profit = longTerm.profit || {};
    const latestProfit = (profit.periods || [])[0] || {};
    const valuation = longTerm.valuation || {};
    const dividend = longTerm.dividend || {};
    const amount = (value) => value == null ? "缺資料" : `${grouped(value, 2)} 千元`;
    if (ui.holdingLongTitle) ui.holdingLongTitle.textContent = longTerm.status || "資料不足";
    if (ui.holdingLongSummary) ui.holdingLongSummary.textContent = `${stock} · ${longTerm.period || "6–12 個月"} · ${longTerm.target || "不提供未驗證目標價"} · 同步 ${taipeiTime(payload.fundamental_sync?.last_success_at)}`;
    if (ui.holdingLongRevenue) ui.holdingLongRevenue.textContent = monthly.period
      ? `${monthly.period} · ${amount(monthly.revenue_thousand_twd)} · 年增 ${Number.isFinite(Number(monthly.year_over_year_pct)) ? Number(monthly.year_over_year_pct).toFixed(2) : "未提供"}%`
      : "未取得";
    if (ui.holdingLongProfit) ui.holdingLongProfit.textContent = latestProfit.period
      ? `${latestProfit.period}${latestProfit.period_basis === "year_to_date" ? " 年初至今累計" : ""} · 淨利 ${amount(latestProfit.net_income_thousand_twd)} · EPS ${Number.isFinite(Number(latestProfit.eps_twd)) ? Number(latestProfit.eps_twd).toFixed(2) : "未提供"} 元`
      : "未取得";
    if (ui.holdingLongValuation) ui.holdingLongValuation.textContent = valuation.date
      ? `${valuation.date} · PE ${Number.isFinite(Number(valuation.pe)) ? Number(valuation.pe).toFixed(2) : "未提供"} · PB ${Number.isFinite(Number(valuation.pb)) ? Number(valuation.pb).toFixed(2) : "未提供"} · 殖利率 ${Number.isFinite(Number(valuation.dividend_yield_pct)) ? Number(valuation.dividend_yield_pct).toFixed(2) : "未提供"}%`
      : "未取得";
    if (ui.holdingLongDividend) ui.holdingLongDividend.textContent = dividend.source_date
      ? `${dividend.fiscal_year_roc ? `民國 ${dividend.fiscal_year_roc} 年` : "來源未標年度"} · ${Number.isFinite(Number(dividend.cash_dividend_twd_per_share)) ? Number(dividend.cash_dividend_twd_per_share).toFixed(2) : "未提供"} 元／股${dividend.proposal_status ? ` · ${dividend.proposal_status}` : ""} · 資料 ${dividend.source_date}`
      : "未取得";
    if (ui.holdingLongDate) ui.holdingLongDate.textContent = `${longTerm.data_as_of || "—"} · ${taipeiTime(longTerm.fetched_at)}`;
    if (ui.holdingLongReasons) ui.holdingLongReasons.textContent = `理由：${(longTerm.reasons || []).join("；") || "缺少已保存的官方資料"}${missingText(longTerm.missing)}`;
    if (ui.holdingLongRisks) ui.holdingLongRisks.textContent = `風險：${(longTerm.risks || []).join("；")}｜重新評估：${longTerm.invalidation || "資料更新後再評估"}`;
    if (ui.holdingLongSources) {
      ui.holdingLongSources.replaceChildren();
      Object.entries(longTerm.source_urls || {}).forEach(([key, value]) => {
        const url = safeNewsUrl(value);
        if (!url) return;
        const link = document.createElement("a");
        link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer";
        link.textContent = `${({ monthly_revenue: "官方月營收", profit: "官方累計損益", valuation: "交易所估值", dividend: "官方股利" })[key] || "官方來源"}（${longTerm.source_dates?.[key] || "日期未提供"}）`;
        ui.holdingLongSources.append(link);
      });
    }

    if (ui.holdingDipTitle) ui.holdingDipTitle.textContent = dip.status || "資料不足";
    if (ui.holdingDipSummary) ui.holdingDipSummary.textContent = `${stock} · ${dip.period || "每日收盤後評估"} · 規則 ${dip.rules_version || "—"} · 評估 ${taipeiTime(dip.evaluated_at)}`;
    if (ui.holdingDipLookback) ui.holdingDipLookback.textContent = dip.lookback_sessions ? `${dip.lookback_sessions} 個交易日` : "至少 20 個交易日";
    if (ui.holdingDipDrawdown) ui.holdingDipDrawdown.textContent = dip.drawdown_pct == null ? "缺資料" : `${dip.drawdown_pct}%`;
    if (ui.holdingDipDate) ui.holdingDipDate.textContent = dip.data_as_of || "—";
    if (ui.holdingDipReasons) ui.holdingDipReasons.textContent = `判讀：${(dip.reasons || []).join("；") || "資料不足"}${missingText(dip.missing)}`;
    if (ui.holdingDipRisks) ui.holdingDipRisks.textContent = `風險：${(dip.risks || []).join("；")}｜失效條件：${dip.invalidation || "資料不足"}`;
  }

  async function loadHoldings(symbol, market, { silent = false } = {}) {
    if (state.holdingsPollTimer) {
      window.clearTimeout(state.holdingsPollTimer);
      state.holdingsPollTimer = null;
    }
    const id = ++state.holdingsRequest;
    if (state.holdingsController) state.holdingsController.abort();
    const controller = new AbortController();
    state.holdingsController = controller;
    if (!silent) renderHoldings(null);
    try {
      const payload = await fetchJson(api.holdings(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.holdingsRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.exchange !== market) return;
      renderHoldings(payload);
      if (!document.hidden) state.holdingsPollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === symbol && state.selected?.exchange === market) loadHoldings(symbol, market, { silent: true });
      }, 5 * 60 * 1000);
    } catch (error) {
      if (controller.signal.aborted || id !== state.holdingsRequest) return;
      if (!silent) {
        if (ui.holdingShortTitle) ui.holdingShortTitle.textContent = "暫不可用";
        if (ui.holdingShortSummary) ui.holdingShortSummary.textContent = apiFailureText("持有評估", error);
        if (ui.holdingLongTitle) ui.holdingLongTitle.textContent = "資料暫不可用";
        if (ui.holdingLongSummary) ui.holdingLongSummary.textContent = apiFailureText("基本面資料", error);
        if (ui.holdingDipTitle) ui.holdingDipTitle.textContent = "資料暫不可用";
        if (ui.holdingDipSummary) ui.holdingDipSummary.textContent = apiFailureText("低接觀察", error);
      }
      if (!document.hidden) state.holdingsPollTimer = window.setTimeout(() => loadHoldings(symbol, market, { silent: true }), retryDelayMs(error, 120));
    }
  }

  function renderNextRange(payload) {
    if (!payload) {
      if (ui.nextRangeTitle) ui.nextRangeTitle.textContent = "交易日買入區間";
      if (ui.nextRangeValue) ui.nextRangeValue.textContent = "讀取中";
      if (ui.nextRangeStatus) ui.nextRangeStatus.textContent = "正在讀取保存日線與官方交易日資料。";
      if (ui.nextRangeBacktest) ui.nextRangeBacktest.textContent = "固定規則與樣本外結果待載入。";
      if (ui.nextRangeInvalidation) ui.nextRangeInvalidation.textContent = "開盤低於區間下緣時取消當日計畫。";
      return;
    }
    if (ui.nextRangeTitle) ui.nextRangeTitle.textContent = payload.valid_for_date === taipeiDate()
      ? "本日買入區間" : "下一交易日買入區間";
    if (payload.status === "ready" && payload.range) {
      ui.nextRangeValue.textContent = `${priceText(payload.range.lower)} – ${priceText(payload.range.upper)} 元`;
      const calendar = (payload.calendar_sources || []).map((item) => `${item.name} ${item.year}`).join("、") || "官方交易日曆";
      ui.nextRangeStatus.textContent = `有效日 ${payload.valid_for_date}｜基準 ${payload.basis_date} 收盤｜${payload.source || "日線來源未知"}（${taipeiTime(payload.data_fetched_at)} 更新）｜${calendar}。`;
      ui.nextRangeInvalidation.textContent = `${payload.invalidation || "開盤低於區間下緣時取消當日計畫。"} ${payload.range.basis || ""} 成本假設：${payload.range.cost_assumption || "未提供"}`;
    } else {
      ui.nextRangeValue.textContent = "暫不提供";
      ui.nextRangeStatus.textContent = payload.message || "資料不足；不猜測區間。";
      ui.nextRangeInvalidation.textContent = payload.invalidation || "待資料恢復後重新計算。";
    }
    const backtest = payload.backtest || {};
    const train = backtest.training || {};
    const test = backtest.out_of_sample || {};
    const pct = (value) => value === null || value === undefined ? "—" : `${value}%`;
    const sampleText = backtest.sample_count
      ? `總樣本 ${backtest.sample_count}；訓練 ${train.count || 0}（${backtest.training_period?.from || "—"} 至 ${backtest.training_period?.to || "—"}）；樣本外 ${test.count || 0}（${backtest.out_of_sample_period?.from || "—"} 至 ${backtest.out_of_sample_period?.to || "—"}）。`
      : (backtest.reason || "樣本尚不足。");
    ui.nextRangeBacktest.textContent = `${payload.trial_status || "固定規則試用"}｜回測 ${backtest.status || "研究中"}。${sampleText} 樣本外觸及 ${test.touch_count || 0}/${test.count || 0}（${pct(test.touch_rate)}）；合理成交 ${test.plausible_fill_count || 0}/${test.count || 0}（${pct(test.plausible_fill_rate)}）；成交後成本平均報酬 ${pct(test.after_cost_mean_return)}；平均／最差最大不利幅度 ${pct(test.mean_max_adverse)}／${pct(test.worst_max_adverse)}；缺少下一交易日日 K ${backtest.missing_next_session_bars || 0} 筆。${backtest.reason || ""}`;
  }

  function stopMarketAnalysis() {
    state.entryController?.abort();
    state.rangeController?.abort();
    window.clearTimeout(state.entryPollTimer);
    window.clearTimeout(state.rangePollTimer);
    state.entryPollTimer = state.rangePollTimer = null;
  }

  function loadMarketAnalysis({ silent = false } = {}) {
    if (!isAnalysisTab(state.activeTab) || !state.selected || document.hidden) return;
    const { symbol, exchange } = state.selected;
    if (!silent) {
      renderEntry({});
      setStatus(ui.entryExplainer, "正在讀取已保存的盤中評估…");
      renderNextRange(null);
    }
    loadEntry(symbol, exchange, { silent });
    if (state.activeTab === "legacy") loadNextRange(symbol, exchange, { silent });
  }

  function isAnalysisTab(tab) { return tab === "market" || tab === "legacy"; }

  async function loadNextRange(symbol, market, { silent = false } = {}) {
    if (state.activeTab !== "legacy") return;
    if (state.rangePollTimer) {
      window.clearTimeout(state.rangePollTimer);
      state.rangePollTimer = null;
    }
    const id = ++state.rangeRequest;
    if (state.rangeController) state.rangeController.abort();
    const controller = new AbortController();
    state.rangeController = controller;
    if (!silent) renderNextRange(null);
    try {
      const payload = await fetchJson(api.nextRange(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.rangeRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.market !== market) return;
      renderNextRange(payload);
      if (!document.hidden) state.rangePollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === symbol && state.selected?.exchange === market) loadNextRange(symbol, market, { silent: true });
      }, 15 * 60 * 1000);
    } catch (error) {
      if (controller.signal.aborted || id !== state.rangeRequest) return;
      ui.nextRangeValue.textContent = "資料暫不可用";
      ui.nextRangeStatus.textContent = apiFailureText("下一交易日區間", error);
      ui.nextRangeBacktest.textContent = "未能取得資料；未沿用其他股票的結果。";
      ui.nextRangeInvalidation.textContent = "資料恢復後重新計算。";
      if (!document.hidden) state.rangePollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === symbol && state.selected?.exchange === market) loadNextRange(symbol, market, { silent: true });
      }, retryDelayMs(error, 60));
    }
  }

  async function loadEntry(symbol, market, { silent = false } = {}) {
    if (!isAnalysisTab(state.activeTab)) return;
    if (state.entryPollTimer) {
      window.clearTimeout(state.entryPollTimer);
      state.entryPollTimer = null;
    }
    const id = ++state.entryRequest;
    if (state.entryController) state.entryController.abort();
    const controller = new AbortController();
    state.entryController = controller;
    if (!silent && ui.entryTitle) ui.entryTitle.textContent = "讀取最近評估";
    try {
      const payload = await fetchJson(api.entry(symbol, market), { signal: controller.signal });
      if (controller.signal.aborted || id !== state.entryRequest || state.selected?.symbol !== symbol
        || state.selected?.exchange !== market || payload.symbol !== symbol || payload.market !== market) return;
      renderEntry(payload);
      if (!document.hidden) {
        const delay = Math.max(10, Number(payload.poll_after_seconds) || 20) * 1000;
        state.entryPollTimer = window.setTimeout(() => {
          if (state.selected?.symbol === symbol && state.selected?.exchange === market) loadEntry(symbol, market, { silent: true });
        }, delay);
      }
    } catch (error) {
      if (controller.signal.aborted || id !== state.entryRequest) return;
      if (ui.entryTitle) ui.entryTitle.textContent = "暫不評級";
      if (ui.entryExplainer) ui.entryExplainer.textContent = apiFailureText("盤中評估", error) + " 行情報價與歷史圖仍獨立運作。";
      if (ui.entryRisk) ui.entryRisk.textContent = "續跌風險：資料不可用";
      if (!document.hidden) state.entryPollTimer = window.setTimeout(() => {
        if (state.selected?.symbol === symbol && state.selected?.exchange === market) loadEntry(symbol, market, { silent: true });
      }, retryDelayMs(error));
    }
  }

  function setPeriod(period) {
    state.period = period;
    state.point = -1;
    state.locked = false;
    document.querySelectorAll("[data-period]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.period === period)));
    for (const control of document.querySelectorAll("[data-chart-window], [data-forecast-chart-key]")) {
      control.hidden=period!=="intraday";
    }
    if (period === "intraday" && state.selected) loadIntraday(state.selected.symbol, state.selected.exchange);
    else renderHistory();
  }

  function setChartMode(modeName) {
    state.chartMode = modeName;
    state.point = -1;
    state.locked = false;
    document.querySelectorAll("[data-chart-mode]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.chartMode === modeName)));
    renderHistory();
  }

  function activateTab(name, { push = true, focus = false } = {}) {
    if (name === "research" && researchLink) {
      location.replace(researchLink.href);
      return;
    }
    const panels = Array.from(document.querySelectorAll("[data-panel]"));
    const selected = panels.find((panel) => panel.dataset.panel === name) || panels[0];
    const current = panels.find((panel) => !panel.hidden);
    const version = ++state.tabVersion;
    const animate = !reduceMotion.matches && current !== selected && typeof current?.animate === "function";
    if (state.animation) state.animation.cancel();
    const finish = async () => {
      if (animate) {
        state.animation = current.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 90, easing: "ease-in", fill: "forwards" });
        await state.animation.finished.catch(() => {});
        if (version !== state.tabVersion) return;
        state.animation.cancel();
      }
      panels.forEach((panel) => { panel.hidden = panel !== selected; });
      const previousTab = state.activeTab;
      state.activeTab = selected.dataset.panel;
      app.dataset.activeTab=state.activeTab;
      if (state.activeTab !== previousTab) {
        if (isAnalysisTab(previousTab)) stopMarketAnalysis();
        if (isAnalysisTab(state.activeTab)) loadMarketAnalysis();
      }
      document.querySelectorAll("[data-tab]").forEach((button) => {
        const active = button.dataset.tab === selected.dataset.panel;
        button.setAttribute("aria-selected", String(active));
        button.tabIndex = active ? 0 : -1;
      });
      if (push && location.hash !== `#${selected.dataset.panel}`) history.pushState(null, "", `#${selected.dataset.panel}`);
      if (focus) $("tab-" + selected.dataset.panel).focus({ preventScroll: true });
      if (!reduceMotion.matches && typeof selected.animate === "function") {
        state.animation = selected.animate([{ opacity: 0, transform: "translateY(3px)" }, { opacity: 1, transform: "none" }], { duration: 170, easing: "cubic-bezier(.2,.7,.2,1)" });
      }
      if (selected.dataset.panel === "overview" && !ui.chartWrap.hidden) drawChart();
      window.scrollTo({ top: 0, behavior: reduceMotion.matches ? "instant" : "smooth" });
    };
    finish();
  }

  function initTabs() {
    const tabs = Array.from(document.querySelectorAll("[data-tab]"));
    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => activateTab(tab.dataset.tab));
      tab.addEventListener("keydown", (event) => {
        let target = index;
        if (event.key === "ArrowRight") target = (index + 1) % tabs.length;
        else if (event.key === "ArrowLeft") target = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === "Home") target = 0;
        else if (event.key === "End") target = tabs.length - 1;
        else return;
        event.preventDefault();
        tabs[target].focus();
        activateTab(tabs[target].dataset.tab, { focus: true });
      });
    });
    document.querySelectorAll("[data-open-tab]").forEach((button) => button.addEventListener("click", () => activateTab(button.dataset.openTab, { focus: true })));
    window.addEventListener("hashchange", () => activateTab(location.hash.slice(1), { push: false }));
    window.addEventListener("popstate", () => activateTab(location.hash.slice(1), { push: false }));
    const initial = panelsTabFromHash(location.hash) || "overview";
    activateTab(initial, { push: false });
    reduceMotion.addEventListener?.("change", (event) => { if (event.matches && state.animation) state.animation.cancel(); });
  }

  function panelsTabFromHash(hash) {
    const value = hash.replace(/^#/, "");
    return ["overview", "market", "news", "holdings", "legacy"].includes(value) ? value : "";
  }

  function initChart() {
    document.querySelectorAll("[data-period]").forEach((button) => button.addEventListener("click", () => setPeriod(button.dataset.period)));
    document.querySelectorAll("[data-chart-mode]").forEach((button) => button.addEventListener("click", () => setChartMode(button.dataset.chartMode)));
    $("chart-span")?.addEventListener("change",renderIntradayChart);
    ui.chart.addEventListener("pointermove", (event) => {
      if (state.locked) return;
      state.point = nearestPoint(event);
      drawChart();
    });
    ui.chart.addEventListener("pointerleave", () => {
      if (state.locked || !state.chartRows.length) return;
      state.point = state.chartRows.length - 1;
      drawChart();
    });
    ui.chart.addEventListener("click", (event) => {
      const point = nearestPoint(event);
      if (point < 0) return;
      const wasLocked = state.locked;
      const wasPoint = state.point;
      state.point = point;
      state.locked = !(wasLocked && wasPoint === point);
      selectForecastAtPoint(point);
      drawChart();
    });
    ui.chart.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight", " ", "Escape"].includes(event.key)) return;
      event.preventDefault();
      if (!state.chartRows.length) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        state.point = Math.max(0, Math.min(state.chartRows.length - 1, state.point + (event.key === "ArrowLeft" ? -1 : 1)));
        state.locked = true;
      } else if (event.key === "Escape") {
        state.locked = false;
        state.point = state.chartRows.length - 1;
      } else {
        state.locked = !state.locked;
        if (state.locked) selectForecastAtPoint(state.point);
      }
      drawChart();
    });
    ui.chartUnpin.addEventListener("click", () => {
      state.locked = false;
      state.point = state.chartRows.length - 1;
      drawChart();
      ui.chart.focus();
    });
    window.addEventListener("resize", drawChart);
    const stage = $("chart-stage");
    if (stage && "ResizeObserver" in window) new ResizeObserver(drawChart).observe(stage);
  }

  ui.search.addEventListener("input", onSearchInput);
  ui.search.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && !ui.results.hidden) { event.preventDefault(); setActiveOption(state.activeOption + 1); }
    else if (event.key === "ArrowUp" && !ui.results.hidden) { event.preventDefault(); setActiveOption(state.activeOption < 0 ? state.searchResults.length - 1 : state.activeOption - 1); }
    else if (event.key === "Enter" && state.activeOption >= 0 && state.searchResults[state.activeOption]) { event.preventDefault(); selectInstrument(state.searchResults[state.activeOption]); }
    else if (event.key === "Escape") closeSearch();
  });
  ui.search.addEventListener("blur", () => window.setTimeout(closeSearch, 120));
  ui.refreshQuote.addEventListener("click", () => {
    if (!state.selected) return;
    if (realtimeEnabled) {
      state.pollDue.set(state.selected.symbol, Date.now());
      scheduleQuotePoll();
    } else loadQuote(state.selected.symbol, true);
    loadHistory(state.selected.symbol, state.selected.exchange);
  });
  $("refresh-history").addEventListener("click", () => { if (state.selected) loadHistory(state.selected.symbol, state.selected.exchange); });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      if (state.quoteTimer) window.clearTimeout(state.quoteTimer);
      if (state.hotTimer) window.clearTimeout(state.hotTimer);
      if (state.hotController) state.hotController.abort();
      if (state.pollAbort) state.pollAbort.abort();
      state.quoteTimer = state.hotTimer = null;
      if (state.entryPollTimer) window.clearTimeout(state.entryPollTimer);
      if (state.rangePollTimer) window.clearTimeout(state.rangePollTimer);
      if (state.holdingsPollTimer) window.clearTimeout(state.holdingsPollTimer);
      if (state.intradayPollTimer) window.clearTimeout(state.intradayPollTimer);
      state.entryPollTimer = null;
      state.rangePollTimer = null;
      state.holdingsPollTimer = null;
      state.intradayPollTimer = null;
    } else {
      const now = Date.now();
      quoteTargets().forEach((_item, symbol) => state.pollDue.set(symbol, now));
      state.nextHotAt = now;
      loadHot({ silent: true });
      scheduleQuotePoll();
      if (state.selected) loadNews(state.selected.symbol, { silent: true });
      loadMarketAnalysis({ silent: true });
      if (state.selected) loadHoldings(state.selected.symbol, state.selected.exchange, { silent: true });
      if (state.selected && state.period === "intraday") loadIntraday(state.selected.symbol, state.selected.exchange, { silent: true });
    }
  });

  function scheduleNewsRefresh() {
    window.setTimeout(() => {
    if (!document.hidden && state.selected) loadNews(state.selected.symbol, { silent: true });
      scheduleNewsRefresh();
    }, 60000);
  }
  scheduleNewsRefresh();

  document.addEventListener("core:opening-day", event => {
    const {symbol, market, daily} = event.detail;
    if (symbol !== state.selected?.symbol || market !== state.selected?.exchange) return;
    if (JSON.stringify(state.officialDay) === JSON.stringify(daily)) return;
    state.officialDay = daily;
    if (!daily && state.history) renderHistory();
    else if (!daily) clearHistoryView("等待日線");
    else renderLatestDay();
    renderQuoteChange();
  });
  document.addEventListener("core:forecast", event => {
    const forecast = event.detail;
    state.probabilisticForecast = forecast && forecast.symbol === state.selected?.symbol &&
      forecast.market === state.selected?.exchange ? forecast : null;
    if (state.period === "intraday") drawIntradayChart();
  });
  initTabs();
  initChart();
  loadHot();
  const initialSymbol = app.dataset.defaultSymbol || "2330";
  const initialMarket = app.dataset.defaultMarket || "TWSE";
  if (initialSymbol === "2330" && initialMarket === "TWSE") {
    selectInstrument({ symbol: "2330", name: "台積電", exchange: "TWSE", asset_type: "ordinary_stock" });
  } else {
    const generation = state.searchRequest;
    ui.search.value = initialSymbol;
    fetchJson(api.search + "?q=" + encodeURIComponent(initialSymbol)).then((data) => {
      if (state.searchRequest !== generation || state.selected) return;
      const instrument = data.results?.find((row) => row.symbol === initialSymbol && row.exchange === initialMarket);
      if (instrument) selectInstrument(instrument);
      else {
        clearSelection();
        setStatus(ui.quoteStatus, "找不到指定市場的股票，請重新搜尋。", "warning");
      }
    }).catch((error) => {
      if (state.searchRequest !== generation || state.selected) return;
      clearSelection();
      setStatus(ui.quoteStatus, apiFailureText("股票", error), "error");
    });
  }
})();
