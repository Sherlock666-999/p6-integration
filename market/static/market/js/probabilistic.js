(() => {
  const root = document.querySelector("[data-probabilistic]");
  if (!root) return;
  let selection = {symbol: root.dataset.symbol, market: root.dataset.market};
  let controller = null;
  let epoch = 0;
  let charts = [];
  let chartKey = "";
  let lastQuality = null;
  let latestIntraday = null;
  let intradayHistory = [];
  let intradayHorizon = "3";
  let intradayForecast = null;
  const intradayPanel = root.querySelector('[data-horizon-panel="intraday"]');
  const historyControl = root.querySelector("[data-intraday-history]");
  const openingVersion = root.querySelector("[data-opening-version]");
  const qualitySlot = root.querySelector("[data-prob-quality-slot]");
  const overview = Boolean(historyControl);
  const find = name => root.querySelector(`[data-prob="${name}"]`);
  const status = text => { root.querySelector("[data-prob-status]").textContent = text; };
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function setText(node,text,{highlight=false}={}) {
    const next=String(text);
    if (!node || node.textContent===next) return;
    const changed=node.textContent!=="—" && next!=="—";
    node.textContent=next;
    if (highlight && changed && !reducedMotion.matches) {
      for (const animation of node.getAnimations()) animation.cancel();
      node.animate([{opacity:.58},{opacity:1}],{duration:180,easing:"ease-out"});
    }
  }
  const value = (name,text) => setText(find(name),text,{highlight:["open","limit","touch"].includes(name)});
  const finite = n => typeof n === "number" && Number.isFinite(n);
  const number = n => finite(n) ? n.toLocaleString("en-US",{maximumFractionDigits:2}) : "—";
  const metric = n => finite(n) ? n.toFixed(4) : "—";
  const percent = (n, digits=overview ? 1 : 2) => finite(n) ? `${(n * 100).toFixed(digits)}%` : "—";
  const signed = n => finite(n) ? `${n > 0 ? "+" : ""}${percent(n,2)}` : "—";
  const taipeiTime = value => new Date(value).toLocaleString("zh-TW",{timeZone:"Asia/Taipei",hour12:false});
  const openingTime = value => value ? new Date(value).toLocaleString("zh-TW",{
    timeZone:"Asia/Taipei",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"
  }) : "";
  const rangeText = (q, suffix="") => finite(q?.p10) && finite(q?.p90)
    ? `${number(q.p10)}–${number(q.p90)}${suffix}` : "—";

  function returnMetrics(data) {
    return {win:percent(data?.win_probability),net:signed(data?.mean),
      tail:signed(data?.quantiles?.p10),downside:percent(data?.downside),
      loss:percent(data?.loss_probability),cvar:signed(data?.cvar5),samples:data?.samples ?? "—"};
  }

  function updateOpeningReturns(returns) {
    for (const period of ["3","5"]) {
      for (const [key,text] of Object.entries(returnMetrics(returns?.[period]))) {
        value("opening-" + period + "-" + key,text);
      }
    }
  }

  function updateIntradayHorizon() {
    const data = intradayForecast?.returns?.[intradayHorizon];
    for (const [key, text] of Object.entries(returnMetrics(data))) {
      const node = intradayPanel.querySelector('[data-metric="' + key + '"]');
      setText(node,text,{highlight:["win","net","tail"].includes(key)});
    }
    intradayPanel.querySelectorAll("[data-horizon]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.horizon === intradayHorizon));
    });
    const meter = intradayPanel.querySelector("[data-forecast-meter]");
    const probability = data?.win_probability;
    meter.classList.toggle("is-missing", !finite(probability));
    meter.style.setProperty("--fraction", finite(probability) ? Math.max(0,Math.min(1,probability)) : 0);
  }

  function updateOpeningRail(row) {
    const forecast = row?.forecast;
    const q = forecast?.opening_price_quantiles;
    const rail = root.querySelector("[data-open-rail]");
    const readout = root.querySelector("[data-open-marker-readout]");
    rail.hidden = rangeText(q) === "—";
    const marks = {estimate:forecast?.predicted_open,reference:forecast?.reference,
      actual:row?.settlements?.opening?.actual_open};
    value("actualOpen",number(marks.actual));
    readout.textContent = rail.hidden ? "尚無可用價格區間" : "選取標記查看價格";
    if (rail.hidden || !finite(marks[rail.dataset.selected])) delete rail.dataset.selected;
    if (rail.hidden) return;
    const numbers = [q.p10,q.p90,...Object.values(marks).filter(finite)];
    const min = Math.min(...numbers), max = Math.max(...numbers);
    const position = n => max === min ? 50 : 4 + 92 * (n-min) / (max-min);
    rail.style.setProperty("--band-left", `${position(q.p10)}%`);
    rail.style.setProperty("--band-width", `${position(q.p90)-position(q.p10)}%`);
    for (const button of rail.querySelectorAll("button")) {
      const price = marks[button.dataset.openMarker];
      const pin = rail.querySelector('[data-open-pin="' + button.dataset.openMarker + '"]');
      pin.hidden = button.hidden = !finite(price);
      if (button.hidden) {
        button.querySelector("strong").textContent = "";
        button.removeAttribute("aria-label");
        delete button.dataset.readout;
        continue;
      }
      pin.style.setProperty("--marker", `${position(price)}%`);
      button.querySelector("strong").textContent = number(price);
      button.dataset.readout = button.querySelector("span").textContent + " " + number(price) + " 元";
      button.setAttribute("aria-label",button.dataset.readout);
      if (rail.dataset.selected === button.dataset.openMarker) readout.textContent = button.dataset.readout;
    }
  }

  const taipeiDate = new Intl.DateTimeFormat("en-CA",{
    timeZone:"Asia/Taipei",year:"numeric",month:"2-digit",day:"2-digit"
  });
  const pastSession = row => row?.target_session < taipeiDate.format(new Date());
  const isPreview = row => row?.track === "current_preview" || row?.publication_mode === "manual_intraday_current";

  function renderLabel(kind,row,historical=false) {
    const label = root.querySelector(`[data-prob-label="${kind}"]`);
    value(`${kind}Model`,row?.model_version || "—");
    value(`${kind}Cutoff`,row?.data_cutoff ? taipeiTime(row.data_cutoff) : "—");
    const generated = Number.isFinite(Date.parse(row?.generated_at)) ? row.generated_at : null;
    value(kind + "Generated",generated ? taipeiTime(generated) : "—");
    if (kind === "opening") {
      const explanation = find("openingEvidence");
      const scope = lastQuality?.prospective_quality_scope;
      const details = [
        row && ({settled:"已結算",price_only_settled:"價格已結算",partial:"部分已結算",
          pending:"前瞻驗證中"})[row.settlement_status],
        row?.blocked_reason,
        row && scope?.model_version && (row.model_version !== scope.model_version ||
          (scope.calibration_version && row.calibration_version !== scope.calibration_version))
          && "舊模型或校準版本",
        row?.forecast?.reference_conditional_on_known_actions &&
          row.forecast.reference_action_coverage !== "complete" &&
          "參考價的除權息等公司行動資料未確認",
      ].filter(Boolean);
      setText(explanation,details.join("。"));
      explanation.hidden = !details.length;
      const notices = row ? [
        pastSession(row) && "舊紀錄",
        row.blocked_reason ? "資料不足" :
          !finite(row.forecast?.predicted_open) ? "無可用預測" :
          rangeText(row.forecast.opening_price_quantiles) === "—" && "區間資料不足"
      ].filter(Boolean) : ["尚無開盤預測"];
      label.dataset.tone = row && notices.length ? "warning" : "";
      setText(label,[row?.target_session, ...notices].filter(Boolean).join(" · "));
      return;
    }
    label.dataset.tone = "";
    if (!row) {
      label.textContent = kind === "intraday" ? "尚無盤中預測" : "尚無開盤預測";
      return;
    }
    const stale = pastSession(row) ||
      (kind === "intraday" && Date.now()-Date.parse(row.data_cutoff)>20*60000);
    const evidence = historical ? "歷史時點" : stale ? "舊紀錄" : !row.forecast ? "未產生預測" :
      isPreview(row) ? "盤中試算" : row.publication_mode === "launch_preopen" ? "上線盤前預測" : "前瞻預測";
    const stamp = document.createElement("span");
    stamp.className = "forecast-stamp";
    stamp.textContent = "目標 " + (row.target_session || "未提供") +
      (generated ? " · " + openingTime(generated) + " 產生" : " · 產生時間未提供");
    const state = document.createElement("span");
    state.textContent = evidence;
    label.dataset.tone = stale || row.blocked_reason || historical ? "warning" : "";
    label.replaceChildren(stamp,state);
    if (row.blocked_reason) state.textContent += ` ／ ${row.blocked_reason}`;
    if (row.forecast && !historical && !isPreview(row)) {
      const states = {settled:"已結算",no_assumed_entry:"未穿價，未假設進場",
        price_only_settled:"僅價格已結算",partial:"部分已結算",pending:"前瞻驗證中"};
      state.textContent += " ／ " + (states[row.settlement_status] || "結算狀態待確認");
    }
    const scope = lastQuality?.prospective_quality_scope;
    if (scope?.model_version && (row.model_version !== scope.model_version ||
        (scope.calibration_version && row.calibration_version !== scope.calibration_version))) {
      label.dataset.tone = "warning";
      state.textContent += " ／ 舊模型或校準版本";
    }

  }

  function renderIntraday() {
    const historical = intradayHistory.find(row => row.forecast_id === historyControl.value);
    const row = historical || latestIntraday;
    const forecast = row?.forecast;
    renderLabel("intraday",row,Boolean(historical));
    const priceTime = row?.current_market_price_at;
    const market=row?.current_market_price, reference=forecast?.reference_buy;
    const delta=finite(market) && market>0 && finite(reference) ? reference-market : null;
    value("current",number(market));
    value("marketTime",priceTime ? taipeiTime(priceTime) : "—");
    value("limit",number(reference));
    value("priceDelta",delta===null ? "—" : delta===0 ? "同價" :
      `${delta>0 ? "+" : ""}${number(delta)} 元（${signed(delta/market)}）`);
    value("touch",percent(forecast?.touch_probability));
    value("penetration",percent(forecast?.strict_penetration_probability));
    const range=forecast?.remaining_low_quantiles;
    const hasRange=finite(range?.p10) && finite(range?.p90);
    root.querySelector(".minimum-range").classList.toggle("is-missing",!hasRange);
    value("remainingLowStart",hasRange ? `${number(range.p10)} 元` : "—");
    value("remainingLowEnd",hasRange ? `${number(range.p90)} 元` : "—");
    intradayForecast=forecast;
    updateIntradayHorizon();
    document.dispatchEvent(new CustomEvent("core:forecast", {detail:row ? {
      ...row, selectedHistorical:Boolean(historical), sessionHistory:intradayHistory.filter(item=>item.target_session===row.target_session)
    } : null}));
  }
  const blank = () => {
    const newsPanel=root.querySelector("[data-news-effect]");
    if (newsPanel) newsPanel.hidden=true;
    root.querySelectorAll("[data-prob]").forEach(el => { el.textContent = "—"; });
    root.querySelectorAll("[data-prob-label]").forEach(el => { el.dataset.tone = ""; el.textContent = "等待有效紀錄"; });
    root.querySelector("[data-prob-validation]")?.replaceChildren();
    setText(root.querySelector("[data-prob-evidence]"),"等待驗證資料");
    if (root.querySelector("[data-prob-prospective]")) root.querySelector("[data-prob-prospective]").textContent = "等待前瞻結算資料";
    root.querySelector("[data-prob-forward-calibration]")?.replaceChildren();
    const cadence=root.querySelector("[data-cadence-block]");
    if (cadence) cadence.hidden=true;
    const npa=root.querySelector("[data-npa-study]");
    if (npa) npa.hidden=true;
    lastQuality = null;
    updateCharts();
    if (!overview) return;
    if (openingVersion) openingVersion.hidden = true;
    root.querySelector("[data-opening-comparison]").hidden=true;
    for (const name of ["priorOpen","comparisonMethod","baselineMethod","openingEvidence","openChange"]) find(name).hidden=true;
    historyControl.replaceChildren(new Option("最新預測",""));
    historyControl.disabled=true;
    latestIntraday=null;
    intradayHistory=[];
    intradayForecast=null;
    updateIntradayHorizon();
    root.querySelector("[data-open-direction]").hidden=true;
    root.querySelector(".minimum-range").classList.add("is-missing");
    updateOpeningRail(null);
  };

  function updateCharts() {
    const area = root.querySelector("[data-prob-charts]");
    if (!area) return;
    const opening = lastQuality?.quality_chart?.opening_points || [];
    area.hidden = !opening.length;
    const nextKey=opening.length ? `${lastQuality.symbol}/${lastQuality.market}/${lastQuality.quality_chart.model_sha256}` : "";
    if (nextKey === chartKey && charts.length) return;
    charts.forEach(chart => chart.destroy());
    charts = [];
    chartKey=nextKey;
    if (!opening.length || !window.Chart) return;
    const options = {responsive:true,maintainAspectRatio:false,animation:false,color:"#dddddd",
      scales:{x:{ticks:{color:"#b5b5b5"},grid:{color:"#303030"}},
              y:{ticks:{color:"#b5b5b5"},grid:{color:"#303030"}}}};
    const dataset = (label,data,color,extra={}) => ({label,data,borderColor:color,backgroundColor:color,
      pointRadius:0,borderWidth:1.5,...extra});
    charts.push(new window.Chart(area.querySelector('[data-prob-chart="opening"]'),{
      type:"line",data:{labels:opening.map(r=>r.target_session),datasets:[
        dataset("區間上界",opening.map(r=>r.interval.p90),"#909090",{borderDash:[3,3]}),
        dataset("區間下界",opening.map(r=>r.interval.p10),"#909090",{borderDash:[3,3],fill:"-1",backgroundColor:"#b5b5b51c"}),
        dataset("預測中位數",opening.map(r=>r.predicted),"#b5b5b5",{borderDash:[7,4]}),
        dataset("官方開盤",opening.map(r=>r.actual),"#eeeeee")]},options}));
    charts.push(new window.Chart(area.querySelector('[data-prob-chart="error"]'),{
      type:"bar",data:{labels:opening.map(r=>r.target_session),datasets:[
        dataset("開盤誤差（元）",opening.map(r=>finite(r.actual)&&finite(r.predicted) ? r.actual-r.predicted : null),"#b5b5b5")]},options}));
    charts.push(new window.Chart(area.querySelector('[data-prob-chart="calibration"]'),{
      type:"scatter",data:{datasets:[
        dataset("完全校準",[{x:0,y:0},{x:1,y:1}],"#909090",{showLine:true,borderDash:[3,3]}),
        dataset("歷史區間平均",calibrationPoints(),"#eeeeee",{pointRadius:4})]},
      options:{...options,scales:{x:{...options.scales.x,min:0,max:1,title:{display:true,text:"預測",color:"#b5b5b5"}},
        y:{...options.scales.y,min:0,max:1,title:{display:true,text:"觀察",color:"#b5b5b5"}}},
        plugins:{tooltip:{callbacks:{afterLabel:ctx=>ctx.raw?.n ? `樣本 ${ctx.raw.n}` : ""}}}}}));
    const folds=lastQuality.historical_validation?.folds || [];
    const coverage=folds.map(fold=>fold.price?.coverage80 ?? null);
    charts.push(new window.Chart(area.querySelector('[data-prob-chart="coverage"]'),{
      type:"bar",data:{labels:folds.map(fold=>`${fold.task==="opening" ? "開盤" : fold.task} ${fold.fold}`),datasets:[
        dataset("實際覆蓋率",coverage,"#b5b5b5"),
        dataset("名目 80%",coverage.map(()=>.8),"#eee",{type:"line",borderDash:[5,4]})
      ]},options:{...options,scales:{...options.scales,y:{...options.scales.y,min:0,max:1,
        ticks:{...options.scales.y.ticks,callback:value=>percent(value)}}},
        plugins:{tooltip:{callbacks:{label:ctx=>`${ctx.dataset.label} ${percent(ctx.parsed.y)}`}}}}}));
  }

  function calibrationPoints() {
    const horizon=root.querySelector("[data-calibration-horizon]")?.value || "3";
    return (lastQuality?.historical_validation?.folds||[]).filter(f=>f.task==="opening").flatMap(f=>
      (f.wins?.[horizon]?.calibration||[]).map(c=>({x:c.predicted,y:c.observed,n:c.n})));
  }

  function renderNewsEffect(study) {
    const panel=root.querySelector("[data-news-effect]");
    if (!panel) return;
    const body=panel.querySelector("[data-news-effect-body]");
    body.replaceChildren();
    panel.hidden=!(study?.research_only && study.servable===false);
    if (panel.hidden) return;
    const line=text=>{
      const item=document.createElement("p");
      item.className="status-line";
      item.textContent=text;
      body.append(item);
    };
    const names={"fed-fomc-target":"聯準會利率","twse-monthly-revenue":"上市公司月營收",
      "bls-cpi-research":"美國 CPI","bls-payroll-research":"美國非農就業"};
    const sources=study.sources.map(key=>names[key] || key).join("、");
    line(`${study.target_session} 開盤研究 · ${taipeiTime(study.captured_at)} 記錄。量化資料${sources ? "採用"+sources : "不足，沿用基準"}。個股方向訊號 ${study.directional_stories} 件，另行觀察。`);
    for (const [h,row] of Object.entries(study.horizons)) {
      if (!finite(row.feature_delta_pp)) continue;
      const delta=(row.feature_delta_pp>0 ? "+" : "")+row.feature_delta_pp.toFixed(2);
      line(`${h} 日基準 ${percent(row.core,2)} → 僅加模型截距 ${percent(row.intercept_only,2)} → 納入數據 ${percent(row.shadow,2)}。數據本身改變 ${delta} 個百分點。`);
    }
    if (sources) line("截距是模型本身的調整。最後一步才反映數據的影響，尚未證實能改善預測。");
  }

  function renderOpening(payload) {
    if (!openingVersion) return;
    const research = payload?.preopen_research;
    openingVersion.hidden = !research || research.status === "instrument_unavailable";
    if (openingVersion.hidden) openingVersion.value="evening";
    const preopen = openingVersion.value === "preopen";
    renderNewsEffect(preopen ? null : payload?.opening_context?.news_research);
    const opening = preopen ? research?.record : payload?.forecasts?.opening;
    const o = opening?.forecast;
    renderLabel("opening",opening);
    if (preopen) {
      const messages = {not_observed:"等待首筆 08:45 紀錄",source_unavailable:"暫時無法讀取 08:45 紀錄",
        blocked:"08:45 資料不足",available:"08:45 研究版"};
      const label=root.querySelector('[data-prob-label="opening"]');
      const detail=[opening?.target_session,pastSession(opening) && "舊紀錄",messages[research?.status]].filter(Boolean);
      if (research?.status === "available" && !finite(o?.predicted_open)) detail.push("無可用預測");
      label.textContent=detail.join(" · ") || "等待 08:45 資料";
    }
    value("openReference",number(o?.reference));
    value("open",number(o?.predicted_open));
    const change = finite(o?.predicted_open) && finite(o?.reference) && o.reference>0
      ? o.predicted_open/o.reference-1 : null;
    const flatShare=o?.opening_direction?.flat;
    value("openChange",change===0 && finite(flatShare) ? `同參考價 · 平開占 ${percent(flatShare)}` :
      finite(change) ? `相對參考價 ${signed(change)}` : "—");
    find("openChange").hidden = !finite(change);
    const context=payload?.opening_context;
    const day=!preopen && context?.daily;
    const study=!preopen && context?.comparison;
    const trial=study?.forecast;
    const showTrial=Boolean(o && finite(trial?.predicted_open) && trial.reference===o.reference &&
      study.target_session===opening.target_session && study.research_only && study.servable===false);
    root.querySelector("[data-opening-comparison]").hidden=!showTrial;
    find("comparisonMethod").hidden=!showTrial;
    if (!showTrial) {
      for (const field of ["researchOpen","researchNote","comparisonMethod"]) value(field,"—");
    }
    if (showTrial) {
      const errors=study.historical_mae || {};
      const paired = finite(errors.conditional) && finite(errors.v1);
      value("researchTitle","相似日研究均值");
      value("researchOpen",number(trial.predicted_open));
      value("researchNote",!paired ? "（尚無比較資料）" : errors.conditional>=errors.v1 ? "（未優於基準）" : "（待驗證）");
      value("comparisonMethod",`試算時間 ${study.generated_at ? taipeiTime(study.generated_at) : "未提供"}。依前一日開盤至收盤的漲跌、振幅和收盤位置選出 ${trial.samples ?? "—"} 個相似日，取隔日開盤相對參考價的平均變動。歷史 ${errors.samples ?? "—"} 筆平均絕對誤差，試算 ${percent(errors.conditional,3)}，基準 ${percent(errors.v1,3)}。試算不參與持有報酬估計。`);
    }
    find("baselineMethod").hidden=!finite(o?.opening_direction?.flat);
    if (!find("baselineMethod").hidden) {
      value("baselineMethod",`基準取 ${o.samples ?? "—"} 筆歷史開盤變動的中位數。平開占 ${percent(o.opening_direction.flat)}，中位數等於參考價也可能有明顯波動。`);
    }
    find("priorOpen").hidden=!day;
    if (day) {
      const prev=day.previous;
      value("priorOpen",`${day.trade_date.slice(5).replace("-","/")} 實際開盤 ${number(Number(day.open))}` +
        (prev ? ` · 前收 ${number(Number(prev.close))}` : "") + ` · 收盤 ${number(Number(day.close))} 元`);
    }
    value("range",rangeText(o?.opening_price_quantiles," 元"));
    updateOpeningRail(opening);
    const directionBar=root.querySelector("[data-open-direction]");
    const probabilities=["up","flat","down"].map((direction,index)=>{
      const probability=o?.opening_direction?.[direction];
      value(`direction${direction[0].toUpperCase()}${direction.slice(1)}`,percent(probability));
      directionBar.children[index].style.flexGrow=finite(probability) ? probability : 0;
      return probability;
    });
    directionBar.hidden=!probabilities.every(finite);
    const usable = finite(o?.predicted_open) && !opening.blocked_reason &&
      (!preopen || research?.status === "available");
    updateOpeningReturns(usable ? o.returns : null);
  }

  function renderOverview(payload) {
    document.dispatchEvent(new CustomEvent("core:opening-day", {detail:{
      symbol:payload.symbol, market:payload.market, daily:payload.opening_context?.daily || null
    }}));
    renderOpening(payload);
    latestIntraday=payload.forecasts?.intraday;
    intradayHistory=(payload.history||[]).filter(row=>row.forecast_type==="intraday" && row.forecast);
    const oldChoice=historyControl.value;
    const options=[new Option("最新預測",""),...intradayHistory.filter(row=>row.forecast_id!==latestIntraday?.forecast_id)
      .map(row=>new Option(taipeiTime(row.generated_at || row.data_cutoff),row.forecast_id))];
    if (options.length!==historyControl.options.length || options.some((item,index)=>item.value!==historyControl.options[index]?.value)) {
      historyControl.replaceChildren(...options);
    }
    historyControl.disabled=options.length===1;
    historyControl.value=options.some(option=>option.value===oldChoice) ? oldChoice : "";
    renderIntraday();
  }

  function render(payload) {
    lastQuality=payload;
    const hasPreview = overview && isPreview(payload.forecasts?.intraday);
    status(({model_unavailable:"此股票尚無模型",forecast_not_generated:hasPreview ? "尚待首筆排程預測" : "尚待首筆預測",
      source_unavailable:"暫時無法讀取預測",available:""})[payload.status] ?? "狀態待確認");
    if (overview) {
      renderOverview(payload);
      return;
    }
    renderNewsEffect(payload.opening_context?.news_research);
    const metadata = payload.historical_validation;
    const quality = payload.prospective_quality;
    const npa=root.querySelector("[data-npa-study]");
    const study=payload.npa_research;
    if (npa) {
      const historical=payload.npa_historical_bootstrap;
      npa.hidden=!study && !historical;
      const note=study?.status==="source_unavailable" ? "研究帳本暫不可讀" :
        `已記錄 ${study?.forecasts ?? "—"} 筆，3／5 日已結算 ${study?.settled_3 ?? "—"}／${study?.settled_5 ?? "—"} 筆`;
      const modelNote=payload.status==="model_unavailable" ? "尚無可用的 CORE 模型" : "正式獲利機率沿用 CORE";
      npa.querySelector("[data-npa-status]").textContent=`${note}。${modelNote}。`;
      const items=(study?.models || []).map(model=>{
        const [kind,mode,days]=model.scope;
        const item=document.createElement("li");
        const label=`${kind==="opening" ? "開盤" : "盤中"} ${mode.replace("scheduled_","").replace("core_v2_preopen_research_baseline","08:45")}／${days} 日`;
        const scores=model.active_news_validation;
        item.textContent=scores ? `${label} · 有效新聞的 Brier（CORE／校準／候選） ${metric(scores.core.brier)}／${metric(scores.calibration.brier)}／${metric(scores.news.brier)}` :
          model.status==="waiting_for_forward_validation" ?
            `${label} · 已凍結訓練，前瞻成熟 ${model.counts?.days ?? 0} 日／有效新聞 ${model.counts?.news_days ?? 0} 日` :
            `${label} · 訓練成熟 ${model.train_counts?.days ?? 0} 日／有效新聞 ${model.train_counts?.news_days ?? 0} 日`;
        return item;
      });
      if (study?.candidate) {
        const item=document.createElement("li");
        const hints=study.candidate.probabilities;
        item.textContent=`${study.candidate.session} 最近研究候選 3／5 日 ${percent(hints["3"])}／${percent(hints["5"])}`;
        items.push(item);
      }
      npa.querySelector("[data-npa-models]").replaceChildren(...items);
      const shadowPanel=npa.querySelector("[data-npa-shadow]");
      const shadow=study?.historical_shadow;
      if (shadowPanel) {
        const registered=Object.entries(shadow?.registered || {});
        shadowPanel.hidden=!registered.length;
        shadowPanel.querySelector("[data-npa-shadow-status]").textContent=
          registered.length ? registered.map(([kind,data])=>`${kind} 已凍結 ${data.scopes} 組，版本 ${data.model_sha256.slice(0,8)}`).join(" · ") +
            (shadow.latest ? `。最近影子紀錄 ${shadow.latest.session}。` : "。等待自然預測，尚無影子紀錄。") : "";
        const entries=(shadow?.groups || []).map(row=>{
          const item=document.createElement("li");
          const score=row.metrics;
          item.textContent=`${row.kind} ${row.scope} · 已預測 ${row.captured}，成熟 ${row.mature}，新聞 ${row.news_days} 日／${row.stories} 則` +
            (score ? ` · Brier（CORE／影子） ${metric(score.core_brier)}／${metric(score.shadow_brier)}` : "");
          return item;
        });
        for (const [kind,byHorizon] of Object.entries(shadow?.latest?.candidates || {})) {
          for (const row of Object.values(byHorizon)) {
            const item=document.createElement("li");
            item.textContent=`${kind} ${row.scope} 最近 CORE／影子 ${percent(row.core)}／${percent(row.shadow)}`;
            entries.push(item);
          }
        }
        shadowPanel.querySelector("[data-npa-shadow-results]").replaceChildren(...entries);
      }
      const historicalPanel=npa.querySelector("[data-npa-historical]");
      if (historicalPanel) {
        historicalPanel.hidden=!historical;
        historicalPanel.querySelector("[data-npa-historical-status]").textContent=
          historical ? "歷史重建，試用未啟用。以下為最終歷史測試段的樣本數。" : "";
        const labels={evening:"20:00 開盤",preopen:"08:45 開盤","5m":"五分鐘研究"};
        const groups=Object.entries(historical?.groups || {}).map(([group,result])=>{
          const [kind,horizon]=group.split("/H");
          const item=document.createElement("li");
          const scores=result.brier || {};
          const comparison=Number.isFinite(scores.D) ?
            ` · Brier（CORE／純校準／結構化） ${metric(scores.A)}／${metric(scores.B)}／${metric(scores.D)}` : "";
          item.textContent=`${labels[kind] || kind}／${horizon} 日 · 成熟 ${result.days} 日，新聞 ${result.news_days} 日，${result.stories} 則獨立事件${comparison}`;
          return item;
        });
        historicalPanel.querySelector("[data-npa-historical-groups]").replaceChildren(...groups);
      }
    }
    const cadence=root.querySelector("[data-cadence-block]");
    if (cadence) {
      const entries=Object.entries(payload.cadence_research?.metrics || {});
      cadence.hidden=!entries.length;
      const live=payload.cadence_research?.live_status;
      const latest=payload.cadence_research?.latest_research;
      const liveLabels={waiting_for_first_session:"5 分鐘獨立研究等待首個交易日",
        recorded:"最近研究紀錄",inputs_unavailable:"最近研究時點資料不足",source_unavailable:"研究帳本暫不可讀"};
      setText(cadence.querySelector("[data-cadence-live]"),[liveLabels[live],latest?.generated_at &&
        taipeiTime(latest.generated_at)].filter(Boolean).join(" · "));
      cadence.querySelector("[data-cadence-metrics]").replaceChildren(...entries.map(([interval,stats])=>{
        const item=document.createElement("li");
        item.textContent=`${interval} 分鐘 · ${stats.dates} 日 · 最低價 MAE ${number(stats.mae_twd)} 元 · 觸價 Brier ${metric(stats.touch_brier)}`;
        return item;
      }));
      const conditional=cadence.querySelector("[data-cadence-conditional]");
      const folds=payload.cadence_research?.conditional_returns_validation || [];
      conditional.replaceChildren(...folds.map(fold=>{
        const row=document.createElement("li");
        const horizons=["3","5"].map(horizon=>{
          const evidence=fold.results[horizon];
          return `${horizon} 日 ${evidence.days} 日可評 · Brier ${metric(evidence.brier_date_weighted)}`;
        });
        row.textContent=`歷史區塊 ${fold.fold} · ${horizons.join("／")}`;
        return row;
      }));
    }
    const forward = root.querySelector("[data-prob-prospective]");
    if (forward && quality && !Object.values(quality).some(item=>item?.samples>0)) {
      forward.textContent = "尚無已結算的前瞻樣本。成熟後會在此顯示。";
      root.querySelector("[data-prob-forward-calibration]")?.replaceChildren();
    } else if (forward && quality) {
      const open = quality.opening_price;
      const touch = quality.intraday_touch;
      const penetration = quality.intraday_penetration;
      const openingAccuracy = `MAE ${number(open.mae)} 元，相對 MAE ${percent(open.relative_mae)}，絕對誤差中位數 ${number(open.median_absolute_error)} 元，區間覆蓋 ${percent(open.coverage80)}／平均寬度 ${number(open.average_interval_width)} 元`;
      const coverage = item => item ? `${item.samples} 筆／${item.unique_target_sessions ?? "—"} 日` : "—";
      const probabilityScores = item => `Brier ${metric(item?.brier)}，相對固定 50% 的 Brier Skill ${percent(item?.brier_skill_vs_fixed_50)}，Log Loss ${metric(item?.log_loss)}，AUC ${metric(item?.auc)}`;
      const holds = ["opening","intraday"].map(kind => ["3","5"].map(h => {
        const item = quality[`${kind}_win_${h}d`];
        return `${coverage(item)}，${probabilityScores(item)}`;
      }).join("、")).join("；");
      forward.textContent = `本版本前瞻評估 · 開盤 ${coverage(open)}，${openingAccuracy} · 觸價 ${coverage(touch)}，${probabilityScores(touch)} · 嚴格穿價 ${coverage(penetration)}，${probabilityScores(penetration)} · 3／5 日獲利（開盤；盤中）${holds}`;
      const labels = {opening_win_3d:"開盤後 3 日",opening_win_5d:"開盤後 5 日",intraday_touch:"盤中觸價",
        intraday_penetration:"盤中嚴格穿價",intraday_win_3d:"盤中進場 3 日",intraday_win_5d:"盤中進場 5 日"};
      const bins = document.createElement("ul");
      const low = quality.intraday_remaining_low;
      if (low) {
        const row = document.createElement("li");
        row.textContent = `盤中剩餘最低價 · ${coverage(low)} · MAE ${number(low.mae)} 元 · 區間覆蓋 ${percent(low.coverage80)}／平均寬度 ${number(low.average_interval_width)} 元`;
        bins.append(row);
      }
      for (const [kind, label] of [["opening","開盤"],["intraday","盤中假設穿價"]]) {
        for (const horizon of ["3","5"]) {
          const item = quality[`${kind}_return_${horizon}d`];
          if (!item) continue;
          const row = document.createElement("li");
          row.textContent = `${label} ${horizon} 日淨報酬 · ${coverage(item)} · Rank IC ${number(item.rank_ic)} · 報酬 MAE ${percent(item.net_mae)} · 下行 MAE ${percent(item.downside_mae)} · 最低觀察報酬 ${percent(item.worst_observed_net)} · CVaR5 ${percent(item.empirical_net_cvar5)}`;
          if (Object.keys(item.mean_pinball || {}).length) {
            row.textContent += ` · 第 10／50／90 百分位損失 ${["p10","p50","p90"].map(k=>percent(item.mean_pinball[k])).join("／")}`;
          }
          bins.append(row);
        }
      }
      for (const [key, label] of Object.entries(labels)) {
        for (const entry of quality[key]?.calibration || []) {
          const row = document.createElement("li");
          row.textContent = `${label} · 預測 ${percent(entry.predicted)}／觀察 ${percent(entry.observed)} · ${entry.samples} 筆、${entry.unique_target_sessions} 個交易日`;
          bins.append(row);
        }
      }
      root.querySelector("[data-prob-forward-calibration]")?.replaceChildren(bins);
    } else if (forward) {
      forward.textContent = "尚無可用評估";
      root.querySelector("[data-prob-forward-calibration]")?.replaceChildren();
    }
    root.querySelector("[data-prob-evidence]").textContent = metadata
      ? `歷史重建 ${metadata.cohort ?? "—"} 個有效日期 · 本股全版本、全時點累計：3／5 日皆已結算 ${payload.prospective_counts?.settled ?? "—"} 筆 · 未假設進場 ${payload.prospective_counts?.no_assumed_entry ?? "—"} 筆 · 僅價格已結算 ${payload.prospective_counts?.price_only_settled ?? "—"} 筆 · 待結算 ${payload.prospective_counts?.pending ?? "—"} 筆 · 阻擋 ${payload.capture_health?.blocked_attempts ?? "—"} 筆 · 已記錄缺漏 ${payload.capture_health?.unobserved_slots ?? "—"} 筆 · 經驗分布基準`
      : "目前沒有這檔股票的驗證資料";
    const items = document.createElement("ul");
    for (const fold of metadata?.folds || []) {
      const item = document.createElement("li");
      const openingTask = fold.task === "opening";
      item.textContent = `第 ${fold.fold} 段 · ${openingTask ? "開盤" : fold.task} · 驗證 ${fold.validation_dates} 日 · `
        + `MAE ${openingTask ? percent(fold.price.mae) : number(fold.price.mae)} · 80% 區間覆蓋 ${percent(fold.price.coverage80)} · `
        + `觸價 Brier ${metric(fold.touch?.brier)} · 3／5 日獲利 Brier ${metric(fold.wins?.["3"]?.brier)}／${metric(fold.wins?.["5"]?.brier)}`;
      if (metadata.comparison_baseline) {
        item.textContent += ` · 相對固定 50% 的 Brier Skill，觸價 ${percent(fold.touch?.brier_skill_vs_fixed_50)}、3／5 日 ${percent(fold.wins?.["3"]?.brier_skill_vs_fixed_50)}／${percent(fold.wins?.["5"]?.brier_skill_vs_fixed_50)}`;
      }
      items.append(item);
    }
    root.querySelector("[data-prob-validation]").replaceChildren(items);
    lastQuality=payload;
    updateCharts();
  }

  async function load({refresh=false}={}) {
    controller?.abort();
    const current = ++epoch;
    if (!refresh) blank();
    if (!selection?.symbol) { status("請選擇股票"); return; }
    controller = new AbortController();
    if (!refresh) {
      root.classList.add("is-loading");
      status("讀取預測紀錄");
    }
    try {
      const query=new URLSearchParams({market:selection.market});
      if (overview) query.set("view","summary");
      else query.set("intraday_slot",qualitySlot?.value || "10:30");
      const url = `/api/v4/forecasts/${encodeURIComponent(selection.symbol)}/?${query}`;
      const details = root.querySelector("[data-prob-api]");
      if (details) details.href = url;
      const response = await fetch(url,
        {signal:controller.signal,headers:{Accept:"application/json"}});
      if (!response.ok) throw new Error("unavailable");
      const payload = await response.json();
      if (current !== epoch) return;
      const foreign = row => (row?.symbol != null && row.symbol !== selection.symbol) ||
        (row?.market != null && row.market !== selection.market);
      const rows = [payload.forecasts?.opening, payload.forecasts?.intraday, payload.preopen_research?.record,
        payload.opening_context?.comparison, ...(payload.history || [])];
      if (payload.symbol !== selection.symbol || payload.market !== selection.market || rows.some(foreign)) {
        throw new Error("instrument mismatch");
      }
      render(payload);
    } catch (error) {
      if (current === epoch && error.name !== "AbortError") {
        blank();
        document.dispatchEvent(new CustomEvent("core:forecast", {detail:null}));
        status("讀取失敗，請稍後再試");
      }
    } finally {
      if (current===epoch) root.classList.remove("is-loading");
    }
  }
  document.addEventListener("core:instrument", event => {
    // The research page follows its server-rendered stock, never a page event.
    if (!overview) return;
    const active = document.getElementById("stock-select")?.selectedOptions[0];
    if (!active || event.detail?.symbol !== active.value || event.detail?.market !== active.dataset.market) return;
    if (event.detail?.symbol === selection?.symbol && event.detail?.market === selection?.market) return;
    selection = event.detail;
    root.dataset.symbol = selection?.symbol || "";
    root.dataset.market = selection?.market || "";
    if (openingVersion) openingVersion.value="evening";
    document.dispatchEvent(new CustomEvent("core:forecast", {detail:null}));
    load();
  });
  intradayPanel?.addEventListener("click",event=>{
    const button=event.target.closest("[data-horizon]");
    if (!button) return;
    intradayHorizon=button.dataset.horizon;
    updateIntradayHorizon();
  });
  for (const marker of root.querySelectorAll("[data-open-marker]")) {
    const read=()=>{
      root.querySelector("[data-open-marker-readout]").textContent=marker.dataset.readout;
      root.querySelector("[data-open-rail]").dataset.selected=marker.dataset.openMarker;
    };
    for (const type of ["focus","pointerenter","click"]) marker.addEventListener(type,read);
  }
  historyControl?.addEventListener("change",renderIntraday);
  openingVersion?.addEventListener("change",()=>renderOpening(lastQuality));
  document.addEventListener("core:forecast-select",event=>{
    const id=event.detail===latestIntraday?.forecast_id ? "" : event.detail;
    if (!historyControl || !Array.from(historyControl.options).some(option=>option.value===id)) return;
    historyControl.value=id;
    renderIntraday();
  });
  function jumpTo(id) {
    const destination = document.getElementById(id);
    if (!destination) return;
    destination.focus({preventScroll:true});
    destination.scrollIntoView({block:"start"});
  }
  for (const link of root.querySelectorAll("[data-desk-jump]")) {
    link.addEventListener("click",()=>jumpTo(link.dataset.deskJump));
  }
  root.querySelector("[data-open-forecast-chart]")?.addEventListener("click",()=>{
    const intradayButton=document.querySelector('[data-period="intraday"]');
    if (intradayButton?.getAttribute("aria-pressed")!=="true") intradayButton?.click();
    jumpTo("chart-title");
  });
  load();
  qualitySlot?.addEventListener("change", () => load());
  root.querySelector("[data-calibration-horizon]")?.addEventListener("change",()=>{
    const canvas=root.querySelector('[data-prob-chart="calibration"]');
    const chart=window.Chart?.getChart(canvas);
    if (!chart) return;
    chart.data.datasets[1].data=calibrationPoints();
    chart.update("none");
  });
  root.querySelector(".probability-quality")?.addEventListener("toggle", updateCharts);
  if (overview) {
    window.setInterval(() => {
      if (!document.hidden && !root.closest("[hidden]") && selection?.symbol) load({refresh:true});
    },60000);
  }
})();
