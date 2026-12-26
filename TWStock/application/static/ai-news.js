"use strict";

(() => {
  const panel = document.querySelector("#market-intelligence");
  if (!panel) return;
  const output = panel.querySelector("#intelligence-content");
  const meta = panel.querySelector("#intelligence-meta");
  const historyBox = panel.querySelector("#intelligence-history");
  const historyPanel = panel.querySelector("#intelligence-history-panel");
  const statusLine = panel.querySelector("#intelligence-status");
  const scheduleLine = panel.querySelector("#intelligence-schedule");
  const manualLine = panel.querySelector("#intelligence-manual");
  const refresh = panel.querySelector("#intelligence-refresh");
  const base = "/api/v1/ai-news/";
  const markets = [["全球市場", "global_sentiment"], ["美國市場", "us_sentiment"],
    ["台灣市場", "taiwan_sentiment"], ["半導體產業", "semiconductor_sentiment"]];
  const stocks = [["2330", "台積電"], ["2303", "聯電"], ["5347", "世界先進"], ["6770", "力積電"]];
  const statusText = {
    READY: "情報已更新", UPDATING: "正在更新情報", STALE: "資料已過期，顯示上次報告",
    INSUFFICIENT_DATA: "目前無法評估，尚無相關來源", NO_API_KEY: "尚未設定 OpenAI API 金鑰",
    API_ERROR: "情報暫時無法更新", BUDGET_EXHAUSTED: "本機額度已達上限或使用期限已過",
    RATE_LIMITED: "上次更新受限流，顯示既有報告"
  };
  const manualText = {
    AVAILABLE: "現在可更新", COOLDOWN: "冷卻中", DAILY_LIMIT: "今日額度已達上限",
    BUDGET_EXHAUSTED: "本機額度已達上限或使用期限已過", NO_API_KEY: "尚未設定 API 金鑰",
    UPDATING: "正在更新"
  };
  const classification = {CONFIRMED_FACT: "已確認事實", REPORTED_EXPECTATION: "報導預期",
    UNVERIFIED: "待確認", AI_INFERENCE: "AI 推論"};
  const freshness = {"24h": "24 小時內", "72h": "72 小時內", "7d": "7 日內", "30d": "30 日背景"};
  const format = new Intl.DateTimeFormat("zh-TW", {timeZone: "Asia/Taipei", dateStyle: "short", timeStyle: "short"});
  const stamp = value => value ? format.format(new Date(value)) : "時間未核實";
  const direction = signal => signal?.direction === "資料不足" ? "無法評估" : signal?.direction || "未提供";
  const timeliness = {"24h": 1, "72h": .8, "7d": .6, "30d": .35, unknown: .4};
  const confidenceScale = {"高": 1, "中": .75, "低": .5};

  function issuerEvidence(report, symbol) {
    const stock = report.stock_analysis?.[symbol];
    const scale = confidenceScale[stock?.sentiment?.confidence];
    if (!scale || stock.sentiment.direction === "資料不足") return null;
    const scoped = (report.sources || []).filter(source => source.stock === symbol);
    const sides = ["positive", "negative"].map(key =>
      new Set((stock[key] || []).flatMap(factor => factor.source_ids || []))
    );
    const publications = new Map();
    const seenUrls = new Set();
    for (const source of scoped) {
      const positive = sides[0].has(source.id);
      const negative = sides[1].has(source.id);
      if ((!positive && !negative) || seenUrls.has(source.url)) continue;
      seenUrls.add(source.url);
      // Diminish multiple articles from the same publisher, including its subdomains.
      let host;
      try { host = new URL(source.url).hostname; }
      catch { continue; }
      const parts = host.split(".");
      const suffix = /\.(?:com|org|gov|net)\.tw$/.test(host) ? 3 : 2;
      const publisher = parts.slice(-suffix).join(".");
      const entries = publications.get(publisher) || [];
      entries.push({positive, negative, weight: timeliness[source.freshness] ?? timeliness.unknown});
      publications.set(publisher, entries);
    }
    if (!publications.size) return null;
    let positiveWeight = 0, negativeWeight = 0;
    let positiveCount = 0, negativeCount = 0, mixedCount = 0, sourceCount = 0;
    for (const entries of publications.values()) {
      entries.sort((a, b) => b.weight - a.weight || Number(b.positive && b.negative) - Number(a.positive && a.negative));
      // Equal-age articles use the same average discount, so reading order does not matter.
      for (let start = 0; start < entries.length;) {
        let end = start + 1;
        while (end < entries.length && entries[end].weight === entries[start].weight) end++;
        const group = entries.slice(start, end);
        const discount = group.reduce((sum, _, index) => sum + 0.5 ** (start + index), 0) / group.length;
        for (const {positive, negative, weight} of group) {
          const amount = weight * discount;
          sourceCount++;
          if (positive && negative) {
            mixedCount++;
            positiveWeight += amount / 2;
            negativeWeight += amount / 2;
          } else if (positive) {
            positiveCount++;
            positiveWeight += amount;
          } else {
            negativeCount++;
            negativeWeight += amount;
          }
        }
        start = end;
      }
    }
    const score = (50 + 50 * scale * (positiveWeight - negativeWeight) /
      (1 + positiveWeight + negativeWeight)).toFixed(1);
    return {score, sourceCount, positiveCount, negativeCount, mixedCount};
  }
  const selectedStock = panel.dataset.symbol;
  const showingNews = () => (location.hash.slice(1) ||
    document.querySelector("#market-app")?.dataset.defaultTab) === "news";
  let selectedReport = "", renderedReport, timer, pendingUntil = 0, submitting = false;
  let loadVersion = 0;

  function element(tag, value = "", cls = "") {
    const node = document.createElement(tag);
    node.className = cls;
    node.textContent = value;
    return node;
  }

  async function read(path, options) {
    const response = await fetch(base + path, {signal: AbortSignal.timeout(8000), ...options});
    if (!response.ok && !options) throw Error("AI News response unavailable");
    return response.json();
  }

  function disclosure(label, cls = "") {
    const node = element("details", "", "mi-disclosure " + cls);
    const body = element("div", "", "mi-details-body");
    node.append(element("summary", label), body);
    return {node, body};
  }

  function section(title, cls = "") {
    const node = element("section", "", "mi-section " + cls);
    node.append(element("h3", title, "mi-section-title"));
    return node;
  }

  function badge(signal, evidence = null) {
    const label = direction(signal);
    const node = element("span", label, "mi-badge");
    node.dataset.tone = label.includes("偏多") ? "positive" : label.includes("偏空") ? "negative" : "neutral";
    if (evidence) node.append(element("span", "證據 " + evidence.score + " / 100", "mi-badge-score"));
    return node;
  }

  function firstSentence(value) {
    const first = (value || "").trim().split(/(?<=[。！？])|\n/u)[0];
    return first || "";
  }

  function renderMeta(report) {
    meta.replaceChildren();
    meta.hidden = !report;
    if (!report) return;
    const fields = [
      ["報告時間", stamp(report.generated_at)],
      ["資料截至", stamp(report.data_as_of)],
      ["模型", report.model + (report.model_degraded ? "（mini 降級）" : "")],
      [selectedStock ? "個股專屬來源" : "採用來源", selectedStock
        ? (report.sources || []).filter(source => source.stock === selectedStock && source.used).length + " 項"
        : Number.isInteger(report.source_coverage?.cited) ? report.source_coverage.cited + " 項" : "未記錄"]
    ];
    for (const [label, value] of fields) {
      const node = element("div");
      node.append(element("dt", label), element("dd", value));
      meta.append(node);
    }
  }

  function createCitations(sources) {
    const {node, body} = disclosure("原文引用", "mi-sources");
    node.id = "intelligence-sources";
    const groups = new Map(), byId = new Map();
    const list = element("ol", "", "mi-source-list");
    const context = element("p", "", "mi-source-context");
    context.hidden = true;
    body.append(context, list);
    for (const source of sources || []) {
      if (!source.url?.startsWith("https://")) continue;
      let group = groups.get(source.url);
      if (!group) {
        const row = element("li", "", "mi-source");
        const link = element("a", source.title || source.provider);
        link.href = source.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        row.append(link);
        group = {row, records: [], number: groups.size + 1};
        groups.set(source.url, group);
        list.append(row);
      }
      group.records.push(source);
      byId.set(source.id, group);
    }
    node.querySelector("summary").textContent = "原文引用 · " + groups.size + " 個連結";
    for (const group of groups.values()) {
      for (const source of group.records) {
        const date = source.published_at ? stamp(source.published_at) : "時間未核實";
        const prefix = group.records.length > 1 ? source.title + " · " : "";
        group.row.append(element("small", [prefix + source.provider, date, freshness[source.freshness],
          source.used === false ? "未採用於結論" : ""].filter(Boolean).join(" · ")));
      }
    }
    if (!groups.size) body.append(element("p", "這份報告沒有可開啟的原文連結。", "mi-muted"));

    function refs(target, ids) {
      const related = [...new Set((ids || []).map(id => byId.get(id)).filter(Boolean))];
      if (!related.length) return;
      const control = element("button", "引用 " + related.map(item => item.number).join("、"), "mi-ref");
      control.type = "button";
      control.setAttribute("aria-controls", node.id);
      control.onclick = () => {
        node.open = true;
        for (const group of groups.values()) group.row.classList.toggle("mi-source-highlight", related.includes(group));
        context.textContent = "已標示相關引用 " + related.map(item => item.number).join("、");
        context.hidden = false;
        related[0].row.tabIndex = -1;
        related[0].row.focus();
      };
      target.append(control);
    }
    return {node, refs};
  }

  function renderMood(report) {
    const moods = section("市場情緒");
    const grid = element("div", "", "mi-moods");
    for (const [title, key] of markets) {
      const signal = report[key];
      if (key === "us_sentiment" && !signal) continue;
      const card = element("div", "", "mi-card mi-mood");
      card.append(element("h4", title), badge(signal),
        element("small", signal?.confidence ? "信心 " + signal.confidence : "未記錄信心"));
      if (Number.isInteger(signal?.sentiment_index)) {
        const index = element("p", "", "mi-score");
        index.append(element("strong", String(signal.sentiment_index)), element("span", " / 100"));
        index.setAttribute("aria-label", "市場方向分數 " + signal.sentiment_index + "，滿分 100");
        card.append(index);
      }
      grid.append(card);
    }
    moods.append(grid, element("p", "市場分數是情緒方向的固定刻度。個股證據分數可在上方選股後查閱。", "mi-caption"));
    return moods;
  }

  function factorList(items, citations, empty = "暫無列入報告的因素。") {
    const list = element("ul", "", "mi-factor-list");
    for (const item of items || []) {
      const row = element("li");
      row.append(element("p", item.text));
      citations.refs(row, item.source_ids);
      list.append(row);
    }
    return list.childElementCount ? list : element("p", empty, "mi-muted");
  }

  function renderDrivers(report, citations) {
    const area = section("主要利多與利空");
    const grid = element("div", "", "mi-drivers");
    for (const [title, tone, items = []] of [["利多", "positive", report.bullish_factors], ["利空", "negative", report.bearish_factors]]) {
      const card = element("div", "", "mi-card mi-driver");
      const heading = element("h4", title, "mi-direction");
      heading.dataset.tone = tone;
      card.append(heading, factorList(items.slice(0, 2), citations));
      if (items.length > 2) {
        const more = disclosure("其他" + title + "（" + (items.length - 2) + "）", "mi-inline-disclosure");
        more.body.append(factorList(items.slice(2), citations));
        card.append(more.node);
      }
      grid.append(card);
    }
    area.append(grid);
    return area;
  }

  function renderEvents(report, citations) {
    const area = section("重要事件");
    const events = report.key_events || [];
    function cards(items, start) {
      const list = element("ol", "", "mi-events");
      list.start = start;
      for (const [index, event] of items.entries()) {
        const row = element("li", "", "mi-card mi-event");
        const content = element("div", "", "mi-event-copy");
        const tags = element("div", "", "mi-event-tags");
        const code = event.stocks?.join("、");
        tags.append(badge(event), element("span", [event.scope, classification[event.classification], code].filter(Boolean).join(" · ")));
        const thought = disclosure("事件摘要與證據", "mi-inline-disclosure");
        thought.body.append(element("p", event.summary), element("p",
          [event.evidence_strength ? event.evidence_strength + "證據" : "", event.published_at ? "引用來源發布 " + stamp(event.published_at) : "發布時間未核實"].filter(Boolean).join(" · "), "mi-caption"));
        citations.refs(thought.body, event.source_ids);
        content.append(tags, element("h4", event.title), thought.node);
        row.append(element("span", String(start + index).padStart(2, "0"), "mi-event-rank"), content);
        list.append(row);
      }
      return list;
    }
    if (!events.length) {
      area.append(element("p", "本份報告未列出事件。", "mi-muted"));
      return area;
    }
    area.append(cards(events.slice(0, 3), 1));
    if (events.length > 3) {
      const more = disclosure("其他事件（" + (events.length - 3) + "）");
      more.body.append(cards(events.slice(3), 4));
      area.append(more.node);
    }
    return area;
  }

  function renderStocks(report, citations) {
    const area = section("四檔個股情緒比較");
    const choices = element("nav", "", "mi-stock-options");
    choices.setAttribute("aria-label", "切換個股研究");
    for (const [symbol, name] of stocks) {
      const signal = report.stock_analysis?.[symbol]?.sentiment;
      const link = element("a", "", "mi-card mi-stock-choice");
      link.href = "/news/" + symbol + "/";
      if (symbol === selectedStock) link.setAttribute("aria-current", "page");
      const identity = element("span", name, "mi-stock-name");
      identity.append(element("small", symbol));
      link.append(identity, badge(signal, issuerEvidence(report, symbol)));
      choices.append(link);
    }
    area.append(choices);
    const info = report.stock_analysis?.[selectedStock];
    const name = stocks.find(([code]) => code === selectedStock)?.[1] || selectedStock;
    const detail = element("div", "", "mi-card mi-stock-detail");
    detail.append(element("h4", name + " " + selectedStock + " 個股總結"));
    area.append(detail);
    if (!info?.sentiment) {
      detail.append(element("p", "此報告沒有這檔股票的分析。", "mi-muted"));
      return area;
    }
    const metric = issuerEvidence(report, selectedStock);
    const issuerIds = new Set((report.sources || []).filter(row => row.stock === selectedStock).map(row => row.id));
    const supported = ids => ids?.length && ids.every(id => issuerIds.has(id));
    const scoped = items => (items || []).filter(item => supported(item.source_ids));
    const valid = supported(info.sentiment.source_ids);
    const status = element("div", "", "mi-stock-status");
    status.append(badge(valid ? info.sentiment : {direction: "資料不足"}, metric));
    if (valid && info.sentiment.confidence) status.append(element("small", "信心 " + info.sentiment.confidence));
    detail.append(status, element("p", valid ? info.sentiment.reason : "此報告沒有足夠的公司專屬引用。"));
    if (metric) detail.append(element("p", "計入 " + metric.sourceCount + " 則專屬引用 · 利多 " +
      metric.positiveCount + " · 利空 " + metric.negativeCount + " · 多空並存 " + metric.mixedCount, "mi-caption"));
    if (valid) {
      citations.refs(detail, info.sentiment.source_ids);
      for (const [title, value] of [["關聯", info.relation], ["傳導路徑", info.transmission], ["時間範圍", info.horizon]]) {
        if (!value) continue;
        const row = element("p", "", "mi-stock-field");
        row.append(element("strong", title + "　"), document.createTextNode(value));
        detail.append(row);
      }
    }
    const positive = scoped(info.positive);
    const negative = scoped(info.negative);
    const unknown = scoped(info.uncertainties);
    const factors = element("div", "", "mi-drivers");
    for (const [title, tone, items] of [["正面影響", "positive", positive], ["負面影響", "negative", negative]]) {
      const box = element("div", "", "mi-card mi-driver");
      const label = element("h4", title, "mi-direction");
      label.dataset.tone = tone;
      box.append(label, factorList(items, citations));
      factors.append(box);
    }
    area.append(factors);
    const advice = element("section", "", "mi-card mi-stock-detail");
    advice.append(element("h4", selectedReport ? "當時的投資觀察與風險" : "投資觀察與風險"));
    let stance = "先等公司專屬資訊，再評估投資條件。";
    if (valid && metric) {
      if (info.sentiment.confidence === "低") {
        stance = "列入觀察，先用公司公告或財報確認下列事項，再評估進場。";
      } else if (direction(info.sentiment).includes("偏空")) {
        stance = "優先檢查下列風險是否改善，再重新評估投資條件。";
      } else {
        stance = "把本頁利多列為待驗證條件，同時檢查可能使判斷反轉的因素。";
      }
    }
    advice.append(element("p", stance));
    if (unknown.length) advice.append(element("h5", "下一步查證"), factorList(unknown, citations));
    if (negative.length) advice.append(element("h5", "可能改變判斷的風險"), factorList(negative, citations));
    const core = element("a", "查看既有量化研究");
    core.href = document.querySelector("#research-link")?.href || "/research/";
    advice.append(element("p", "新聞證據分數與獲利機率無關。", "mi-caption"), core);
    area.append(advice);
    const method = disclosure("證據分數怎麼算", "mi-inline-disclosure");
    method.body.append(element("p", "50 為中點。利多加權、利空扣權，同一來源兼有利多與利空時兩邊各半。同一網址只計一次，同刊多篇依序折減。證據較舊、時間未核實或信心較低時，分數會靠近 50。"));
    area.append(method.node);
    return area;
  }

  function renderFullReport(report, citations) {
    const {node, body} = disclosure("完整 AI 分析");
    body.append(element("h4", "市場摘要"), element("p", report.market_summary?.text));
    citations.refs(body, report.market_summary?.source_ids);
    for (const [title, key] of markets) {
      const signal = report[key];
      if (!signal?.reason) continue;
      body.append(element("h4", title), element("p", signal.reason));
      citations.refs(body, signal.source_ids);
    }
    const labels = {macro: "全球宏觀", asia_us: "美國與亞洲", taiwan: "台灣市場", supply_chain: "半導體供應鏈",
      changes: "與前次變化", upcoming: "後續關注"};
    for (const [key, part] of Object.entries(report.deep_sections || {})) {
      if (!part.text) continue;
      body.append(element("h4", labels[key] || key), element("p", part.text));
      citations.refs(body, part.source_ids);
    }
    for (const [title, items] of [["主要風險", report.risk_factors], ["後續觀察", report.watchlist_events]]) {
      if (items?.length) body.append(element("h4", title), factorList(items, citations));
    }
    if (report.evidence_limitations?.length) {
      body.append(element("h4", "證據限制"));
      for (const note of report.evidence_limitations) body.append(element("p", note, "mi-muted"));
    }
    return node;
  }

  function render(report) {
    renderMeta(report);
    output.replaceChildren();
    if (!report) {
      output.append(element("p", "尚未取得可發布的市場情報。", "mi-card mi-empty"));
      return;
    }
    const citations = createCitations(selectedStock
      ? (report.sources || []).filter(source => source.stock === selectedStock)
      : report.sources);
    if (selectedStock) {
      output.append(renderStocks(report, citations), citations.node);
      return;
    }
    const headline = section("市場核心觀點", "mi-headline");
    const sentence = firstSentence(report.market_summary?.text);
    headline.append(element("p", sentence || "本份報告未提供市場觀點。"));
    output.append(headline, renderMood(report), renderDrivers(report, citations), renderEvents(report, citations),
      renderFullReport(report, citations), citations.node);
  }

  async function loadHistory() {
    const {reports} = await read("history/");
    historyBox.replaceChildren();
    if (!reports?.length) {
      historyBox.append(element("p", "尚無歷史報告與情緒紀錄。", "mi-muted"));
      return;
    }
    const select = element("select");
    select.setAttribute("aria-label", "選擇歷史情報");
    select.append(new Option("最新市場情報", ""));
    for (const row of reports) select.append(new Option(stamp(row.generated_at) +
      (row.kind === "deep" ? " 深度研究" : " 市場情報"), row.report_id));
    select.value = selectedReport;
    select.onchange = () => {
      selectedReport = select.value;
      load().catch(showError);
    };
    const wrap = element("div", "", "mi-table-wrap");
    const table = element("table", "", "mi-history-table");
    const shownMarkets = markets.filter(([, key]) => reports.some(row => row[key]));
    const head = table.createTHead().insertRow();
    for (const value of ["分析時間", ...shownMarkets.map(([label]) => label)]) {
      const cell = element("th", value);
      cell.scope = "col";
      head.append(cell);
    }
    const body = table.createTBody();
    for (const row of reports.slice(0, 12)) {
      const tr = body.insertRow();
      for (const value of [stamp(row.generated_at), ...shownMarkets.map(([, key]) => row[key] || "—")]) {
        tr.append(element("td", value));
      }
    }
    wrap.append(table);
    historyBox.append(select, wrap);
  }

  async function load() {
    clearTimeout(timer);
    const version = ++loadVersion;
    const [status, data] = await Promise.all([read("status/"),
      read(selectedReport ? "history/?id=" + encodeURIComponent(selectedReport) : "latest/")]);
    if (version !== loadVersion) return;
    const working = status.status === "UPDATING" || Date.now() < pendingUntil;
    statusLine.dataset.state = working ? "UPDATING" : status.status;
    statusLine.textContent = (working ? statusText.UPDATING : statusText[status.status] || "狀態待確認") +
      (selectedReport ? " · 正在查閱歷史報告" : "") +
      (status.stale && status.status !== "STALE" ? " · 最近報告已過期" : "");
    const manual = status.manual_refresh || {};
    const manualState = working ? "UPDATING" : manual.state;
    const retryAt = manual.available_at;
    scheduleLine.textContent = "下次排程　" + (status.next_slot ? stamp(status.next_slot) : "待確認");
    manualLine.textContent = "手動更新　" + (manualText[manualState] || "待確認") +
      (retryAt && !working ? " · " + stamp(retryAt) + " 後可重試" : "");
    refresh.disabled = submitting || manualState !== "AVAILABLE";
    refresh.setAttribute("aria-busy", String(working));
    const reportId = data.report?.report_id ?? null;
    if (renderedReport !== reportId) {
      render(data.report);
      renderedReport = reportId;
    }
    const delay = working || manualState === "UPDATING" ? 5000 :
      retryAt ? Math.max(1000, Date.parse(retryAt) - Date.now() + 1000) : null;
    if (delay !== null && showingNews()) timer = setTimeout(() => load().catch(showError), delay);
  }

  function showError() {
    statusLine.dataset.state = "API_ERROR";
    statusLine.textContent = "情報暫時無法讀取";
    manualLine.textContent = "手動更新　無法確認狀態，請重新載入";
    refresh.disabled = true;
    refresh.setAttribute("aria-busy", "false");
  }

  panel.querySelector("#intelligence-original").onclick = event => {
    const original = document.querySelector("#original-news-heading");
    if (!original) return;
    event.preventDefault();
    original.focus();
  };
  window.addEventListener("hashchange", () => {
    if (showingNews()) load().catch(showError);
    else clearTimeout(timer);
  });
  historyPanel.addEventListener("toggle", () => {
    if (historyPanel.open) loadHistory().catch(() => {
      historyBox.replaceChildren(element("p", "歷史報告暫時無法讀取。", "mi-muted"));
    });
  });
  refresh.onclick = async () => {
    if (refresh.disabled || submitting) return;
    submitting = true;
    refresh.disabled = true;
    try {
      const result = await read("refresh/", {method: "POST", headers: {"X-TWStock-Refresh": "1"}});
      pendingUntil = result.status === "UPDATING" ? Date.now() + 6000 : 0;
      submitting = false;
      await load();
    } catch {
      showError();
    } finally {
      submitting = false;
    }
  };
  if (showingNews()) load().catch(showError);
})();
