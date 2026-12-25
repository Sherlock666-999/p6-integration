// Canvas rendering and interaction ported from the original market client.
  function numberValue(value) {
    if (value == null || !/^-?\d+(?:\.\d+)?$/.test(String(value))) return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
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
    ctx.font = '12px "Segoe UI", "Microsoft JhengHei", sans-serif';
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
    ctx.font = '12px "Segoe UI", "Microsoft JhengHei", sans-serif';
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
