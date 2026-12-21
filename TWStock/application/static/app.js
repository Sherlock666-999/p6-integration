"use strict";
const $=id=>document.getElementById(id), all=s=>[...document.querySelectorAll(s)];
const text=(id,v)=>$(id).textContent=v??"未取得";
const node=(tag,value,cls)=>{const e=document.createElement(tag);if(value!=null)e.textContent=value;if(cls)e.className=cls;return e};
const fmt=(n,d=2)=>n==null?"—":Number(n).toLocaleString("en-US",{maximumFractionDigits:d});
const priceText=n=>fmt(n), integerText=n=>fmt(n,3), lotsText=n=>n==null?"—":fmt(n/1000,3);
const pct=n=>n==null?"—":(n*100).toFixed(2)+"%";
const stamp=v=>v?new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Taipei",dateStyle:"short",timeStyle:"short"}).format(new Date(v)):"未提供";
const taipeiTime=stamp;
const state={period:"60d",chartMode:"candle",chartRows:[],point:0,locked:false,kind:"opening",h:3};
const ui={chart:$("history-chart"),chartWrap:$("chart-wrap"),chartReadout:$("chart-readout"),chartUnpin:$("chart-unpin"),
  historyBody:$("history-table-body"),historyTable:$("history-table-wrap")};
const app=$("market-app"), study=$("study"), sym=app?.dataset.defaultSymbol??study.dataset.symbol;
const market=app?.dataset.defaultMarket??study.dataset.market;
const url="/api/v4/forecasts/"+sym+"/?market="+market;
function pair(container,key,val){
 const e=node("div",null,"pair");e.append(node("span",key),node("strong",val??"未取得"));container.append(e);
}
function table(container,rows){
 const wrap=node("div",null,"scrollable"),t=node("table");
 rows.forEach((row,i)=>{const tr=node("tr");row.forEach(v=>tr.append(node(i?"td":"th",v??"—")));t.append(tr)});
 wrap.append(t);container.append(wrap);
}
async function get(path){
 const resp=await fetch(path,{signal:AbortSignal.timeout(10000)});
 const j=await resp.json();if(!resp.ok)throw Error(j.error?.message||"來源未回應");return j;
}
function message(e){return e instanceof TypeError||e.name==="TimeoutError"?"連線失敗，請確認網站服務後重新整理。":e.message}
function job(path,cb,id){return get(path).then(cb).catch(e=>{text(id,message(e));if(!(e instanceof Error)||e.name==="ReferenceError")console.error(e)})}
function select(group,v){all("[data-"+group+"]").forEach(b=>b.setAttribute("aria-pressed",String(b.getAttribute("data-"+group)===String(v))))}
function setPeriod(period){state.period=period;select("period",period);renderIntradayChart()}
function setChartMode(mode){state.chartMode=mode;select("chart-mode",mode);drawChart()}
function renderIntradayChart(){
 const intra=state.period==="intraday",rows=intra?(state.intraday?.rows??[]):(state.history?.results??[]);
 const n=intra?($("chart-span").value==="60"?60:rows.length):({"60d":60,"1m":22,"5d":5}[state.period]);
 state.chartRows=rows.slice(-n);state.point=state.chartRows.length-1;state.locked=false;
 ui.chartWrap.hidden=!rows.length;$("intraday-unavailable").hidden=rows.length>0;
 document.querySelector("[data-chart-window]").hidden=!intra||!rows.length;
 text("chart-source",intra?(rows.length?state.intraday.source+"　"+state.intraday.trade_date+"　"+state.chartRows.filter(r=>!r.gap).length+" 根分鐘K":"未附分鐘行情"):
  (rows.length?"證交所　"+state.chartRows[0].trade_date+" 至 "+rows.at(-1).trade_date:"日線尚未取得"));
 text("intraday-empty-title",intra?"此版本未附本檔分時資料":"未取得日線");
 text("intraday-empty-message",intra?"分鐘行情依本機權限提供。可切換日線查看已公布資料。":"請檢查展示庫或重新整理。");
 if(rows.length)drawChart();
}
function renderQuote(q){
 state.quote=q;
 text("quote-title",q.instrument_name+"　"+sym);text("quote-price",priceText(q.price));
 text("quote-market-state",q.price?(stamp(new Date()).slice(0,10)>q.trade_date?"歷史快照":"已收盤"):"無行情");
 if(q.previous_close!=null&&q.price!=null){
  const delta=q.price-q.previous_close,sign=delta>0?"+":"";
  text("quote-change",sign+fmt(delta)+"  ("+sign+(delta/q.previous_close*100).toFixed(2)+"%)");
  $("quote-change").dataset.direction=delta>0?"up":delta<0?"down":"flat";
 }
 text("quote-status",q.price?"證交所　"+q.trade_date+" 13:30　收盤快照　·　成交 "+lotsText(q.volume_shares)+" 張":"目前無收盤資料");
 $("quote-trace")?.remove();
}
function historyView(j){
 state.history=j;renderDailyOverview(j.results);renderHistoryTable(j.results);renderIntradayChart();
 const r=j.results.at(-1);text("history-source","TWSE");text("history-status",r?.trade_date??"日線未取得");
 for(const k of ["open","high","low","close"])text("summary-"+k,priceText(r?.[k]));
 text("summary-volume",r?lotsText(r.volume_shares)+" 張":"—");
 text("history-details","證交所個股日成交資訊，資料庫共 "+j.available_count+" 個交易日。");
}
function forecast(){
 const rec=state.output.forecasts[state.kind], f=rec?.forecast, intra=state.kind==="intraday";
 $("context-link").hidden=intra||!f||!state.output.daily_comparison_available;
 const audit=state.output.decision_review?.[state.h];
 $("review-summary").hidden=intra||!f||!audit;
 if(audit&&!intra&&f){
  const old=stamp(new Date()).slice(0,10)>=rec.target_session;
  text("review-h",(old?"歷史":"")+state.h+" 日量化評估");
  text("review-status",audit.action==="NO_TRADE"?"觀望":"僅供研究");
  text("review-risk","試算限價 "+priceText(audit.price)+" 元 · 一張回放最大回撤 "+pct(audit.mdd));
  const gate=state.output.news_status?.[state.h];
  const note=gate?.reason==="insufficient_increment"?"新聞僅供研究，機率採 CORE。":"本次未套用新聞修正。";
  text("review-reason",audit.reason+"。"+note);
 }
 $("ai-body").hidden=!f; text("ai-status",f?"":"本檔未取得模型輸出，不沿用其他股票的價格或機率。");
 text("ai-tag",f?(intra?"歷史時點":(stamp(new Date()).slice(0,10)>rec.target_session?"歷史預測":(stamp(rec.as_of).endsWith("20:00")?"盤後預測":"盤後預覽"))):"未取得");if(!f)return;
 select("kind",state.kind);select("horizon",state.h);
 const dynamic=rec.track==="market_open_snapshot";
 const r=f.returns?.[state.h], range=intra?f.remaining_low_quantiles:f.opening_price_quantiles;
 text("ai-date",stamp(rec.generated_at)+" 產生　·　"+(intra?"當日盤中":"預測 "+rec.target_session.slice(5)));
 text("ai-price-name",intra?"AI參考買入價":dynamic?"動態預測開盤價":"基準開盤估計");text("ai-price",priceText(intra?f.reference_buy:f.predicted_open));
 text("range-label",intra?"剩餘最低價區間":"開盤預測區間");text("price-range",fmt(range?.p10)+" – "+fmt(range?.p90));
 $("touch-line").hidden=!intra;text("touch",pct(f.touch_probability));text("win-label",intra?"穿價後獲利機率":"開盤進場獲利機率");
 text("win",pct(r?.win_probability));text("net",pct(r?.mean));
 text("ai-note",dynamic?"較收盤 "+fmt(f.reference)+" 元 "+(f.predicted_gap>0?"+":"")+pct(f.predicted_gap)+"。次日公司行動尚待確認。":intra?"只適用於 "+rec.target_session+" 當時。限價穿越是假設進場，無法保證成交。":"以 "+fmt(f.reference)+" 元為基準。開盤跳空中位數 "+pct(f.opening_gap_quantiles?.p50)+"，未確認次日公司行動調整。");
 const old=state.output.forecasts.intraday;$("buy-shortcut").hidden=intra||!old;
 if(old)text("buy-shortcut","查看 "+old.target_session.slice(5)+" AI參考買入價 "+fmt(old.forecast.reference_buy)+" 元 ›");
 $("ai-detail").replaceChildren();
 pair($("ai-detail"),"目標交易日",rec.target_session);pair($("ai-detail"),"條件樣本",r?.samples);
 if(dynamic){
  pair($("ai-detail"),"開盤模型","量價與市場指標 · Ridge");
  pair($("ai-detail"),"最近交易價位",fmt(f.nearest_tick)+" 元");
  pair($("ai-detail"),"估計區間","歷史殘差第 10 至 90 百分位");
  pair($("ai-detail"),"獲利機率",f.returns_model+" · 開盤進場");
  pair($("ai-detail"),"驗證狀態","歷史開發 · 前瞻待驗證");
 }else{
  pair($("ai-detail"),"價格區間","第10至90百分位");pair($("ai-detail"),"模型",rec.model_version);
 }
 if(intra)pair($("ai-detail"),"嚴格穿價機率",pct(f.strict_penetration_probability));
 else if(f.opening_direction)pair($("ai-detail"),"開高／持平／開低",[f.opening_direction.up,f.opening_direction.flat,f.opening_direction.down].map(pct).join(" / "));
 $("ai-detail").append(node("p",rec.note));
}
function showRecords(container,history){
 if(!history.length)container.append(node("p","未取得本檔預測。"));
 for(const rec of history){
  const f=rec.forecast,open=rec.forecast_type==="opening";
  pair(container,stamp(rec.generated_at)+"　"+(open?"CORE 開盤基準":"盤中參考買入")+"　"+fmt(open?f.predicted_open:f.reference_buy)+" 元",
   "持有3日 "+pct(f.returns["3"]?.win_probability)+"　持有5日 "+pct(f.returns["5"]?.win_probability));
 }
}
function renderFinance(j){
 const c=j.company,r=j.reports[0],stats=j.short_term;
 text("company-name",c.full_name);pair($("company"),"市場／產業",c.market+" · "+c.industry);
 pair($("company"),"設立日期",c.founded_on);pair($("company"),"實收資本額",c.capital==null?"—":fmt(c.capital/1e8)+" 億元");
 pair($("company"),"近5日漲跌幅",stats.five_day_return_pct==null?"—":stats.five_day_return_pct+"%");
 pair($("company"),"相對近60日高點",stats.drawdown_pct==null?"—":stats.drawdown_pct+"%");
 if(r){
  pair($("fund"),r.period_end+" 止累計 EPS",fmt(r.eps)+" 元");
  pair($("fund"),"毛利率／淨利率",fmt(r.gross_margin)+"% ／ "+fmt(r.net_margin)+"%");
  pair($("fund"),r.pe_date+" 本益比",fmt(r.pe_ratio));
  pair($("fund"),"股價淨值比",fmt(r.pb_ratio));
  pair($("fund"),"殖利率",r.dividend_yield==null?"—":fmt(r.dividend_yield)+"%");
  $("fund").append(node("p","證交所 · 淨值比及殖利率基準日 "+r.valuation_date));
 }else text("fund","未取得財務資料");
 table($("revenue"),[["資料月份","營收（億元）","月增率","年增率"],...j.revenues.map(x=>[x.revenue_month.slice(0,7),fmt(x.revenue/1e8),...["mom_pct","yoy_pct"].map(k=>x[k]==null?"—":fmt(x[k])+"%")])]);
 $("revenue").append(node("p","證交所月營收彙總表 · 當月、上月及去年同期。"));
 const flow=j.institutional_flow;
 if(flow.rows.length){
  table($("flow"),[["日期","外陸資","投信","自營商"],...flow.rows.map(x=>[x.trade_date.slice(5),...[x.foreign_net,x.trust_net,x.dealer_net].map(v=>lotsText(v))])]);
  $("flow").append(node("p","證交所 T86 · 單位為張，外陸資不含外資自營商。"));
 }else text("flow","未附本機法人明細。");
}
function feed(filter){
 select("news",filter);$("feed").replaceChildren();
 for(const row of state.news.filter(x=>filter==="all"||x.category===filter)){
  const article=node("article");article.append(node("small",stamp(row.published_at)+"　"+row.source),node("h3",row.title),node("p",row.summary));
  if(row.link?.startsWith("https://")){const a=node("a","查看來源 ↗");a.href=row.link;a.rel="noreferrer";a.target="_blank";article.append(a)}
  $("feed").append(article);
 }
 if(!$("feed").children.length)text("feed","快照未收錄這類訊息。");
}
function tab(name){
 const t=$("tab-"+name);if(!t)return;
 all("[data-panel]").forEach(e=>e.hidden=e.dataset.panel!==name);
 all("[data-tab]").forEach(e=>{e.setAttribute("aria-selected",String(e===t));e.tabIndex=e===t?0:-1});
 app.dataset.activeTab=name;if(name==="overview"&&state.chartRows.length)requestAnimationFrame(drawChart);
}
function lookup(){
 const input=$("stock-search"),list=$("search-results");
 let index=-1,seq=0;
 function close(){list.hidden=true;input.setAttribute("aria-expanded","false");input.removeAttribute("aria-activedescendant");index=-1;seq++}
 input.addEventListener("input",async()=>{
  close();list.replaceChildren();const id=seq;if(!input.value.trim())return;
  try{
   const data=await get("/api/v1/instruments/?q="+encodeURIComponent(input.value.trim()));if(seq!==id)return;
   for(const [i,r] of data.results.entries()){
    const li=node("li",r.symbol+"　"+r.name+"　"+r.exchange);li.id="result"+i;li.setAttribute("role","option");
    li.onclick=()=>location.assign("/?symbol="+r.symbol+"&market="+r.exchange);list.append(li);
   }
   if(!data.count)list.append(node("li","查無符合股票"));
  }catch(e){if(seq!==id)return;list.append(node("li",message(e)))}
  list.hidden=false;input.setAttribute("aria-expanded","true");text("search-status",list.textContent);
 });
 input.addEventListener("keydown",e=>{
  if(e.key==="Escape"){close();return}
  if(list.hidden)return;
  if(e.key==="Enter"){e.preventDefault();list.children[Math.max(0,index)]?.click()}
  if(["ArrowDown","ArrowUp"].includes(e.key)){
   e.preventDefault();index=(index+(e.key==="ArrowUp"?-1:1)+list.children.length)%list.children.length;
   [...list.children].forEach((li,i)=>li.setAttribute("aria-selected",String(i===index)));
   input.setAttribute("aria-activedescendant","result"+index);
  }
 });
 document.addEventListener("click",e=>{if(!e.target.closest(".lookup"))close()});
}
function start(){
 lookup();initChart();state.news=[];
 const v1=path=>"/api/v1/"+path+"/"+sym+"/?market="+market;
 const refresh=()=>location.reload();
 $("refresh-quote").onclick=refresh;$("refresh-history").onclick=refresh;
 all("[data-tab],[data-open-tab]").forEach(b=>b.onclick=()=>{location.hash=b.dataset.tab||b.dataset.openTab;window.scrollTo(0,0)});
 all("[data-tab]").forEach((b,i)=>b.onkeydown=e=>{if(["ArrowRight","ArrowLeft"].includes(e.key)){
  const tabs=all("[data-tab]"),next=tabs[(i+(e.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length];next.click();next.focus()}});
 window.onhashchange=()=>tab(location.hash.slice(1)||"overview");window.onhashchange();
 all("[data-kind]").forEach(b=>b.onclick=()=>{state.kind=b.dataset.kind;forecast()});
 $("buy-shortcut").onclick=()=>{state.kind="intraday";forecast()};
 all("[data-horizon]").forEach(b=>b.onclick=()=>{state.h=b.dataset.horizon;forecast()});
 all("[data-news]").forEach(b=>b.onclick=()=>feed(b.dataset.news));
 get(v1("quotes")).then(renderQuote).catch(e=>{text("quote-title",sym);text("quote-market-state","未取得");text("quote-status",message(e))});
 job(v1("history")+"&limit=60",historyView,"history-status");
 job(v1("intraday/candles"),j=>{const real=j.rows;
  j.rows=[];
  for(const r of real){
   if(j.rows.length){
    let tick=Date.parse(j.rows.at(-1).started_at)+60000;
    for(let i=0;i<270&&tick<Date.parse(r.started_at);i++,tick+=60000)j.rows.push({gap:true,started_at:new Date(tick).toISOString()});
   }
   j.rows.push(r);
  }
  state.intraday=j;if(state.period==="intraday")renderIntradayChart()},"chart-source");
 job(v1("holdings"),renderFinance,"company");
 job("/api/v1/news/?symbol="+sym+"&market="+market,j=>{state.news=j.results;feed("all")},"feed");
 job(url+"&view=summary",j=>{
  state.output=j;state.probabilisticForecast=j.forecasts.intraday;
  all("[data-kind]").forEach(b=>b.hidden=!j.forecasts[b.dataset.kind]);
  if(!j.forecasts.opening)state.kind="intraday";forecast();showRecords($("records"),j.history);
 },"ai-status").then(()=>{if(!state.output)text("ai-tag","未取得")});
 job("/api/v1/intraday/hot/",j=>{
  text("hot-list-status",j.rank_date+"　收錄標的依成交股數排序");
  for(const [i,r] of j.results.entries()){
   const li=node("li"),btn=node("button",(i+1)+"　"+r.symbol+" "+r.name+"　"+lotsText(r.volume_shares)+" 張");
   btn.onclick=()=>location.assign("/?symbol="+r.symbol+"&market="+r.exchange);li.append(btn);$("hot-list").append(li);
  }
 },"hot-list-status");
}
function report(data){
 study.replaceChildren();
 function section(title,desc){
  const panel=node("section",null,"section-block");panel.append(node("h2",title),node("p",desc));study.append(panel);return panel;
 }
 const hv=data.historical_validation;if(!hv){text("study","此股票未取得模型研究紀錄。");return}
 const p=section("歷史績效　·　"+hv.cohort+" 個開發交易日","三段時間驗證。Brier分數越低，機率誤差越小。固定50%預測的分數為0.2500。開盤誤差以相對報酬表示，盤中最低價誤差以元表示。");
 const select=node("select");select.setAttribute("aria-label","模型時點");
 for(const val of ["opening","09:05","10:30","12:00","13:00"])select.add(new Option(val==="opening"?"隔日開盤":val,val));
 const holder=node("div");p.append(select,holder);
 select.onchange=()=>{holder.replaceChildren();table(holder,[["分段","訓練日","驗證日","平均絕對誤差","區間涵蓋率","持有3日 Brier","持有5日 Brier"],
 ...hv.folds.filter(f=>f.task===select.value).map(f=>[f.fold,f.training_dates,f.validation_dates,f.task==="opening"?pct(f.price.mae):fmt(f.price.mae),pct(f.price.coverage80),fmt(f.wins["3"].brier,5),fmt(f.wins["5"].brier,5)])])};select.onchange();
 const n=section("候選模型追蹤　·　新聞機率修正","A 為原機率，B 為校準對照，D 加入結構化金融事件。下列為歷史重建分數，未證實穩定增益，未更新首頁機率。");
 table(n,[["盤後","有效日","新聞日","獨立事件","A","B","D"],...["3","5"].map(h=>{const r=data.npa_historical_bootstrap.groups["evening/H"+h];return ["持有"+h+"日",r.days,r.news_days,r.stories,...["A","B","D"].map(k=>fmt(r.brier[k],5))]})]);
 const c=data.prospective_counts;section("自然前瞻　·　獨立帳本","讀取於 "+stamp(data.quality_as_of)+"。已結算 "+c.settled+" 筆，待結算 "+c.pending+" 筆。含今晚 20:00 的預測，16:05 預覽獨立保留。");
 if(data.daily_comparison && typeof dailyContext==="function"){
  try{dailyContext(data.daily_comparison,data.forecasts.opening?.track==="market_open_snapshot")}
  catch{ $("daily-context").hidden=true }
 }
 showRecords(section("CORE 原始預測紀錄","時間為實際產生時間。開盤與盤中進場條件不同，不能直接合併。"),data.history);
}
if(app)start();else job(url,report,"study");
