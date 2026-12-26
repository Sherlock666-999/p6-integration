"use strict";

(() => {
  const panel = document.querySelector("#market-intelligence");
  if (!panel) return;
  const output = panel.querySelector("#intelligence-content");
  const historyBox = panel.querySelector("#intelligence-history");
  const statusLine = panel.querySelector("#intelligence-status");
  const refresh = panel.querySelector("#intelligence-refresh");
  const base = "/api/v1/ai-news/";
  const markets = [["全球市場", "global_sentiment"], ["美國市場", "us_sentiment"], ["台灣市場", "taiwan_sentiment"],
    ["半導體產業", "semiconductor_sentiment"]];
  const stocks = {"2330": "台積電", "2303": "聯電", "5347": "世界先進", "6770": "力積電"};
  const statusText = {READY: "情報已更新", UPDATING: "正在更新情報", STALE: "顯示上次情報，資料已過期",
    INSUFFICIENT_DATA: "目前無法評估：尚無相關來源", NO_API_KEY: "尚未設定 OpenAI API 金鑰",
    API_ERROR: "情報服務暫時無法更新", BUDGET_EXHAUSTED: "本機額度已達上限或使用期限已過",
    RATE_LIMITED: "更新冷卻中，請稍後查看"};
  const classification = {CONFIRMED_FACT: "已確認事實", REPORTED_EXPECTATION: "報導預期",
    UNVERIFIED: "待確認", AI_INFERENCE: "AI 推論"};
  const format = new Intl.DateTimeFormat("zh-TW", {timeZone: "Asia/Taipei", dateStyle: "short", timeStyle: "short"});
  const stamp = value => value ? format.format(new Date(value)) : "時間未核實";
  const freshnessLabels = {"24h": "24 小時內", "72h": "72 小時內", "7d": "7 日內", "30d": "30 日背景", unknown: "時間未核實"};
  const score = signal => Number.isInteger(signal.sentiment_index) ? signal.sentiment_index + "／100" : "—";
  const label = signal => signal.direction === "資料不足" ? "無法評估" : signal.direction;
  const confidence = signal => signal.confidence ? "信心 " + signal.confidence : "未記錄信心";
  let selected = "", loaded = false, timer, pendingUntil = 0;

  function element(tag, value, cls) {
    const item = document.createElement(tag);
    if (value) item.textContent = value;
    if (cls) item.className = cls;
    return item;
  }

  async function read(path, options) {
    const response = await fetch(base + path, {signal: AbortSignal.timeout(8000), ...options});
    return response.json();
  }

  function citations(target, refs, report) {
    for (const id of refs || []) {
      const source = report.sources.find(row => row.id === id);
      if (!source || !source.url.startsWith("https://")) continue;
      const link = element("a", source.title, "intelligence-cite");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const reference = element("span", "", "intelligence-reference");
      reference.append(link, element("small", source.provider + "｜" + stamp(source.published_at) +
        (source.published_at && freshnessLabels[source.freshness] ? "｜" + freshnessLabels[source.freshness] : ""), "dim"));
      target.append(reference);
    }
  }

  function render(report) {
    output.replaceChildren();
    if (!report) {
      output.append(element("p", "尚未取得可發布的市場情報。請查看更新狀態或重新取得來源。", "dim"));
      return;
    }
    output.append(element("p", stamp(report.generated_at) + " 產生｜" + report.model +
      (report.model_degraded ? "（mini 降級）" : "") + "｜採用 " + report.source_coverage.cited + " 項來源", "dim"));
    const webCount = report.source_coverage.web || 0;
    output.append(element("p", "網路引用候選 " + webCount + " 則｜分析資料截至 " + stamp(report.data_as_of) +
      "｜情緒指數反映新聞方向，與漲跌或獲利機率無關。", "dim"));
    const moods = element("div", "", "intelligence-sentiment");
    for (const [label, key] of markets) {
      const mood = report[key], card = element("section", "", "intelligence-reading");
      if (!mood) {
        card.append(element("h3", label), element("p", "此歷史報告未提供獨立分析。", "dim"));
        moods.append(card);
        continue;
      }
      card.dataset.tone = mood.direction.includes("偏多") ? "positive" : mood.direction.includes("偏空") ? "negative" : "";
      card.append(element("h3", label), element("strong", score(mood)), element("p", (mood.direction === "資料不足" ? "無法評估" : mood.direction) + "｜" + confidence(mood)), element("p", mood.reason));
      citations(card, mood.source_ids, report);
      moods.append(card);
    }
    output.append(moods, element("h3", report.kind === "deep" ? "每日深度研究" : "市場重點"),
      element("p", report.market_summary.text));
    citations(output, report.market_summary.source_ids, report);
    const events = element("ol", "", "intelligence-events");
    for (const event of report.key_events) {
      const row = element("li");
      row.append(element("strong", event.title),
        element("p", event.summary),
        element("p", [classification[event.classification], event.direction, event.scope,
          event.evidence_strength + "證據", event.stocks.join("／"), (event.published_at ? "引用來源發布 " + stamp(event.published_at) : stamp(null))].filter(Boolean).join("｜"), "dim"));
      citations(row, event.source_ids, report);
      events.append(row);
    }
    output.append(events);
    if (report.kind === "deep") {
      const labels = {macro:"全球宏觀", asia_us:"美國與亞洲", taiwan:"台灣市場", supply_chain:"半導體供應鏈",
        changes:"與前次變化", upcoming:"後續關注"};
      for (const [key, section] of Object.entries(report.deep_sections)) {
        if (!section.text) continue;
        output.append(element("h3", labels[key]), element("p", section.text));
        citations(output, section.source_ids, report);
      }
    }
    const stock = report.stock_analysis[panel.dataset.symbol];
    function factors(target, groups) {
      const grid = element("div", "", "intelligence-grid");
      for (const [label, list] of groups) {
        const card = element("div", "", "intelligence-reading");
        card.append(element("h3", label));
        if (!list.length) card.append(element("p", "目前無相關證據", "dim"));
        for (const item of list) {
          card.append(element("p", item.text));
          citations(card, item.source_ids, report);
        }
        grid.append(card);
      }
      target.append(grid);
    }
    if (stock) {
      output.append(element("h3", stocks[panel.dataset.symbol] + "｜" + label(stock.sentiment) + "｜" + score(stock.sentiment) + "｜" + confidence(stock.sentiment)),
        element("p", stock.sentiment.reason), element("p", [stock.relation, stock.transmission, stock.horizon].filter(Boolean).join("｜")));
      citations(output, stock.sentiment.source_ids, report);
      factors(output, [["正面影響", stock.positive], ["負面影響", stock.negative], ["待確認", stock.uncertainties]]);
    }
    const comparison = element("section", "", "intelligence-reading");
    const wrap = element("div", "", "table-scroll");
    const compareTable = element("table", "", "intelligence-comparison");
    const heading = compareTable.createTHead().insertRow();
    for (const value of ["股票", "情緒", "指數", "分析信心", "主要依據"]) {
      const cell = element("th", value);
      cell.scope = "col";
      heading.append(cell);
    }
    const body = compareTable.createTBody();
    for (const [symbol, name] of Object.entries(stocks)) {
      const signal = report.stock_analysis[symbol].sentiment;
      const row = body.insertRow();
      for (const value of [symbol + " " + name, label(signal), score(signal), signal.confidence || "未記錄"]) {
        row.append(element("td", value));
      }
      const basis = element("td", signal.reason);
      citations(basis, signal.source_ids, report);
      row.append(basis);
    }
    wrap.append(compareTable);
    comparison.append(element("h3", "四檔影響比較"), wrap);
    output.append(comparison);
    factors(output, [["利多", report.bullish_factors], ["利空", report.bearish_factors],
      ["主要風險", report.risk_factors], ["後續觀察", report.watchlist_events]]);
    for (const note of report.evidence_limitations) output.append(element("p", note, "dim"));
  }

  async function loadHistory() {
    const {reports} = await read("history/");
    historyBox.replaceChildren();
    if (!reports?.length) {
      historyBox.append(element("p", "尚無歷史報告與情緒紀錄。", "dim"));
      return;
    }
    const select = element("select");
    select.setAttribute("aria-label", "選擇歷史情報");
    select.append(new Option("最新市場情報", ""));
    for (const row of reports) select.append(new Option(stamp(row.generated_at) +
      (row.kind === "deep" ? " 深度研究" : " 市場情報"), row.report_id));
    select.value = selected;
    select.onchange = async () => {
      selected = select.value;
      try { await load(); }
      catch { statusLine.textContent = "歷史情報暫時無法讀取"; }
    };
    const wrap = element("div", "", "table-scroll");
    const table = element("table", "", "intelligence-trend");
    for (const [index, cells] of [[0, ["分析時間", ...markets.map(([label]) => label)]],
      ...reports.slice(0, 12).map(row => [1, [stamp(row.generated_at), ...markets.map(([, key]) => row[key] || "—")]])]) {
      const tr = table.insertRow();
      for (const value of cells) tr.append(element(index ? "td" : "th", value));
    }
    wrap.append(table);
    historyBox.append(select, wrap);
  }

  async function load() {
    const [status, data] = await Promise.all([read("status/"),
      read(selected ? "history/?id=" + encodeURIComponent(selected) : "latest/")]);
    const working = status.status === "UPDATING" || Date.now() < pendingUntil;
    statusLine.textContent = (working ? statusText.UPDATING : statusText[status.status] || "狀態待確認") +
      (status.generated_at ? "｜上次 " + stamp(status.generated_at) : "") +
      (status.stale && status.status !== "STALE" ? "｜最近報告已過期" : "") +
      "｜下個預定時段 " + stamp(status.next_slot);
    refresh.disabled = working || ["BUDGET_EXHAUSTED", "NO_API_KEY"].includes(status.status);
    render(data.report);
    clearTimeout(timer);
    if (working) timer = setTimeout(() => load().catch(showError), 5000);
  }

  function showError() { statusLine.textContent = "情報暫時無法讀取"; }
  function visible() {
    if (location.hash !== "#news") return;
    load().catch(showError);
    if (!loaded) { loaded = true; loadHistory().catch(showError); }
  }
  panel.querySelector("details").addEventListener("toggle", event => {
    if (event.target.open) loadHistory().catch(showError);
  });
  refresh.onclick = async () => {
    refresh.disabled = true;
    try {
      const result = await read("refresh/", {method:"POST", headers:{"X-TWStock-Refresh":"1"}});
      pendingUntil = result.status === "UPDATING" ? Date.now() + 6000 : 0;
      await load();
      if (result.status === "RATE_LIMITED") statusLine.textContent = statusText.RATE_LIMITED;
    } catch { showError(); refresh.disabled = false; }
  };
  window.addEventListener("hashchange", visible);
  visible();
})();
