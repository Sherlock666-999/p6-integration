(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const panel = $("v3-status-panel");
  if (!panel) return;
  const TTL = 60_000;
  const cache = new Map();
  const labels = { "3d": "3 日", "5d": "5 日", "6m": "6 月", "12m": "12 月" };
  const reasons = {
    no_approved_serving_model: "尚無通過該期間驗證及發布審查的模型。",
    no_saved_input_snapshot_for_this_product: "尚無完整、已保存的模型輸入。",
    corporate_action_coverage_not_complete: "除權息、拆併等公司行為歷史與完整性證明不足。",
    price_calendar_gap_or_unexpected_session: "日線缺日與交易日曆的差異尚未核實。",
    official_calendar_not_observed_at_cutoff: "尚無當時已取得的官方交易日曆。",
    company_not_observed_at_cutoff: "尚無當時已取得的公司主檔。",
    historical_pit_and_execution_not_certified: "資料可得時間與可成交條件尚未完整核實。",
    sealed_final_holdout_not_certified: "尚無經確認且未用於調參的封存樣本外驗證。",
    production_runtime_and_review_not_approved: "尚未通過正式服務審查。",
    frozen_historical_fold_is_not_a_live_model: "此版本用於固定歷史研究，不是目前可服務模型。",
    no_linked_complete_evaluation_for_this_artifact: "此研究版本尚無完整連結評估。",
    brier_improvement: "機率預測尚未通過基準比較門檻。",
    sample_size: "樣本外期間或樣本數尚未達到研究門檻。",
    all_folds_calibrated: "部分歷史測試尚未完成機率校準。",
    comparable_baseline_count: "尚未確認與基準使用相同樣本。",
    calibration_ece: "機率校準尚未通過門檻。",
    selected_sample_size: "高預測組樣本數不足。",
    positive_dependent_return_interval: "成本後報酬的不確定區間未支持正收益。",
  };
  let selected = null, generation = 0, controller = null, inFlight = false, timer = null;
  let coverageAt = 0, coverageInFlight = false, coverageController = null, retryAt = 0;
  const keyOf = (stock) => `${stock.exchange}:${stock.symbol}`;
  const timeText = (value) => {
    const date = value ? new Date(value) : null;
    return date && Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat("zh-TW", {
      timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).format(date) + " 台北" : "尚無紀錄";
  };
  const reasonText = (code) => reasons[code] || "尚缺必要資料或驗證，暫不提供判斷。";
  function list(id, messages) {
    const node = $(id);
    node.replaceChildren();
    messages.forEach((message) => { const item = document.createElement("li"); item.textContent = message; node.appendChild(item); });
  }
  function periods(data = null) {
    const node = $("v3-periods");
    node.replaceChildren();
    Object.entries(labels).forEach(([key, label]) => {
      const row = document.createElement("div");
      const heading = document.createElement("dt"); heading.textContent = label;
      const value = document.createElement("dd"); value.textContent = "淨報酬 — · 風險 —";
      const candidate = data?.products?.[key]?.research_candidate;
      const status = document.createElement("dd");
      status.textContent = candidate ? "研究版已訓練 · 待獨立驗證" : data ? "待驗證" : selected ? "讀取中" : "待選股";
      row.append(heading, value, status); node.appendChild(row);
    });
  }

  // All chart values come from the already-fetched, bounded observation API.
  // In particular, a historical replay, pending result or missing number is
  // never a zero return, a calibrated win rate or a prospective data point.
  const chartModels = [
    { id: "2330-raw-logistic-runtime-v1", label: "C0 基準", series: "c0" },
    { id: "2330-C1-logistic-runtime-v1", label: "C1 候選", series: "c1" },
  ];
  const isResearchStock = () => selected?.exchange === "TWSE" && selected?.symbol === "2330";
  function chartNode(tag, className, value) {
    const node = document.createElement(tag);
    if (className) node.setAttribute("class", className);
    if (value !== undefined) node.textContent = String(value);
    return node;
  }
  function chartEmpty(node, message) {
    node.replaceChildren(chartNode("p", "v3-chart-empty", message));
  }
  function resetCharts(message) {
    $("v3-observation-dashboard").hidden = !isResearchStock();
    $("v3-chart-status").textContent = message;
    for (const h of [3, 5]) chartEmpty($("v3-chart-" + h + "d"), message);
    $("v3-intraday-dashboard").hidden = !isResearchStock();
    $("v3-intraday-chart-status").textContent = message;
    for (const h of [3, 5]) chartEmpty($("v3-intraday-chart-" + h + "d"), message);
    $("v3-entry-dashboard").hidden = !isResearchStock();
    $("v3-entry-chart-status").textContent = message;
    for (const h of [3, 5]) chartEmpty($("v3-entry-chart-" + h + "d"), message);
  }
  function numericRatio(value, low = -Infinity, high = Infinity) {
    if (typeof value !== "number" && (typeof value !== "string" ||
      !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value))) return null;
    const number = Number(value);
    return Number.isFinite(number) && Number.isFinite(number * 100) && number >= low && number <= high ? number : null;
  }
  function percentText(value, signed = false) {
    if (value === null) return "—";
    const pct = value * 100;
    return (signed && pct > 0 ? "+" : "") + pct.toFixed(2) + "%";
  }
  function observationTime(value) {
    if (typeof value !== "string" || !/(?:Z|[+-]\d{2}:\d{2})$/.test(value)) return null;
    const time = Date.parse(value);
    return Number.isFinite(time) ? time : null;
  }
  function chartRecord(row, data) {
    const signal = observationTime(row?.signal_at), created = observationTime(row?.prediction_created_at);
    const model = chartModels.find((item) => item.id === row?.model_id);
    return row?.symbol === data.symbol && row?.horizon === data.horizon &&
      row?.is_prospective_prediction === true && row?.mode === "prospective_shadow" &&
      row?.research_only === true && row?.servable === false &&
      model && typeof row.model_version === "string" && row.model_version.length > 0 &&
      typeof row.record_sha256 === "string" && /^[a-f0-9]{64}$/.test(row.record_sha256) &&
      signal !== null && created !== null && created >= signal &&
      row.output && typeof row.output === "object" && !Array.isArray(row.output) &&
      typeof row.result_status === "string"
      ? { row, model, signal, created, probability: numericRatio(row.output.probability, 0, 1) }
      : null;
  }
  function resultKind(record) {
    const status = record.row.result_status;
    if (status === "settled_research") return "settled";
    if (status === "blocked_data") return "blocked";
    if (status === "pending_maturity" || status === "pending_maturity_or_evidence") return "pending";
    return "unknown";
  }
  function realizedValue(record) {
    const label = record.row.realized_label;
    return resultKind(record) === "settled" && label?.status === "ready_research_label"
      ? numericRatio(label.net_total_return) : null;
  }
  function statsTile(label, value) {
    const tile = chartNode("div", "v3-chart-stat");
    tile.append(chartNode("span", "v3-chart-muted", label), chartNode("strong", "v3-chart-number", value));
    return tile;
  }
  function barSegment(kind, ratio) {
    const segment = chartNode("span", "v3-chart-segment v3-chart-" + kind);
    segment.setAttribute("style", "width:" + (ratio * 100).toFixed(4) + "%");
    return segment;
  }
  function chartMetrics(records, replayCount) {
    const block = chartNode("div", "v3-chart-progress");
    const counts = { settled: 0, pending: 0, blocked: 0, unknown: 0 };
    records.forEach((record) => { counts[resultKind(record)] += 1; });
    const stats = chartNode("div", "v3-chart-stats");
    stats.append(statsTile("事前觀測", records.length + "筆"), statsTile("已結算", counts.settled + "筆"),
      statsTile("歷史重播", replayCount + "筆"));
    block.appendChild(stats);
    if (records.length) {
      const parts = [["settled", "已結算"], ["pending", "待成熟／證據"], ["blocked", "缺資料"], ["unknown", "未知"]];
      const bar = chartNode("div", "v3-chart-track");
      bar.setAttribute("aria-hidden", "true");
      const legend = chartNode("div", "v3-chart-legend");
      for (const [kind, label] of parts) {
        if (counts[kind]) bar.appendChild(barSegment(kind, counts[kind] / records.length));
        const item = chartNode("span", "v3-chart-legend-item");
        const dot = chartNode("span", "v3-chart-dot v3-chart-" + kind);
        dot.setAttribute("aria-hidden", "true");
        item.append(dot, chartNode("span", "", label + " " + counts[kind]));
        legend.appendChild(item);
      }
      block.append(bar, legend);
    } else {
      block.appendChild(chartNode("p", "v3-chart-empty", "尚無事前觀測；不以歷史重播替代。"));
    }
    return block;
  }
  // If a model has multiple saved versions for a signal, show its last saved
  // version (stable tie-break by SHA). All rows still count in maturity status.
  function recordsBySignal(records) {
    const sorted = [...records].sort((a, b) => a.signal - b.signal || a.created - b.created ||
      a.row.record_sha256.localeCompare(b.row.record_sha256));
    const groups = new Map();
    for (const record of sorted) {
      if (!groups.has(record.signal)) groups.set(record.signal, new Map());
      groups.get(record.signal).set(record.model.id, record);
    }
    return [...groups].map(([signal, models]) => ({ signal, models }));
  }
  function latestComparison(group) {
    const block = chartNode("section", "v3-chart-section");
    block.append(chartNode("h5", "", "最近訊號 · 模型比較"),
      chartNode("p", "v3-chart-muted", timeText(new Date(group.signal).toISOString())),
      chartNode("p", "v3-chart-muted", "研究正淨報酬機率（0–100%，非實測勝率）"));
    for (const model of chartModels) {
      const record = group.models.get(model.id);
      const item = chartNode("div", "v3-chart-model");
      if (!record) {
        item.append(chartNode("strong", "", model.label), chartNode("p", "v3-chart-empty", "此訊號尚無該模型的保存紀錄。"));
        block.appendChild(item); continue;
      }
      const output = record.row.output;
      const title = chartNode("div", "v3-chart-model-heading");
      title.append(chartNode("strong", "", model.label), chartNode("strong", "v3-chart-probability", percentText(record.probability)));
      item.appendChild(title);
      if (record.probability !== null) {
        const track = chartNode("div", "v3-chart-track");
        track.setAttribute("aria-hidden", "true");
        track.appendChild(barSegment(model.series, record.probability));
        item.appendChild(track);
      } else {
        item.appendChild(chartNode("p", "v3-chart-empty", "機率缺值或無效，未繪圖。"));
      }
      item.appendChild(chartNode("p", "v3-chart-version", "版本 " + record.row.model_version));
      const values = chartNode("dl", "v3-chart-model-values");
      for (const [label, value] of [
        ["預期淨報酬", percentText(numericRatio(output.expected_net_return), true)],
        ["下檔風險代理", percentText(numericRatio(output.max_adverse_proxy, -Infinity, 0))],
        ["結算研究淨報酬", realizedValue(record) !== null ? percentText(realizedValue(record), true)
          : resultKind(record) === "settled" ? "—（缺值）" : "—（未結算）"],
      ]) {
        const pair = chartNode("div", "");
        pair.append(chartNode("dt", "", label), chartNode("dd", "", value)); values.appendChild(pair);
      }
      item.appendChild(values);
      block.appendChild(item);
    }
    block.appendChild(chartNode("p", "v3-chart-muted", "同一訊號內，每個模型顯示最後保存版本；不同持有期不直接比較。"));
    return block;
  }
  function svgNode(tag, attributes = {}, value) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attributes).forEach(([key, val]) => node.setAttribute(key, String(val)));
    if (value !== undefined) node.textContent = value;
    return node;
  }
  function historyChart(groups) {
    const block = chartNode("section", "v3-chart-section");
    block.appendChild(chartNode("h5", "", "事前機率趨勢"));
    const recent = groups.slice(-20);
    const points = recent.flatMap((g) => [...g.models.values()]);
    const plotted = points.filter((r) => r.probability !== null);
    if (new Set(plotted.map((r) => r.signal)).size < 2) {
      block.appendChild(chartNode("p", "v3-chart-empty", "有效機率不足兩個訊號時間，暫無趨勢線。"));
      return block;
    }
    const width = 560, height = 190, left = 47, right = 18, top = 14, bottom = 34;
    const first = recent[0].signal, last = recent[recent.length - 1].signal;
    const x = (signal) => left + (width - left - right) * (signal - first) / (last - first);
    const y = (ratio) => top + (height - top - bottom) * (1 - ratio);
    const svg = svgNode("svg", { viewBox: "0 0 " + width + " " + height, class: "v3-chart-svg",
      role: "img", "aria-label": "最近最多20個訊號時間的事前研究機率；C0和C1獨立，0至100%，不跨版本或缺資料連線。詳細數值可展開下方表格。" });
    for (const ratio of [0, 0.5, 1]) {
      svg.append(svgNode("line", { x1: left, x2: width - right, y1: y(ratio), y2: y(ratio), class: "v3-chart-gridline" }),
        svgNode("text", { x: left - 7, y: y(ratio) + 4, "text-anchor": "end", class: "v3-chart-axis" }, Math.round(ratio * 100) + "%"));
    }
    const shortDate = (value) => new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit" }).format(new Date(value));
    for (const [signal, anchor] of [[first, "start"], [last, "end"]]) {
      svg.appendChild(svgNode("text", { x: x(signal), y: height - 8, "text-anchor": anchor, class: "v3-chart-axis" }, shortDate(signal)));
    }
    for (const model of chartModels) {
      let previous = null;
      for (const group of recent) {
        const record = group.models.get(model.id);
        if (!record || record.probability === null) { previous = null; continue; }
        const cx = x(record.signal), cy = y(record.probability);
        if (previous && previous.row.model_version === record.row.model_version) {
          svg.appendChild(svgNode("line", { x1: x(previous.signal), y1: y(previous.probability),
            x2: cx, y2: cy, class: "v3-chart-line v3-chart-" + model.series }));
        }
        const point = svgNode("circle", { cx, cy, r: 4, class: "v3-chart-point v3-chart-" + model.series });
        point.appendChild(svgNode("title", {}, model.label + " · " + timeText(record.row.signal_at) + " · " + percentText(record.probability)));
        svg.appendChild(point); previous = record;
      }
    }
    const legend = chartNode("div", "v3-chart-legend");
    for (const model of chartModels) {
      const item = chartNode("span", "v3-chart-legend-item");
      const dot = chartNode("span", "v3-chart-dot v3-chart-" + model.series);
      dot.setAttribute("aria-hidden", "true");
      item.append(dot, chartNode("span", "", model.label));
      legend.appendChild(item);
    }
    block.append(svg, legend, chartNode("p", "v3-chart-muted", "以真實訊號時間排列；缺值或模型版本改變處不連線。"));
    const details = chartNode("details", "v3-detail");
    details.appendChild(chartNode("summary", "", "查閱圖表數值與結算紀錄"));
    const entries = chartNode("ul", "v3-chart-history-values");
    for (const group of [...recent].reverse()) for (const model of chartModels) {
      const record = group.models.get(model.id); if (!record) continue;
      const settled = realizedValue(record);
      const message = model.label + " · " + timeText(record.row.signal_at) + " · 機率 " + percentText(record.probability) +
        " · 結算研究淨報酬 " + (settled === null ? "—" : percentText(settled, true));
      entries.appendChild(chartNode("li", "", message));
    }
    details.appendChild(entries); block.appendChild(details);
    return block;
  }
  function renderMinuteCharts(items, stale) {
    $("v3-intraday-dashboard").hidden = !isResearchStock();
    $("v3-intraday-chart-status").textContent = stale
      ? "沿用較舊分鐘研究紀錄，不代表最新盤中預測。"
      : "讀取獨立歷史模型與真正事前保存的代理分數；不在網頁內訓練。";
    const metric = (value) => {
      const n = numericRatio(value, 0); return n === null ? "—" : n.toFixed(4);
    };
    for (const data of items) {
      const node = $("v3-intraday-chart-" + data.horizon + "d");
      const minute = data.intraday_bootstrap;
      if (!minute || minute.status === "unavailable" || minute.scope !== "TWSE2330" ||
          minute.horizon !== data.horizon || minute.research_only !== true || minute.servable !== false ||
          minute.probability_calibrated !== false || !Array.isArray(minute.models) || minute.models.length > 200 ||
          !Array.isArray(minute.forward_scores) || minute.forward_scores.length > 100) {
        chartEmpty(node, "分鐘研究資料尚未取得或無法驗證。"); continue;
      }
      const models = minute.models.filter(m => /^[a-f0-9]{64}$/.test(m?.version) &&
        observationTime(m.trained_at) !== null && Number.isInteger(m.holdout?.rows) && m.holdout.rows > 0);
      if (models.length !== minute.models.length) {
        chartEmpty(node, "分鐘模型格式無法核對。"); continue;
      }
      if (!models.length) { chartEmpty(node, "尚無已登錄歷史分鐘模型。"); continue; }
      const latest = [...models].sort((a,b) => observationTime(b.trained_at)-observationTime(a.trained_at))[0];
      const scores = minute.forward_scores.filter(row => row?.scope === "TWSE2330" && row.horizon === data.horizon &&
        row.research_only === true && row.servable === false && row.probability_calibrated === false &&
        row.forward_cost_certified === false && models.some(m => m.version === row.version) &&
        /^[a-f0-9]{64}$/.test(row.record_sha256) && observationTime(row.signal_at) !== null &&
        observationTime(row.created_at) !== null && observationTime(row.created_at) >= observationTime(row.signal_at));
      if (scores.length !== minute.forward_scores.length) {
        chartEmpty(node, "分鐘影子紀錄無法核對，暫不繪圖。"); continue;
      }
      const block = chartNode("div", "v3-chart-block");
      block.append(chartNode("h5", "", "歷史留置診斷（最近登錄版本，非自動選擇）"),
        chartNode("p","v3-chart-muted",latest.since+" ～ "+latest.until+" · "+latest.version.slice(0,12)),
        chartNode("p","v3-chart-muted", "模型共 "+models.length+" 版；訓練 "+(Number.isInteger(latest.training_rows) ? latest.training_rows+" 筆" : "筆數未隨舊模型封存")+"；留置 "+latest.holdout.rows+" 筆。"));
      const comparison = chartNode("div","v3-chart-stats");
      comparison.append(statsTile("Brier／基準",metric(latest.holdout.brier)+"／"+metric(latest.holdout.baseline_brier)),
        statsTile("RMSE／基準",percentText(numericRatio(latest.holdout.rmse,0))+"／"+percentText(numericRatio(latest.holdout.baseline_rmse,0))));
      block.append(comparison, chartNode("p","v3-chart-muted", latest.beats_baselines === true ?
        "本次歷史三項損失低於基準，仍未證實交易優勢。" : "歷史測試未全面超越基準。"));
      const live = chartNode("div","v3-chart-block");
      live.append(chartNode("h5","","最近事前影子分數"),
        chartNode("p","v3-chart-muted","已保存 "+scores.length+" 筆（最近最多100筆）；非正式推薦。"));
      if (scores.length) {
        const row = [...scores].sort((a,b) => observationTime(b.created_at)-observationTime(a.created_at))[0];
        const p = numericRatio(row.output?.raw_proxy_probability,0,1);
        live.append(chartNode("p","v3-chart-muted",timeText(row.created_at)+" · "+row.version.slice(0,12)));
        const metrics = chartNode("div","v3-chart-stats");
        metrics.append(statsTile("未校準代理機率",percentText(p)),
          statsTile("歷史成本情境報酬分數",percentText(numericRatio(row.output?.historical_cost_scenario_return_score),true)));
        live.append(metrics);
        const result = row.outcome;
        live.append(chartNode("p","v3-chart-muted",result?.status === "settled_price_only_proxy" ?
          "價格代理結算："+percentText(numericRatio(result.net_proxy_return),true) :
          result?.status === "blocked_data" ? "結算證據不足" : result?.status === "excluded_holder_action" ?
          "持有期間公司行動，依價格代理目標排除" : "尚未成熟或未結算"));
      } else live.append(chartNode("p","v3-chart-empty","尚未保存任何真實盤中事前分數。"));
      node.replaceChildren(block,live);
    }
  }
  const entrySchema = "2330-entry-forward-research-v1";
  const entrySlots = {"next_session":"隔日開盤","10:30":"10:30盤中","11:30":"11:30盤中","12:30":"12:30盤中"};
  const entryFamilies = {daily:"純日線",minute:"純分鐘",fused:"日線＋分鐘",daily_next_open:"隔日日線"};
  const isDigest = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
  const count = value => Number.isSafeInteger(value) && value >= 0;
  const entryMetric = (value, high = Infinity) => {
    const n = numericRatio(value,0,high); return n === null ? "—" : n.toFixed(4);
  };
  function entryMetricsValid(m) {
    return m && count(m.rows) && count(m.dates) && m.rows >= m.dates && m.dates > 0 &&
      ["brier","baseline_brier","accuracy"].every(k => numericRatio(m[k],0,1) !== null) &&
      ["logloss","baseline_logloss","rmse","baseline_rmse"].every(k => numericRatio(m[k],0) !== null);
  }
  function entryHistory(model) {
    const holdout = model.holdout, matched = holdout?.matched_intraday;
    const block = chartNode("div","v3-chart-block");
    block.append(chartNode("h5","","歷史留置診斷｜最近登錄版本"),
      chartNode("p","v3-chart-muted",timeText(model.trained_at)+" · "+model.version.slice(0,12)+" · 非自動選擇"));
    const families = ["daily","minute","fused"];
    if (!families.every(f => entryMetricsValid(matched?.[f])) ||
        !families.every(f => matched[f].rows === matched.daily.rows && matched[f].dates === matched.daily.dates)) {
      block.append(chartNode("p","v3-chart-empty","同樣本歷史指標缺失或無法核對。"));return block;
    }
    block.append(chartNode("p","v3-chart-muted", "盤中共同樣本 "+matched.daily.rows+"筆／"+matched.daily.dates+"日；Brier、LogLoss及RMSE越低越好。"));
    for (const family of families) {
      const m=matched[family], accuracy=numericRatio(m.accuracy,0,1);
      const row=chartNode("div","v3-chart-model");
      const header=chartNode("div","v3-chart-model-heading");
      header.append(chartNode("span","",entryFamilies[family]+" · 分類準確率"),chartNode("strong","v3-chart-probability",percentText(accuracy)));
      const track=chartNode("div","v3-chart-track");track.setAttribute("aria-hidden","true");
      track.append(barSegment(family === "minute" ? "c0" : family === "fused" ? "c1" : "unknown",accuracy));
      row.append(header,track,chartNode("p","v3-chart-muted",
        "Brier "+entryMetric(m.brier,1)+"／基準 "+entryMetric(m.baseline_brier,1)+
        " · LogLoss "+entryMetric(m.logloss)+"／"+entryMetric(m.baseline_logloss)+
        " · RMSE "+percentText(numericRatio(m.rmse,0))));
      block.append(row);
    }
    if (entryMetricsValid(holdout.next_session)) {
      const m=holdout.next_session;
      block.append(chartNode("p","v3-chart-muted","隔日開盤歷史樣本 "+m.rows+"筆；分類準確率 "+percentText(numericRatio(m.accuracy,0,1))+
        " · Brier "+entryMetric(m.brier,1)+" · RMSE "+percentText(numericRatio(m.rmse,0))));
    }
    const price=chartNode("div","v3-chart-section");
    price.append(chartNode("h5","","歷史選價診斷（不是已成交訂單）"));
    const adaptive=holdout.adaptive_price_policy;
    for (const slot of Object.keys(entrySlots)) {
      const v2=adaptive?.[slot], p=v2 ? v2.holdout?.gated : holdout.price_policy?.[slot];
      if (!p || !count(p.complete_signals) || !count(p.selected) || !count(p.assumed_fills) ||
          p.assumed_fills > p.selected || p.selected > p.complete_signals || !count(p.unknown_signals)) {
        price.append(chartNode("p","v3-chart-muted",entrySlots[slot]+"：資料不足"));continue;
      }
      const net=numericRatio(v2 ? p.net_per_signal : p.mean_net_per_complete_signal);
      const gate=v2 ? (v2.validation_gate_passed === true ? "V2研究門檻通過" : "V2門檻未通過／待驗證") : "V1歷史策略";
      price.append(chartNode("p","v3-chart-muted",entrySlots[slot]+" · "+gate+" · 選價"+p.selected+
        "／完整"+p.complete_signals+" · 假設成交"+p.assumed_fills+" · 未知"+p.unknown_signals+
        " · 每完整訊號淨報酬 "+percentText(net,true)));
    }
    block.append(price);return block;
  }
  function entryScoreValid(row,data,models) {
    const signal=observationTime(row?.signal_at), created=observationTime(row?.created_at);
    if (!row || row.schema !== entrySchema || row.scope !== "TWSE2330" || row.horizon !== data.horizon ||
        row.research_only !== true || row.servable !== false || !models.some(m => m.version === row.version) ||
        !isDigest(row.input_sha256) || !isDigest(row.artifact_sha256) || !Object.hasOwn(entrySlots,row.slot) ||
        signal === null || created === null || created < signal ||
        created-signal > (row.slot === "next_session" ? 300000 : 45000)) return false;
    const keys=row.slot === "next_session" ? ["daily_next_open"] : ["daily","minute","fused"];
    const scores=row.output?.immediate_entry_scores;
    return scores && Object.keys(scores).length === keys.length && keys.every(key =>
      scores[key]?.probability_calibrated === false && numericRatio(scores[key].raw_probability,0,1) !== null &&
      numericRatio(scores[key].net_return_score) !== null);
  }
  function entryLive(row, stale) {
    const block=chartNode("div","v3-chart-section");
    block.append(chartNode("h5","",entrySlots[row.slot]+"｜最近保存"),
      chartNode("p","v3-chart-muted","訊號 "+timeText(row.signal_at)+" · 保存 "+timeText(row.created_at)+" · "+row.version.slice(0,12)));
    for (const [key,m] of Object.entries(row.output.immediate_entry_scores)) {
      block.append(chartNode("p","v3-chart-muted",entryFamilies[key]+"：未校準機率 "+percentText(numericRatio(m.raw_probability,0,1))+
        " · 報酬分數 "+percentText(numericRatio(m.net_return_score),true)));
    }
    const choice=row.output?.limit_scenario;
    if (choice?.research_only === true && choice.servable === false && choice.broker_fills_verified === false &&
        choice.tradability_verified === false && choice.broker_fill_probability === null) {
      const limit=numericRatio(choice.candidate_price,0.01,1000000);
      if (choice.status === "research_candidate" && row.context?.status === "ready" && limit !== null) {
        block.append(chartNode("p","v3-chart-muted",(stale?"較舊":"當時")+"保存研究候選價 "+limit.toLocaleString("zh-TW")+" 元／股（非目前有效掛單）"));
      } else if (choice.status === "wait" && choice.candidate_price === null) {
        block.append(chartNode("p","v3-chart-muted","當時策略：觀望，未選出合格買價。"));
      } else block.append(chartNode("p","v3-chart-muted","當時選價受阻或未能核對；不顯示價格。"));
    } else block.append(chartNode("p","v3-chart-muted","選價證據不足；不顯示價格。"));
    const result=row.outcome?.result;
    const valid=result?.research_only === true && result.servable === false && result.broker_fills_verified === false &&
      result.tradability_verified === false;
    if (valid && result.status === "observed_price_only_proxy") {
      const realized=numericRatio(result.immediate?.net_proxy_return);
      const status=result.limit_scenario?.status;
      const descriptions={wait:"觀望",assumed_not_filled:"未穿價",assumed_fill:"假設穿價成交",unknown:"未知"};
      block.append(chartNode("p","v3-chart-muted", "成熟價格代理報酬 "+percentText(realized,true)+
        " · 限價結果 "+(Object.hasOwn(descriptions,status)?descriptions[status]:"未知")+
        (status==="assumed_fill"?" · 限價代理報酬 "+percentText(numericRatio(result.limit_scenario.net_per_signal),true):"")));
    } else block.append(chartNode("p","v3-chart-muted",valid && result.status === "blocked_data" ? "結算證據不足" :
      valid && result.status === "excluded_holder_action" ? "持有期間公司行動，依價格代理目標排除" : "尚未成熟或未結算"));
    return block;
  }
  function renderEntryCharts(items,stale) {
    $("v3-entry-dashboard").hidden = !isResearchStock();
    $("v3-entry-chart-status").textContent=stale ?
      "沿用較舊紀錄，非新預測或有效掛單。" : "已登錄歷史績效與實際保存的事前研究紀錄；不在查詢時訓練。";
    for (const data of items) {
      const node=$("v3-entry-chart-"+data.horizon+"d"),entry=data.entry_research;
      if (!entry || entry.status === "unavailable" || entry.schema !== entrySchema || entry.scope !== "TWSE2330" ||
          entry.horizon !== data.horizon || entry.research_only !== true || entry.servable !== false ||
          entry.probability_calibrated !== false || entry.broker_fills_verified !== false ||
          !Array.isArray(entry.models) || entry.models.length>200 || !Array.isArray(entry.scores) || entry.scores.length>100) {
        chartEmpty(node,"整合模型資料尚未取得或無法驗證。");continue;
      }
      const models=entry.models.filter(m=>isDigest(m?.version)&&observationTime(m.trained_at)!==null);
      if (models.length!==entry.models.length || new Set(models.map(m=>m.version)).size!==models.length) {
        chartEmpty(node,"整合版本資料無法核對。");continue;
      }
      if (!models.length) {chartEmpty(node,"尚無已登錄整合模型。");continue;}
      const latest=[...models].sort((a,b)=>observationTime(b.trained_at)-observationTime(a.trained_at))[0];
      const history=entryHistory(latest);
      node.replaceChildren(history);
      const live=chartNode("div","v3-chart-block");
      live.append(chartNode("h5","","事前研究紀錄（不等於目前推薦）"));
      const scores=entry.scores.filter(row=>entryScoreValid(row,data,models));
      if (scores.length!==entry.scores.length ||
          new Set(scores.map(row=>row.slot+":"+row.signal_at+":"+row.version)).size!==scores.length) {
        live.append(chartNode("p","v3-chart-empty","事前紀錄格式或身分無法核對，暫不顯示預測分數。"));
      } else if (!scores.length) {
        live.append(chartNode("p","v3-chart-empty","尚未保存任何真實整合模型事前分數；歷史績效不代表目前機率。"));
      } else {
        live.append(chartNode("p","v3-chart-muted","近期保存 "+scores.length+"筆（展示上限100筆）；各時點最近保存版本可能不同。"));
        for (const slot of Object.keys(entrySlots)) {
          const latestScore=scores.filter(row=>row.slot===slot).sort((a,b)=>observationTime(b.created_at)-observationTime(a.created_at))[0];
          if (latestScore) live.append(entryLive(latestScore,stale));
        }
      }
      if (entry.settlement_status==="unavailable") live.append(chartNode("p","v3-chart-empty","結算資料暫時無法驗證。"));
      else if (Array.isArray(entry.forward_comparison) && entry.forward_comparison.length<=800 &&
          entry.automatic_selection===false) {
        const rows=entry.forward_comparison.filter(row=>row?.horizon===data.horizon && row.version===latest.version &&
          Object.hasOwn(entrySlots,row.slot) && row.research_only===true && row.servable===false &&
          row.automatic_selection===false && row.broker_fills_verified===false && count(row.observed_dates) && count(row.signals) &&
          row.observed_dates<=row.signals);
        if(rows.length) {
          const perf=chartNode("div","v3-chart-section");
          perf.append(chartNode("h5","","最近登錄版本的前瞻比較（不自動換版）"));
          for(const row of rows) {
            perf.append(chartNode("p","v3-chart-muted",entrySlots[row.slot]+"：成熟 "+row.observed_dates+"日／保存 "+row.signals+"筆"+
              (row.comparison_ready===true?" · 描述性比較":" · 樣本不足")));
            for (const key of Object.keys(entryFamilies)) {
              const m=row.matched_families?.[key];
              if (m && row.observed_dates>0 && m.rows===row.observed_dates) perf.append(chartNode("p","v3-chart-muted",
                entryFamilies[key]+" · Brier "+entryMetric(m.brier,1)+" · RMSE "+percentText(numericRatio(m.rmse,0))));
            }
          }
          live.append(perf);
        }
      }
      node.append(live);
    }
  }
  function renderObservationCharts(items, stale) {
    if (!isResearchStock()) { resetCharts(""); return; }
    $("v3-observation-dashboard").hidden = false;
    renderMinuteCharts(items, stale);
    renderEntryCharts(items, stale);
    $("v3-chart-status").textContent = stale
      ? "沿用較舊研究紀錄；更新未驗證，圖表不是新預測。"
      : "已讀取保存紀錄；自動更新沿用現有狀態查詢，不額外請求行情。";
    for (const data of items) {
      const node = $("v3-chart-" + data.horizon + "d");
      const records = data.prospective.map((row) => chartRecord(row, data));
      if (records.some((row) => row === null) ||
        new Set(records.map((row) => row.row.record_sha256)).size !== records.length) {
        chartEmpty(node, "觀測身分或格式無法核對，暫不繪圖。"); continue;
      }
      const groups = recordsBySignal(records);
      node.replaceChildren(chartMetrics(records, data.historical_replay.length));
      if (groups.length) node.append(latestComparison(groups[groups.length - 1]), historyChart(groups));
    }
  }
  function resetStock() {
    $("v3-evening-cycle").hidden = true;
    $("v3-evening-schedule").hidden = true;
    $("v3-minute-permissions").hidden = true;
    list("v3-cash-results", ["選股後讀取已保存的歷史結果。"]);
    list("v3-entry-results", ["選股後讀取已保存的策略結果。"]);
    const showResearch = isResearchStock();
    resetCharts(showResearch ? "正在讀取2330已保存研究紀錄…" : "此股尚無本批次研究圖表。");
    $("v3-research-progress").hidden = $("v3-research-progress-note").hidden = !showResearch;
    for (const horizon of [3, 5]) $("v3-progress-" + horizon + "d").textContent = "讀取中";
    $("v3-research-progress-note").textContent = showResearch
      ? "正在核對已保存的事前研究觀測。資料未成熟或無法驗證時不計績效。"
      : "";
    $("v3-observation-status").textContent = selected?.exchange === "TWSE" && selected?.symbol === "2330" ? "正在讀取2330已保存的研究觀測…" : "目前僅提供上市2330研究試行；此股尚無本批次觀測。";
    list("v3-observations", ["尚無可顯示的事前觀測；歷史重播與事前結果分開統計。"]);
    $("v3-observation-links").hidden = true;
    $("v3-stock").textContent = selected ? [`${selected.symbol} ${selected.name}`.trim(), selected.exchange === "TPEX" ? "上櫃" : "上市"].join(" · ") : "選擇股票以查看最近保存的狀態";
    $("v3-now-status").textContent = $("v3-limit-status").textContent = selected ? "讀取最近狀態…" : "等待選股";
    $("v3-limit-title").textContent = "開盤掛單研究";
    $("v3-now-return").textContent = $("v3-now-risk").textContent = $("v3-limit-price").textContent = "—";
    $("v3-now-reason").textContent = "尚無經驗證的模型輸出。";
    $("v3-now-detail").textContent = "尚無有效訊號；無法量化進場後的最大跌幅。";
    $("v3-limit-reason").textContent = "尚無通過驗證的限價模型。";
    $("v3-limit-expiry").textContent = "未建立委託計畫";
    $("v3-limit-reference-prices").hidden = true;
    list("v3-limit-reference-prices", []);
    $("v3-limit-detail").textContent = "日線觸及價格不代表委託可成交。";
    list("v3-period-reasons", [selected ? "正在讀取所選股票的資料缺項。" : "選股後查看各期間的資料缺項。"]);
    $("v3-checked-at").textContent = "模型預測時間：尚無有效預測。";
    $("v3-feedback").textContent = selected ? "正在讀取這檔股票最近保存的狀態…" : "選擇股票以查看最近保存的狀態。";
    periods();
  }
  function renderModels(data) {
    if (!data || !Array.isArray(data.models)) throw new Error("invalid model status");
    $("v3-trust-status").textContent = "待驗證";
    $("v3-model-version").textContent = "尚無核准版本";
    $("v3-model-summary").textContent = `全站研究登錄 ${data.registered_artifacts} 筆；目前沒有可服務的 V3 模型。`;
    const models = [...data.models].sort((a, b) => Number(b.artifact_kind === "evaluation_report") - Number(a.artifact_kind === "evaluation_report"));
    const messages = models.slice(0, 6).map((model) => {
      const horizon = model.horizon === 1 ? "隔日" : `${model.horizon} 日`;
      const blocker = (model.blockers || []).find((code) => code !== "production_runtime_and_review_not_approved");
      return `${horizon}研究 · ${model.version} · ${reasonText(blocker)} 登錄時間：${timeText(model.created_at)}`;
    });
    if (models.length > 6) messages.push(`另有 ${models.length - 6} 筆歷史研究版本，尚非可服務模型。`);
    list("v3-model-reasons", messages.length ? messages : ["尚無可核對的模型登錄；不產生示範勝率。"]);
  }
  function validOverview(data, stock) {
    const products = { intraday: "3d", next_limit: "1d", "3d": "3d", "5d": "5d", "6m": "6m", "12m": "12m" };
    return data?.symbol === stock.symbol && data.exchange === stock.exchange && Array.isArray(data.model_status?.models)
      && Number.isInteger(data.model_status.registered_artifacts) && data.model_status.registered_artifacts >= 0
      && data.model_status.models.length === data.model_status.registered_artifacts && data.model_status.models.length <= 200
      && data.model_status.models.every((model) => typeof model.version === "string" && Array.isArray(model.blockers))
      && Object.entries(products).every(([key, horizon]) => data.products?.[key]?.symbol === stock.symbol
        && data.products[key].exchange === stock.exchange && data.products[key].horizon === horizon && Array.isArray(data.products[key].missing));
  }
  function render(data, { cached = false, stale = false } = {}) {
    const grants = $("v3-minute-permissions");
    const permissions = data.minute_permissions;
    grants.hidden = stale || !isResearchStock() || !permissions;
    if (!grants.hidden) {
      const names = { m1: "M1 盤中", fixed: "固定日期盤後", daily: "每日盤後" };
      list("v3-minute-permission-list", Object.entries(names).map(([scope, label]) => {
        const grant = permissions[scope];
        const expiry = Date.parse(grant?.expires_at);
        if (grant?.status !== "verified" || !Number.isFinite(expiry)) return `${label} · 未通過本機預檢`;
        if (expiry <= Date.now()) return `${label} · 本機授權紀錄已到期`;
        return `${label} · 已通過本機預檢，有效至 ${timeText(grant.expires_at)}`;
      }));
    }
    const schedule = $("v3-evening-schedule");
    const scheduled = data.evening_schedule;
    schedule.hidden = stale || !isResearchStock() || !scheduled;
    if (!schedule.hidden) {
      schedule.textContent = scheduled.status === "scheduled" && Number.isFinite(Date.parse(scheduled.next_fixed_at))
        ? `盤後下次固定觸發 ${timeText(scheduled.next_fixed_at)} · 休市時略過行情作業`
        : scheduled.status === "disabled" ? "盤後排程目前停用" : "盤後排程時間未能查證";
    }
    const cycle = data.evening_cycle;
    const evening = $("v3-evening-cycle");
    evening.hidden = stale || !isResearchStock() || !Array.isArray(cycle?.phases);
    if (!evening.hidden) {
      const phaseNames = { official_daily: "官方日 K", prediction: "20:00 研究預測", market_news: "新聞及市場資料",
        minute_and_fixed_settlement: "分鐘 K 與固定日期結算", daily_settlement_and_learning: "每日結算與研究訓練", monthly_retrain: "月度檢查" };
      const phaseStates = { running: "進行中", complete: "完成", blocked: "等資料或授權", failed: "失敗",
        not_due: "今天無須執行", not_started: "尚未開始", unconfirmed: "執行狀態待確認" };
      const phaseDetails = {
        blocked_source_permission: "授權不足", approved_news_scope_missing: "新聞來源授權未設定",
        missed_20_05_no_backfill: "已過 20:05，當次預測未執行", current_2330_daily_bar_unconfirmed: "等待當日 2330 日 K",
        official_daily_after_prediction_cutoff: "日 K 已入庫，20:00 後才可用",
        market_control_unconfirmed: "市場資料同步待確認", received_incomplete_session: "分鐘 K 尚未齊全",
        accumulating_mature_candidate_outcomes: "成熟樣本不足，本輪未訓練", no_forward_scores: "尚無可結算的進場紀錄",
        no_inputs: "尚無可評估的輸入", pending_maturity: "等待持有期到期",
        blocked_data: "等資料或完整性驗證", timeout: "作業逾時",
        official_daily_validation_failed: "官方日 K 封存驗證失敗", child_report_unavailable: "子工作報告讀取失敗",
      };
      const summary = { running: "進行中", completed: "已完成", completed_with_blocks: "已結束，部分等資料或授權",
        failed: "有步驟失敗", interrupted_or_stale: "狀態久未更新",
        blocked_calendar: "交易日曆無法驗證，未啟動市場作業", closed_session: "今日非交易日，無須執行盤後研究" };
      const outcomeLabels = { observed_price_only_proxy: "已結算", pending_maturity: "待到期",
        blocked_data: "證據不足", excluded_holder_action: "股務事件排除" };
      const trainingLabels = { cash: "現金報酬模型", adaptive: "自適應選價", monthly_cash: "月度現金報酬模型" };
      const trainingStates = { blocked_data: "證據不足", accumulating_mature_candidate_outcomes: "累積成熟樣本",
        busy: "等待其他作業", unchanged_inputs: "沿用既有資料", ready_to_retrain: "可檢查訓練資格",
        research_candidate_registered: "已保存研究候選", forward_adaptive_candidate_registered: "已保存研究候選",
        existing_research_candidate: "沿用研究候選", existing_forward_adaptive_candidate: "沿用研究候選" };
      const sourceLabels = { news: "公司公告", market: "含息大盤", institutional: "前一交易日法人", revenue: "月營收" };
      const sourceStates = { committed: "已保存", not_due: "未到更新時間", already_attempted_today: "今日已嘗試，成果待確認",
        cooldown: "等候來源重試", blocked_permission: "授權不足", blocked_local_evidence: "本機證據待確認",
        blocked_source: "來源資料受阻", blocked_prior_official_session: "前一交易日待確認", failed: "同步失敗", busy: "作業進行中" };
      $("v3-evening-summary").textContent = "盤後工作 · " + (summary[cycle.status] || "狀態待確認");
      $("v3-evening-updated").textContent = `最後更新 ${timeText(cycle.updated_at)}${cycle.can_shutdown === true && !cached ? " · 此批工作已結束，可關機" : ""}`;
      list("v3-evening-phases", cycle.phases.filter((phase) => Object.hasOwn(phaseNames, phase.name))
        .flatMap((phase) => {
          const detail = Object.hasOwn(phaseDetails, phase.reason) ? phaseDetails[phase.reason] : null;
          const minutes = phase.verified_minutes === 266 ? "266 根分鐘 K 已確認" : null;
          const heading = [phaseNames[phase.name], detail || phaseStates[phase.state] || "待確認", minutes].filter(Boolean).join(" · ");
          if (phase.source_checks) {
            return [heading, ...Object.entries(sourceLabels).flatMap(([source, label]) => {
              const status = phase.source_checks[source];
              return Object.hasOwn(sourceStates, status) ? [`${label} · ${sourceStates[status]}`] : [];
            })];
          }
          if (phase.training_checks) {
            const checks = Object.entries(trainingLabels).flatMap(([family, label]) => [3, 5].flatMap((horizon) => {
              const status = phase.training_checks[family]?.horizons?.[horizon]?.status;
              return Object.hasOwn(trainingStates, status) ? [`${label} · ${horizon} 日 ${trainingStates[status]}`] : [];
            }));
            return [heading, ...checks];
          }
          if (phase.name !== "minute_and_fixed_settlement") return [heading];
          const outcomes = [3, 5].flatMap((horizon) => {
            const counts = phase.outcome_states_by_horizon?.[horizon];
            const states = Object.entries(outcomeLabels).flatMap(([state, label]) => {
              const count = counts?.[state];
              return Number.isSafeInteger(count) && count > 0 ? [`${label} ${count} 個情境`] : [];
            });
            return states.length ? [`${horizon} 日研究結算 · ${states.join("、")}`] : [];
          });
          return [heading, ...outcomes];
        }));
    }
    const now = data.products.intraday, limit = data.products.next_limit;
    $("v3-now-status").textContent = $("v3-limit-status").textContent = "待驗證 · 暫不評級";
    $("v3-now-reason").textContent = now.reason || reasonText("no_approved_serving_model");
    $("v3-now-detail").textContent = `模型資料截至：${timeText(now.data_as_of)}。尚無有效訊號，無法量化進場後最大跌幅；不以新聞偏多代替量價或風險驗證。`;
    $("v3-limit-reason").textContent = limit.reason || "成交條件與淨收益未完成驗證。";
    $("v3-limit-reference-prices").hidden = true;
    list("v3-limit-reference-prices", []);
    $("v3-limit-title").textContent = "開盤掛單研究";
    $("v3-limit-price").textContent = "—";
    $("v3-limit-expiry").textContent = "未建立委託計畫";
    $("v3-limit-detail").textContent = "日線觸及價格不代表委託可成交。";
    const preview = limit.research_preview;
    const expired = Date.parse(preview?.expires_at) <= Date.now();
    const taipeiDate = new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Taipei"}).format(new Date());
    if (!stale && preview?.research_only === true && preview.servable === false && Number.isFinite(Date.parse(preview.expires_at))
        && (!expired || preview.target_date === taipeiDate)
        && Array.isArray(preview.rows) && preview.rows.length === 2) {
      const session = new Date(preview.target_date + "T00:00:00+08:00");
      if (Number.isFinite(session.getTime())) {
        const date = new Intl.DateTimeFormat("zh-TW", {
          timeZone: "Asia/Taipei", month: "numeric", day: "numeric", weekday: "short",
        }).format(session);
        $("v3-limit-title").textContent = date + " 開盤掛單研究";
      }
      const prices = preview.rows.filter((row) => row.limit_status === "research_candidate" && row.candidate_price);
      $("v3-limit-status").textContent = expired ? "盤前紀錄已到期 · 等待驗證" : "等待驗證";
      $("v3-limit-price").textContent = prices.length
        ? prices.map((row) => `${row.horizon} 日 ${row.candidate_price} 元／股`).join(" · ")
        : "無研究掛單價";
      $("v3-limit-expiry").textContent = timeText(preview.expires_at);
      $("v3-limit-reason").textContent = expired ? "盤前研究窗口已結束，以下為當日留存紀錄。" : "成交後的獲利機率仍待驗證。";
      const openingEstimates = preview.rows.flatMap((row) => {
        const estimate = numericRatio(row.estimated_net_return);
        return estimate === null ? [] : [`${row.horizon} 日 ${percentText(estimate, true)}`];
      });
      const opening = openingEstimates.length ? `開盤進場估計淨報酬為 ${openingEstimates.join("、")}。掛單成交的報酬另外結算。` : "";
      $("v3-limit-detail").textContent = `採 ${preview.price_session} 收盤 ${preview.reference_price} 元及近 21 個交易日資料。${opening}觸價不保證成交。`;
      const reference = limit.research_reference_prices;
      if (reference?.research_only === true && reference.servable === false && Array.isArray(reference.rows)) {
        const textPrice = (value) => typeof value === "string" && /^\d+(?:\.\d+)?$/.test(value)
          ? `${Number(value).toLocaleString("zh-TW")} 元／股` : "沒有候選價";
        const regions = reference.rows.filter((row) => row.exploratory_price);
        if (regions.length) {
          $("v3-limit-price").textContent = regions.map((row) => `${textPrice(row.exploratory_price)}（${row.horizon} 日研究）`).join(" · ");
        }
        const labels = reference.rows.map((row) => {
          const plan = preview.rows.find((item) => item.horizon === row.horizon);
          const exit = typeof row.exit_date === "string" ? row.exit_date.slice(5).replace("-", "/") : "未定";
          if (!row.exploratory_price) {
            const blocked = plan?.context_status && plan.context_status !== "ready";
            return `${row.horizon} 日｜無研究掛單價${blocked ? "（持有期資料待確認）" : ""} · 出場日 ${exit}`;
          }
          const perSignal = numericRatio(row.expected_net_per_signal_score);
          const estimate = perSignal !== null ? ` · 每訊號估計淨報酬 ${percentText(perSignal, true)}（含未成交）` : "";
          const kind = row.price_kind === "research_candidate" ? "研究候選" : "探索性研究";
          return `${row.horizon} 日｜${kind} · 假設 ${preview.target_date.slice(5).replace("-", "/")} 成交，${exit} 收盤出場 · 成交後勝率待驗證${estimate}`;
        });
        const benchmark = reference.rows[0]?.fixed_discount_price;
        if (benchmark) labels.push(`固定折價對照 ${textPrice(benchmark)}`);
        list("v3-limit-reference-prices", labels);
        $("v3-limit-reference-prices").hidden = false;
      }
    }
    periods(data);
    const periodReasons = Object.entries(labels).map(([key, label]) => {
      const item = data.products[key];
      const candidate = item.research_candidate;
      if (candidate) {
        const diagnostic = candidate.historical_diagnostic;
        const error = (ratio) => (ratio * 100).toFixed(2);
        return `${label}研究版 · 訓練 ${candidate.training_samples} 筆、${candidate.nonoverlapping_windows} 段不重疊持有期 · 凍結於 ${timeText(candidate.trained_at)}。歷史診斷 ${diagnostic.sample_count} 筆，模型誤差 ${error(diagnostic.absolute_error)} 個百分點，訓練平均基準 ${error(diagnostic.constant_baseline_absolute_error)}、零超額基準 ${error(diagnostic.zero_baseline_absolute_error)}。獨立前瞻驗證 ${candidate.independent_oos_samples} 筆。`;
      }
      const missing = [...new Set(item.missing || [])].slice(0, 3).map(reasonText).join(" ");
      return `${label}：${missing} 資料截至：${timeText(item.data_as_of)}。`;
    });
    list("v3-period-reasons", periodReasons);
    const cash = data.model_status.historical_cash_results;
    const cashLines = ["3d", "5d"].flatMap((key) => {
      const row = cash?.[key];
      if (!row || !Number.isInteger(row.count) || row.count <= 0 || !Number.isInteger(row.positive_count)
          || row.positive_count < 0 || row.positive_count > row.count) return [];
      const rate = ((100 * row.positive_count) / row.count).toFixed(2);
      return [`${labels[key]}條件式淨報酬為正 ${rate}%（${row.positive_count}／${row.count} 筆）。${row.since || "起日未記錄"}～${row.until || "迄日未記錄"}，曾檢視的歷史評估，策略成交勝率尚未驗證。`];
    });
    list("v3-cash-results", cashLines.length ? cashLines : ["這檔股票尚無可顯示的歷史淨獲利比例。"]);
    if (!isResearchStock()) list("v3-entry-results", ["這檔股票尚無已保存的 V3 進出場研究。"]);
    renderModels(data.model_status);
    $("v3-checked-at").textContent = `最近狀態讀取：${timeText(data.as_of)}${cached ? "（沿用已讀狀態）" : ""}。這不是新的模型評估或預測時間。`;
    $("v3-feedback").textContent = stale ? "較舊紀錄：狀態檢查失敗或尚待更新，不能當成新的買進訊號。" : "已讀取此股票的研究狀態；沒有核准模型，暫不提供 V3 勝率或評級。";
    const observations = selected && cache.get(keyOf(selected))?.observations;
    if (observations) renderObservations(observations, stale || cache.get(keyOf(selected)).observationsStale);
  }
  function renderObservations(items, stale = false) {
    const lines = [];
    const entryLines = [];
    items.forEach((data) => {
      const entry = data.entry_research;
      if (entry?.research_only === true && entry.servable === false) {
        const models = Array.isArray(entry.models) ? entry.models : [];
        const newest = [...models].sort((a, b) => String(b.trained_at).localeCompare(String(a.trained_at)))[0];
        const nextSession = newest?.holdout?.adaptive_price_policy?.next_session;
        const gate = nextSession?.holdout?.gated;
        const validation = nextSession?.validation;
        if (nextSession?.validation_gate_passed === false && Number.isInteger(validation?.assumed_fills)) {
          const reasons = [];
          if (nextSession.reasons.includes("validation_fills_below_10")) reasons.push("假設成交不足 10 筆");
          if (nextSession.reasons.includes("validation_net_not_positive")) reasons.push("扣費後平均報酬未達正值");
          if (nextSession.reasons.includes("validation_utility_lower_bound_not_positive")) reasons.push("扣除下檔風險後的統計下界未達正值");
          if (nextSession.reasons.includes("validation_fold_instability")) reasons.push("各驗證期間表現不穩定");
          const net = percentText(numericRatio(validation.net_per_signal), true);
          entryLines.push(`${data.horizon} 日驗證未通過：${validation.assumed_fills} 筆假設成交，扣費後每訊號平均 ${net}。${reasons.join("、")}。`);
        }
        if (Number.isInteger(gate?.signals) && gate.signals > 0 && gate.selected === 0) {
          entryLines.push(`${data.horizon} 日隔日選價回放：${gate.signals} 個訊號採等待，${gate.assumed_fills} 筆假設成交，無成交勝率。`);
        }
        const latest = (Array.isArray(entry.scores) ? entry.scores : [])
          .filter((row) => row.slot === "next_session" && row.research_only === true && row.servable === false)
          .sort((a, b) => String(b.signal_at).localeCompare(String(a.signal_at)))[0];
        if (latest) {
          const price = latest.output?.limit_scenario?.candidate_price;
          const hasPrice = typeof price === "string" && /^\d+(?:\.\d+)?$/.test(price) && Number(price) > 0;
          entryLines.push(`${data.horizon} 日最近保存的研究訊號 ${timeText(latest.signal_at)}，${hasPrice ? `研究候選價 ${price} 元／股` : "未產生研究掛單價"}。出場以持有期末收盤評估。`);
        } else {
          entryLines.push(`${data.horizon} 日尚無已保存的隔日掛單訊號。`);
        }
      }
      const live = data.prospective, settled = live.filter((r) => r.result_status === "settled_research");
      lines.push(`${data.horizon}日｜已保存事前研究觀測 ${live.length} 筆、其中已成熟 ${settled.length} 筆（最近最多100筆；排程觸發方式未驗證）；歷史工程重播 ${data.historical_replay.length} 筆（非事前預測）。`);
      const chosen = data.runtime_status.filter((r) => r.selected_for_next_job);
      chosen.forEach((r) => lines.push(`${data.horizon}日 · ${r.model_id === "2330-C1-logistic-runtime-v1" ? "C1 固定研究候選" : "C0 保留基準"} · ${r.model_version}：${r.status === "cost_calendar_preflight_ready" ? "成本與日曆預檢就緒，仍需當日資料及有效時間" : "證據或有效時間不足，暫停推論"}。`));
      if (live.length) {
        const latest = [...live].sort((a, b) => String(b.signal_at).localeCompare(String(a.signal_at)))[0];
        lines.push(`${data.horizon}日最近訊號：${timeText(latest.signal_at)}；實際保存：${timeText(latest.prediction_created_at)}。`);
      }
    });
    list("v3-entry-results", entryLines.length
      ? [...(stale ? ["沿用較舊的保存紀錄。"] : []), ...entryLines]
      : ["尚無可讀取的 V3 進出場研究。"]);
    if (selected?.exchange === "TWSE" && selected?.symbol === "2330") {
      const summaries = [];
      for (const data of items) {
        const observed = data.prospective.length;
        const mature = data.prospective.filter((record) => record.result_status === "settled_research").length;
        $("v3-progress-" + data.horizon + "d").textContent = `觀測${observed}筆 · 結算${mature}筆`;
        const chosen = data.runtime_status.filter((record) => record.selected_for_next_job);
        const ready = chosen.filter((record) => record.status === "cost_calendar_preflight_ready").length;
        summaries.push(`${data.horizon}日已選候選${ready}/${chosen.length}通過成本與日曆預檢；近期歷史重播${data.historical_replay.length}筆`);
      }
      $("v3-research-progress-note").textContent =
        `${stale ? "沿用較舊資料；" : ""}${summaries.join("。")}。近期最多100筆；歷史重播不是事前預測，預檢通過也不代表正式買進勝率。`;
    }
    $("v3-observation-status").textContent = stale ? "沿用較舊研究觀測；尚未確認更新，不是新的評估。" : "2330 · 僅查閱既有研究紀錄，不在選股時訓練；缺成熟結果不代表零報酬。";
    list("v3-observations", lines);
    $("v3-observation-links").hidden = false;
    renderObservationCharts(items, stale);
  }
  async function loadObservations(stock, key, version, signal) {
    if (stock.exchange !== "TWSE" || stock.symbol !== "2330") return;
    try {
      const items = await Promise.all([3, 5].map((h) => json(`/api/v3/research-observations/2330/?horizon=${h}d`, signal)));
      if (version !== generation || !selected || keyOf(selected) !== key || signal.aborted) return;
      if (!items.every((d, i) => d.symbol === stock.symbol && d.exchange === stock.exchange && d.horizon === [3, 5][i]
        && d.research_only === true && d.servable === false && Array.isArray(d.prospective) && d.prospective.length <= 100
        && Array.isArray(d.historical_replay) && d.historical_replay.length <= 100
        && Array.isArray(d.runtime_status) && d.runtime_status.length <= 30)) throw new Error("invalid observation identity");
      const entry = cache.get(key);
      if (entry) { entry.observations = items; entry.observationsStale = false; }
      renderObservations(items);
    } catch (error) {
      if (version !== generation || !selected || keyOf(selected) !== key) return;
      const retained = cache.get(key);
      if (retained?.observations) { retained.observationsStale = true; renderObservations(retained.observations, true); return; }
      resetCharts("觀測資料暫時無法取得；未知不算0，也不繪製示範數據。");
      $("v3-progress-3d").textContent = $("v3-progress-5d").textContent = "無法驗證";
      $("v3-research-progress-note").textContent = "觀測資料讀取失敗；未知不算0筆，也不代表沒有成熟結果。";
      $("v3-observation-status").textContent = "研究觀測暫時無法讀取；不假設已有事前預測或成熟績效。";
      list("v3-entry-results", ["進出場研究暫時無法讀取。"]);
      list("v3-observations", ["行情、新聞及其他模型狀態仍各自運作。"]);
      $("v3-observation-links").hidden = true;
    }
  }
  async function json(url, signal) {
    const response = await fetch(url, { credentials: "same-origin", cache: "no-store", signal });
    if (!response.ok) {
      const error = new Error("status unavailable");
      error.status = response.status; error.retryAfter = response.headers.get("Retry-After");
      recordRateLimit(error);
      throw error;
    }
    if (!/^application\/json(?:\s*;|$)/i.test(response.headers.get("Content-Type") || "")) throw new Error("non-json status");
    return response.json();
  }
  function recordRateLimit(error) {
    if (error.status !== 429) return false;
    const now = Date.now(), value = String(error.retryAfter ?? "").trim();
    const absolute = /GMT$/i.test(value) ? Date.parse(value) : NaN;
    const seconds = /^\d+$/.test(value) ? Number(value) : (absolute - now) / 1000;
    const delay = Number.isFinite(seconds) ? Math.max(10, Math.min(3600, seconds)) * 1000 : 30_000;
    retryAt = Math.max(retryAt, now + delay);
    return true;
  }
  function schedule(delay = TTL) {
    if (timer) window.clearTimeout(timer);
    timer = null;
    if (selected && !document.hidden) timer = window.setTimeout(() => update(), Math.max(1000, delay));
  }
  async function update() {
    if (!selected || document.hidden || inFlight) return;
    if (Date.now() < retryAt) { $("v3-feedback").textContent = "查詢頻率已達上限，待允許時間後自動檢查；不產生新評級。"; schedule(retryAt - Date.now()); return; }
    const stock = selected, key = keyOf(stock), version = generation;
    const abort = new AbortController(); controller = abort; inFlight = true;
    panel.setAttribute("aria-busy", "true"); $("v3-refresh").disabled = true;
    let timedOut = false, delay = TTL;
    const timeout = window.setTimeout(() => { timedOut = true; abort.abort(); }, 8000);
    try {
      const data = await json(`/api/v3/overview/${encodeURIComponent(stock.symbol)}/?market=${encodeURIComponent(stock.exchange)}`, abort.signal);
      if (version !== generation || !selected || keyOf(selected) !== key || abort.signal.aborted) return;
      if (!validOverview(data, stock)) throw new Error("stock identity mismatch");
      const retainedObservations = cache.get(key)?.observations;
      cache.delete(key); cache.set(key, { data, receivedAt: Date.now(), observations: retainedObservations, observationsStale: true });
      if (cache.size > 30) cache.delete(cache.keys().next().value);
      render(data); loadCoverage();
      await loadObservations(stock, key, version, abort.signal);
    } catch (error) {
      if (version !== generation || !selected || keyOf(selected) !== key) return;
      const old = cache.get(key);
      if (old) render(old.data, { cached: true, stale: true });
      else {
        if (isResearchStock()) resetCharts("狀態查詢失敗；研究圖表暫時無法驗證。");
        $("v3-now-status").textContent = $("v3-limit-status").textContent = "暫無法驗證";
        $("v3-feedback").textContent = timedOut ? "狀態查詢逾時，稍後重試。行情與新聞仍各自更新。" : "V3 狀態暫時無法取得，未產生新評級；行情與新聞仍各自更新。";
        periods({});
      }
      delay = error.status === 429 ? retryAt - Date.now() : 30_000;
    } finally {
      window.clearTimeout(timeout);
      if (version === generation && selected && keyOf(selected) === key) {
        inFlight = false; controller = null; panel.setAttribute("aria-busy", "false"); $("v3-refresh").disabled = false; schedule(delay);
      }
    }
  }
  async function loadCoverage() {
    if (coverageInFlight || document.hidden || coverageAt && Date.now() - coverageAt < 300_000) return;
    coverageInFlight = true;
    const abort = new AbortController(); coverageController = abort;
    const timeout = window.setTimeout(() => abort.abort(), 8000);
    try {
      const data = await json("/api/v3/data-coverage/", abort.signal);
      const names = { prices: "日線", fundamentals: "財報", news: "新聞修訂", companies: "公司主檔", calendars: "交易日曆", corporate_actions: "公司行為", action_coverage: "行為完整證明", long_labels: "成熟長期標籤" };
      list("v3-coverage", Object.entries(names).map(([key, label]) => {
        const item = data.research_archives?.[key];
        return `${label}：${Number.isInteger(item?.known_version_rows) ? `${item.known_version_rows} 版本列` : "未取得"}${item?.data_from ? `；資料 ${item.data_from.slice(0, 10)} 至 ${item.data_to.slice(0, 10)}` : ""}。`;
      }));
      $("v3-coverage-status").textContent = "僅列已保存研究資料；缺公司行為與成熟驗證不會自動放行模型。";
      coverageAt = Date.now();
    } catch (error) {
      $("v3-coverage-status").textContent = "覆蓋狀態暫時無法取得；不假設資料完整。";
    } finally { window.clearTimeout(timeout); coverageInFlight = false; coverageController = null; }
  }
  function select(stock) {
    if (!stock || typeof stock.symbol !== "string" || !["TWSE", "TPEX"].includes(stock.exchange)) return;
    const key = keyOf(stock);
    if (selected && keyOf(selected) === key && inFlight) return;
    generation += 1;
    if (controller) controller.abort();
    if (timer) window.clearTimeout(timer);
    controller = null; inFlight = false;
    selected = { symbol: stock.symbol, exchange: stock.exchange, name: String(stock.name || "") };
    resetStock(); $("v3-refresh").disabled = false; panel.setAttribute("aria-busy", "false");
    const old = cache.get(key);
    if (old) render(old.data, { cached: true, stale: Date.now() - old.receivedAt >= TTL });
    if (old && Date.now() - old.receivedAt < TTL && (selected.exchange !== "TWSE" || selected.symbol !== "2330" || old.observations)) schedule(TTL - (Date.now() - old.receivedAt));
    else update();
  }
  function clear() {
    generation += 1; selected = null;
    if (controller) controller.abort();
    if (timer) window.clearTimeout(timer);
    controller = null; timer = null; inFlight = false;
    panel.setAttribute("aria-busy", "false"); $("v3-refresh").disabled = true;
    resetStock(); $("v3-feedback").textContent = "選擇股票以查看最近保存的狀態。";
  }
  $("v3-refresh").addEventListener("click", () => update());
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      generation += 1;
      if (controller) controller.abort();
      if (coverageController) coverageController.abort();
      if (timer) window.clearTimeout(timer);
      inFlight = false; controller = null; timer = null; panel.setAttribute("aria-busy", "false");
    } else if (selected) select(selected);
  });
  window.TWStockV3 = Object.freeze({ select, clear });
  if (panel.dataset?.symbol) {
    select({ symbol: panel.dataset.symbol, exchange: panel.dataset.market });
  }
})();
