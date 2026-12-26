"use strict";
const $=id=>document.getElementById(id), all=s=>[...document.querySelectorAll(s)];
const text=(id,v)=>$(id).textContent=v??"未取得";
const node=(tag,value,cls)=>{const e=document.createElement(tag);if(value!=null)e.textContent=value;if(cls)e.className=cls;return e};
const fmt=(n,d=2)=>n==null?"—":Number(n).toLocaleString("en-US",{maximumFractionDigits:d});
const priceText=n=>fmt(n), integerText=n=>fmt(n,3), lotsText=n=>n==null?"—":fmt(n/1000,3);
const pct=n=>n==null?"—":(n*100).toFixed(2)+"%";
const stamp=v=>v?new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Taipei",dateStyle:"short",timeStyle:"short"}).format(new Date(v)):"未提供";
const taipeiTime=stamp;
const state={period:"60d",chartMode:"candle",chartRows:[],point:0,locked:false,kind:"opening",h:new URLSearchParams(location.search).get("hold")==="5"?5:3};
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
  (rows.length?"日線　"+state.chartRows[0].trade_date+" 至 "+rows.at(-1).trade_date:"日線尚未取得"));
 text("intraday-empty-title",intra?"尚未收到分時資料":"未取得日線");
 text("intraday-empty-message",intra?"分鐘行情依本機權限提供。可切換日線查看已公布資料。":"請檢查資料庫或重新整理。");
 if(rows.length)drawChart();
}
function renderQuote(q){
 state.quote=q;
 text("quote-title",(sym==="5347"?"世界先進":q.instrument_name)+"　"+sym);text("quote-price",priceText(q.price));
 const minute=q.data_mode==="minute";
 document.querySelector(".quote-label").textContent=minute?"最近成交":"收盤價";
 text("quote-market-state",minute?(q.live?"分鐘行情":"分鐘資料延遲"):q.stale?"行情待更新":"最近收盤");
 if(q.previous_close!=null&&q.price!=null){
  const delta=q.price-q.previous_close,sign=delta>0?"+":"";
  text("quote-change",sign+fmt(delta)+"  ("+sign+(delta/q.previous_close*100).toFixed(2)+"%)");
  $("quote-change").dataset.direction=delta>0?"up":delta<0?"down":"flat";
 }
 text("quote-status",q.price?q.source+"　"+stamp(q.provider_asof)+"　·　成交 "+lotsText(q.volume_shares)+" 張":"目前無收盤資料");
 $("quote-trace")?.remove();
}
function historyView(j){
 state.history=j;renderDailyOverview(j.results);renderHistoryTable(j.results);renderIntradayChart();
 const r=j.results.at(-1);text("history-source",market);text("history-status",r?.trade_date??"日線未取得");
 for(const k of ["open","high","low","close"])text("summary-"+k,priceText(r?.[k]));
 text("summary-volume",r?lotsText(r.volume_shares)+" 張":"—");
 text("history-details","個股日成交資訊，資料庫共 "+j.available_count+" 個交易日。");
}
function forecast(){
 const rec=state.kind==="intraday" && state.selected ? state.selected : state.output.forecasts[state.kind], f=rec?.forecast, intra=state.kind==="intraday";
 $("context-link").hidden=intra||!f||!state.output.daily_comparison_available;
 const audit=state.output.decision_review?.[state.h];
 const sweet=!intra && !!(audit && f?.order);
 $("sweet-quote").hidden=$("review-summary").hidden=!sweet;
 if(sweet){
   const old=stamp(new Date())>=rec.target_session+" 09:00";
   const statusNames={QUALIFIED:"正式合格",PAPER_TRADE:"前瞻模擬",WATCH:"觀察",NO_TRADE:"不交易",INSUFFICIENT_DATA:"資料不足",STALE_DATA:"資料過期",RISK_BLOCKED:"風險阻擋",HISTORICAL:"歷史紀錄"};
   text("sweet-price",priceText(audit.price));
   text("review-h",(old?"歷史研究參考價":"研究甜蜜價")+" · 持有 "+state.h+" 日");
   text("review-status",old?"歷史紀錄":(statusNames[audit.status]||audit.status));
   text("sweet-hit",pct(audit.penetration));
   text("sweet-win",pct(audit.win_probability));
   text("sweet-net",pct(audit.mean));
   text("review-risk","每次掛單期望 "+pct(audit.ev)+" · 穿價樣本 "+audit.samples+" 筆");
   text("review-reason",audit.reasons.join("。"));
   text("dynamic-est","動態開盤獲利試算 "+pct(audit.dynamic)+" · 研究中");
   const peers=$("peer-ranks");
   peers.replaceChildren();
   for(const p of audit.peers){
     const a=node("a");a.href="/?symbol="+p.symbol+"&market="+(p.symbol==="5347"?"TPEX":"TWSE")+"&hold="+state.h;
     if(p.symbol===sym)a.setAttribute("aria-current","page");
     a.append(node("strong",p.symbol),node("span",p.rank+" · "+pct(p.strength)),node("span",priceText(p.price)),node("span",pct(p.ev)));
     peers.append(a);
   }
   text("peer-caption",state.h+" 日機會排序 · "+audit.peers.length+" 檔");
   $("context-link").href="/research/?symbol="+sym+"&market="+market+"&hold="+state.h+"#daily-context";
 }
 $("ai-body").hidden=!f; text("ai-status",f?"":"本檔未取得模型輸出，不沿用其他股票的價格或機率。");
 text("ai-tag",f?(intra?(stamp(new Date()).slice(0,10)===rec.target_session?"盤中估計":"歷史時點"):(stamp(new Date())>=rec.target_session+" 09:00"?"歷史預測":(f.stage==="preopen"?"盤前預測":f.stage==="initial"?"最新估計":"盤後預測"))):"未取得");if(!f)return;
 select("kind",state.kind);select("horizon",state.h);
 const dynamic=!intra;
 const r=f.returns?.[state.h], range=intra?f.remaining_low_quantiles:f.opening_price_quantiles;
 text("ai-date",stamp(rec.generated_at)+" 產生　·　"+(intra?"當日盤中":"預測 "+rec.target_session.slice(5)));
 text("ai-price-name",intra?"AI參考買入價":dynamic?"預測開盤價":"基準開盤估計");text("ai-price",priceText(intra?f.reference_buy:f.predicted_open));
 text("range-label",intra?"剩餘最低價區間":"開盤預測區間");text("price-range",fmt(range?.p10)+" – "+fmt(range?.p90));
 $("touch-line").hidden=!intra;text("touch",pct(f.touch_probability));text("win-label",intra?"穿價後獲利機率":"開盤進場獲利機率");
 text("win",r?.win_probability==null?"樣本不足":pct(r.win_probability));text("net",pct(r?.mean));
 text("ai-note",dynamic?"較交易所參考價 "+fmt(f.reference)+" 元 "+(f.predicted_gap>0?"+":"")+pct(f.predicted_gap)+"。":intra?"當時市價 "+fmt(f.current)+" 元，與參考價差 "+fmt(f.current-f.reference_buy)+" 元。限價穿越是假設進場，無法保證成交。":"以 "+fmt(f.reference)+" 元為基準。開盤跳空中位數 "+pct(f.opening_gap_quantiles?.p50)+"，未確認次日公司行動調整。");
 const old=state.output.forecasts.intraday;$("buy-shortcut").hidden=intra||!old;
 if(old)text("buy-shortcut","查看 "+old.target_session.slice(5)+" AI參考買入價 "+fmt(old.forecast.reference_buy)+" 元 ›");
 $("ai-detail").replaceChildren();
 pair($("ai-detail"),"目標交易日",rec.target_session);pair($("ai-detail"),"條件樣本",r?.samples);
 if(dynamic){
  pair($("ai-detail"),"開盤模型",f.opening_version==="CORE-US-Gap-1"?"美股隔夜變動 · 線性迴歸":"量價與市場指標 · Ridge");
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
 container.replaceChildren();
 if(!history.length)container.append(node("p","未取得本檔預測。"));
 for(const rec of history){
  const f=rec.forecast,open=rec.forecast_type==="opening";
  pair(container,stamp(rec.generated_at)+"　"+(open?"動態開盤估計":"盤中參考買入")+"　"+fmt(open?f.predicted_open:f.reference_buy)+" 元",
   "持有3日 "+pct(f.returns["3"]?.win_probability)+"　持有5日 "+pct(f.returns["5"]?.win_probability));
  if(rec.settlements.length)container.append(node("p",rec.settlements.map(v=>v.h+"日 "+(v.net==null?"未穿價":pct(v.net))).join("　"),"dim"));
 }
}
function renderFinance(j){
 const c=j.company,r=j.reports[0],stats=j.short_term;
 text("company-name",c.full_name);pair($("company"),"市場／產業",c.market+" · "+c.industry);
 pair($("company"),"設立日期",c.founded_on);pair($("company"),"實收資本額",c.capital==null?"—":fmt(c.capital/1e8)+" 億元");
 pair($("company"),"近5日漲跌幅",stats.five_day_return_pct==null?"—":stats.five_day_return_pct+"%");
 pair($("company"),"相對近60日高點",stats.drawdown_pct==null?"—":stats.drawdown_pct+"%");
 if(r){
  pair($("fund"),r.period_end+"  單季 EPS",fmt(r.eps)+" 元");
  pair($("fund"),"毛利率／淨利率",fmt(r.gross_margin)+"% ／ "+fmt(r.net_margin)+"%");
  pair($("fund"),r.pe_date+" 本益比",fmt(r.pe_ratio));
  pair($("fund"),"股價淨值比",fmt(r.pb_ratio));
  pair($("fund"),"殖利率",r.dividend_yield==null?"—":fmt(r.dividend_yield)+"%");
  $("fund").append(node("p","FinMind · 淨值比及殖利率基準日 "+r.valuation_date));
 }else text("fund","未取得財務資料");
 table($("revenue"),[["資料月份","營收（億元）","月增率","年增率"],...j.revenues.map(x=>[x.revenue_month.slice(0,7),fmt(x.revenue/1e8),...["mom_pct","yoy_pct"].map(k=>x[k]==null?"—":fmt(x[k])+"%")])]);
 $("revenue").append(node("p","FinMind · 最近 24 個月。"));
 const flow=j.institutional_flow;
 if(flow.rows.length){
  table($("flow"),[["日期","外陸資","投信","自營商"],...flow.rows.map(x=>[x.trade_date.slice(5),...[x.foreign_net,x.trust_net,x.dealer_net].map(v=>lotsText(v))])]);
  $("flow").append(node("p","FinMind · 單位為張，外陸資不含外資自營商。"));
 }else text("flow","未附本機法人明細。");
}
function feed(filter){
 state.filter=filter;
 select("news",filter);$("feed").replaceChildren();
 for(const row of state.news.filter(x=>filter==="all"||x.category===filter)){
  const article=node("article");article.append(node("small",stamp(row.published_at)+"　"+row.source),node("h3",row.title),node("p",row.summary));
  if(row.link?.startsWith("https://")){const a=node("a","查看來源 ↗");a.href=row.link;a.rel="noreferrer";a.target="_blank";article.append(a)}
  $("feed").append(article);
 }
 if(!$("feed").children.length)text("feed","尚無這類訊息。");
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
const setMinutes=j=>{const real=j.rows;
  j.rows=[];
  for(const r of real){
   if(j.rows.length){
    let tick=Date.parse(j.rows.at(-1).started_at)+60000;
    for(let i=0;i<270&&tick<Date.parse(r.started_at);i++,tick+=60000)j.rows.push({gap:true,started_at:new Date(tick).toISOString()});
   }
   j.rows.push(r);
  }
  state.intraday=j;if(state.period==="intraday")renderIntradayChart()};
function setOutput(j){
 state.output=j;state.selected=null;
 const r=j.forecasts.intraday;
 state.probabilisticForecast=r?{...r,sessionHistory:j.history.filter(x=>x.forecast_type==="intraday"&&x.target_session===r.target_session)}:null;
}
document.addEventListener("core:forecast-select",e=>{
 const record=state.output?.history.find(r=>r.forecast_id===e.detail);
 if(record){state.selected=record;state.kind="intraday";forecast()}
});
function start(){
 lookup();initChart();state.news=[];
 const v1=path=>"/api/v1/"+path+"/"+sym+"/?market="+market;
 const refresh=()=>location.reload();
 const newsUrl=app.dataset.newsSymbol ? "/api/v1/news/?symbol="+sym+"&market="+market : "/api/v1/news/?scope=market";
 $("refresh-quote").onclick=refresh;$("refresh-history").onclick=refresh;
 all("[data-tab],[data-open-tab]").forEach(b=>b.onclick=()=>{
  const next=b.dataset.tab||b.dataset.openTab;
  if(next==="news"){location.assign("/news/");return}
  location.hash=next;window.scrollTo(0,0)
 });
 all("[data-tab]").forEach((b,i)=>b.onkeydown=e=>{if(["ArrowRight","ArrowLeft"].includes(e.key)){
  const tabs=all("[data-tab]"),next=tabs[(i+(e.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length];next.click();next.focus()}});
 window.onhashchange=()=>tab(location.hash.slice(1)||app.dataset.defaultTab||"overview");window.onhashchange();
 all("[data-kind]").forEach(b=>b.onclick=()=>{state.selected=null;state.kind=b.dataset.kind;forecast()});
 $("buy-shortcut").onclick=()=>{state.selected=null;state.kind="intraday";forecast()};
 all("[data-horizon]").forEach(b=>b.onclick=()=>{state.h=b.dataset.horizon;forecast()});
 all("[data-news]").forEach(b=>b.onclick=()=>feed(b.dataset.news));
 get(v1("quotes")).then(renderQuote).catch(e=>{text("quote-title",sym);text("quote-market-state","未取得");text("quote-status",message(e))});
 job(v1("history")+"&limit=60",historyView,"history-status");
 job(v1("intraday/candles"),setMinutes,"chart-source");
 job(v1("holdings"),renderFinance,"company");
 job(newsUrl,j=>{state.news=j.results;feed("all");text("news-time",j.feeds.map(x=>x.feed.toUpperCase()+" "+stamp(x.acquired)).join("　"))},"feed");
 job(url+"&view=summary",j=>{
  setOutput(j);
  all("[data-kind]").forEach(b=>b.hidden=!j.forecasts[b.dataset.kind]);
  if(j.forecasts.intraday&&(!j.forecasts.opening || j.history[0]?.forecast_type==="intraday"&&j.forecasts.intraday.target_session===stamp(new Date()).slice(0,10)))state.kind="intraday";forecast();showRecords($("records"),j.history);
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
 const d=data.audit,rec=data.forecasts.opening;
 renderReview(data);
 if(rec){
   const f=rec.forecast;
   section(sym+" 模型與新聞","行情日 "+f.feature_day+"　·　訓練標籤截至 "+f.trained_through+"　·　"+rec.model_version+"　·　"+f.model_hash.slice(0,12)+"。預測時近 72 小時可見 "+f.visible_event_ids.length+" 則訊息，新聞修正未通過驗證，未介入定價及機率。");
 }
 if(d){
   const q=d.quality;
   const box=section("歷史開發驗證　·　"+d.folds[0].start+" 至 "+d.folds.at(-1).end,"逐年擴張訓練，隔離 10 個交易日。測試涵蓋 "+q.n+" 筆開盤，RMSE "+fmt(q.rmse,4)+" 元，前收基準 "+fmt(q.close_rmse,4)+" 元，價格 R² "+fmt(q.r2,5)+"。研究組使用正則化 Logistic，Recall 分類門檻為 50%，未替換首頁機率。");
   table(box,[["開盤進場","CORE Brier","CORE Recall","研究 Brier","研究 Recall"],...["3","5"].map(h=>[h+" 日",fmt(q[h].brier,5),pct(q[h].recall),fmt(q[h].conditional_brier,5),pct(q[h].conditional_recall)])]);
   const risk=section("交易驗收　·　尚未通過","初始 1,000 萬元，每次一張、不重疊，收盤盯市，計入費稅及現金股利。正期望篩選依預測值，Alpha 以加權指數日報酬迴歸年化。低曝險會降低回撤。");
   function metric(name,r){return [name,r.trades,pct(r.win),fmt(r.sharpe),fmt(r.sortino),fmt(r.calmar),fmt(r.pf),pct(r.mdd),pct(r.ev),pct(r.alpha)]}
   const header=["方案","筆數","勝率","Sharpe","Sortino","Calmar","PF","MDD","EV","Alpha"];
   table(risk,[header,...[["positive","正期望限價"],["all","全限價"],["open","開盤"],["timing","風險調整選時"],["conditional","條件機率選時"]].flatMap(([k,name])=>["3","5"].map(h=>metric(name+" "+h+"日",d.policies[k][h])))]);
   const details=node("details");details.append(node("summary","分年驗證與訓練區間"));
   table(details,[header,...d.folds.flatMap(b=>["3","5"].map(h=>metric(b.start.slice(0,4)+" 年 "+h+"日，訓練至 "+b.trained,b.metrics[h])))]);
   risk.append(details);
 }
 section("前瞻結算","本檔已記錄 "+data.counts.issued+" 筆預測，已結算 "+data.counts.settled_labels+" 個持有期。歷史重放另計。");
 if(data.has_archive)archivedReview();
 showRecords(section("預測紀錄","依實際產生時間排序，開盤與盤中進場條件不同。"),data.history);
}
if(app){
 start();
 setInterval(async()=>{
   const time=stamp(new Date()).slice(11);
   if(document.hidden||!((time>="08:30"&&time<="13:35")||(time>="19:50"&&time<="20:10")))return;
   try{
     const u="/api/v1/quotes/"+sym+"/?market="+market;
     const [q,j]=await Promise.all([get(u),get(url+"&view=summary")]);
     renderQuote(q);
     if(j.history[0]?.generated_at!==state.output?.history[0]?.generated_at || j.decision_review?.[state.h]?.status!==state.output?.decision_review?.[state.h]?.status){
       setOutput(j);all("[data-kind]").forEach(b=>b.hidden=!j.forecasts[b.dataset.kind]);forecast();showRecords($("records"),j.history);
     }
     if(state.intraday?.data_as_of!==q.provider_asof || state.period==="intraday")
       setMinutes(await get("/api/v1/intraday/candles/"+sym+"/?market="+market));
     if(q.data_mode==="close" && q.trade_date!==state.history?.end_date) historyView(await get("/api/v1/history/"+sym+"/?market="+market+"&limit=60"));
     if(!document.querySelector("#panel-news").hidden){
       const v=await get(app.dataset.newsSymbol ? "/api/v1/news/?symbol="+sym+"&market="+market : "/api/v1/news/?scope=market");
       state.news=v.results;feed(state.filter||"all");text("news-time",v.feeds.map(x=>x.feed.toUpperCase()+" "+stamp(x.acquired)).join("　"));
     }
   }catch{ text("quote-market-state","更新失敗 · 上次資料") }
 },60000);
}else job(url,report,"study");
