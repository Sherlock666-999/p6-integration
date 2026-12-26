"use strict";
// Data for this view is deliberately absent from the main forecast payload.
function dailyContext(d,active,root) {
 const q=d.sweet, open=d.opening, m=d.metrics;
 const card=node("section",null,"section-block trial");
 const aged=stamp(new Date()).slice(0,10)>=d.target;
 const cap=node("div",null,"trial-cap");
 cap.append(node("h2","甜蜜價與獲利信心"),node("span",aged?"歷史試算":"研究試算"));
 card.append(cap,node("p",stamp(d.generated_at)+" 產生，預測 "+d.target+(active?"。首頁採動態開盤估計，獲利機率採 CORE。":"。本頁為研究試算。")));
 const rail=node("div",null,"trial-rail");
 for(const [title,value,small] of [
  ["開盤估計",fmt(open.price),"最近交易價位 "+fmt(open.tick)+" 元"],
  ["共同候選限價",fmt(q.price),"預估穿價率 "+pct(q.penetration)],
  ["綜合信心",q.confidence,"兩期等權勝率 "+pct(q.average_win)]
 ]){
  const cell=node("div");
  cell.append(node("span",title),node("strong",value),node("small",small));rail.append(cell);
 }
 card.append(rail,node("p","開盤估計區間 "+open.interval.map(x=>fmt(x)).join(" – ")+" 元。依歷史殘差第 10 至 90 百分位換算，隔日正式價格界線尚未確認。"));
 const compare=node("div",null,"trial-compare");
 for(const h of ["3","5"]){
  const c=node("div"),o=open["h"+h],v=q[h];
  const title=node("h3","持有 "+h+" 日");
  title.append(node("span",v.direction));c.append(title);
  pair(c,"研究試算 · 開盤獲利機率",pct(o.p));
  pair(c,"研究試算 · 開盤淨報酬",pct(o.mean));
  pair(c,"限價穿越後獲利機率",pct(v.p));
  pair(c,"限價穿越後平均淨報酬",pct(v.net));
  const lo=100*v.interval[0],hi=100*v.interval[1];
  const range=node("div",null,"trial-range");
  range.setAttribute("aria-hidden","true");
  const band=node("div"),point=node("b");
  band.style.left=lo+"%";band.style.width=(hi-lo)+"%";point.style.left=(100*v.p)+"%";
  range.append(band,point);
  c.append(range,node("small","穿價後勝率的 95% 區間　"+v.interval.map(pct).join(" – ")));
  compare.append(c);
 }
 card.append(compare,node("p","假設以同一限價進場，第 3 日與第 5 日收盤都獲利的估計機率為 "+pct(q.both)+"。兩期等權平均淨報酬 "+pct(q.average_net)+"，兩個勝率區間均跨過 50%。"));
 card.append(node("p","限價需有正成交量且最低價嚴格低於掛單，只有碰到不算。若開盤已穿價，以開盤價估算，盤中以限價估算。不能確認實際成交。本次不列為買入建議。","trial-caution"));
 const audit=node("section",null,"audit-box");
 audit.id="audit-box";
 const head=node("div",null,"trial-cap");
 const switcher=node("div",null,"segmented");
 switcher.setAttribute("role","group");switcher.setAttribute("aria-label","回放持有期");
 head.append(node("h3","持倉風險與新聞驗證"),switcher);
 const body=node("div");
 audit.append(head,body);
 card.append(audit);
 let selectedWindow="evening";
 function newsAnalysis(container,h){
  const report=d.quant, source=report.sources, ledger=report.ledger;
  const area=node("section"), bar=node("div",null,"trial-cap");
  area.id="news-check";
  const select=node("select");
  select.id="news-window";select.setAttribute("aria-label","新聞驗證時點");
  for(const [v,title] of [["evening","盤後 20:00"],["preopen","盤前 08:45"],...["09:05","10:30","12:00","13:00"].map(v=>[v,v]),["5m","每 5 分鐘"]]){
   select.add(new Option(title,v));
  }
  select.value=selectedWindow;
  bar.append(node("h3","新聞能改善獲利機率嗎？"),select);
  const detail=node("div");detail.setAttribute("aria-live","polite");
  const sensitivity=node("small");
  function draw(){
   const g=report.groups[selectedWindow+"/H"+h], c=g.bounds.newsA, e=g.example;
   const blocks=g.folds.filter(f=>f.qualified);
   sensitivity.textContent="新聞修正平均絕對幅度 "+(g.average_shift*100).toFixed(3)+" 個百分點。將事件確認時間延後 0／5／15／30 分鐘，分別重算有訊號日。相對 CORE 的 Brier 改善量依序為 "+[0,5,15,30].map(n=>g.delay_deltas[n].toFixed(6)).join("、")+"。";
   detail.replaceChildren(node("p",h+" 日持有 · "+g.days+" 個配對日中有 "+g.active_days+" 天出現訊號，涉及 "+g.events+" 則事件。下表只比較有訊號的日期。"));
   detail.dataset.group=g.scope;
   table(detail,[["方法","Brier ↓","Log Loss ↓","Recall"],...[["A","原 CORE"],["B","純機率校準"],["N","只加新聞"]].map(([key,title])=>{
    const v=g.scores[key];return [title,v.brier.toFixed(6),v.logloss.toFixed(5),pct(v.recall)];
   })]);
   const range=[c.refit_low,c.refit_high].map(x=>x.toFixed(6)).join(" 至 ");
   detail.append(node("p","相對 CORE 的 Brier 改善量 "+c.delta.toFixed(6)+"，95% 區間 "+range+"。"+(c.refit_low<=0&&c.refit_high>=0?"區間含零，無法確認改善。":"")+"改善 "+blocks.filter(f=>f.improved).length+" / "+blocks.length+" 段。"));
   if(blocks.length<3)detail.append(node("small","排除未達樣本門檻的時段，第一段訓練 "+g.folds[0].training+" 日、驗證 "+g.folds[0].test+" 日。"));
   detail.append(node("small",e.session+" 歷史試算　"+pct(e.prior)+" → "+pct(e.adjusted)+"。僅示範新聞修正，原始價格與預測均保留。"));
  }
  select.addEventListener("change",()=>{selectedWindow=select.value;draw()});draw();
  area.append(bar,detail);
  const info=node("details");
  info.append(node("summary","檢視權重與採用條件 · "+report.total_passed+" / 14 組通過"));
  info.append(sensitivity);
  info.append(node("p","CPI、非農、利率、台積電營收與已知價格反應分開估計。剔除一般校準帶來的變化，僅保留新聞效果。同日等權，調整後的對數勝算變化最多 ±0.25。"));
  info.append(node("p","三段驗證，每段前隔離 10 個交易日。20 日區塊重抽 10,000 次並重新擬合，112 項比較一起校正。Brier、Log Loss 越低越好，Recall 按 50% 判定。歷史重建結果未列入前瞻。"));
  info.append(node("small",stamp(source.checked)+" 核對 · "+source.healthy+" / "+source.sources+" 個來源通過時效檢查。"+(source.active==null?"涵蓋不足，訊號未知。":source.active?"有可評估訊號。":"沒有符合條件的訊號。")+"前瞻帳本累積 "+ledger.capture+" 筆、"+ledger.dates+" 個目標日，已結算 "+ledger.outcome+" 筆。"));
  if(report.at_close){
   const snap=report.at_close;
   const times=Object.entries(snap.manual).map(([k,a])=>(k==="cpi"?"CPI":"非農")+" "+stamp(a.received).slice(11)+" 手動取得，"+stamp(a.released)+" 公布");
   info.append(node("small",times.join("。")+"。台積電官網最新公告日 "+snap.press_date+"。均已超過 72 小時，不重啟新聞權重。"));
  }
  area.append(info);container.append(area);
 }
 function auditHorizon(h){
  const decision=d.review[h], r=d.analysis.risk[h], n=d.analysis.news[h], e=n.example;
  for(const el of switcher.children)el.setAttribute("aria-pressed",String(el.dataset.term===h));
  body.replaceChildren(node("p",h+" 日觀望 · "+decision.reason+"。試算期間 2025/02/11 至 2026/11/09，最後一筆持有至到期。"));
  const series=[["open","開盤一張"],["close","參考價一張"],["sweet","甜蜜價一張"],["fixed","固定四成"],["vol","波動調整"],["screen","成本篩選一張"]];
  if(d.quant)series.push(["trend","趨勢與波動"]);
  table(body,[["進場方式","筆數","勝率","累計淨報酬","夏普","最大回撤","平均投入"],...series.map(([k,label])=>{
   const v=k==="trend"?d.quant.risk[h]:r[k];return [label,v.fills,pct(v.win),pct(v.total),v.sharpe.toFixed(2),pct(v.mdd),pct(v.util)];
  })]);
  const riskGrid=body.querySelector(".scrollable");
  riskGrid.classList.add("risk-grid");
  const headings=riskGrid.querySelectorAll("th");
  for(const cell of riskGrid.querySelectorAll("td"))cell.dataset.label=headings[cell.cellIndex].textContent;
  riskGrid.querySelectorAll("tr")[3].classList.add("chosen-row");
  body.append(node("small","起始資金 1,000 萬元。各組單獨回放，不重疊持倉。固定四成與波動調整按整張計，買不到一張時略過。每日收盤盯市，現金利息為零，夏普按 252 日年化。"));
  body.append(node("p","成本篩選要求兩期估計淨報酬在加計 0.10 個百分點後仍為正。本次 "+d.stress_ladder.length+" 個價位都未通過。回放平均投入僅 "+pct(r.screen.util)+"，較小回撤也反映現金增加。"));
  if(d.quant){
   const t=d.quant.risk[h];
   body.append(node("p","趨勢與波動策略有 "+t.positive+" / 3 段獲利。相對開盤一張的夏普差 "+(t.sharpe-t.open_sharpe).toFixed(2)+"，95% 區間 "+t.delta_ci.map(v=>v.toFixed(2)).join(" 至 ")+"。"));
   body.append(node("small","近 20 日含息報酬為正才參與，高波動時改掛限價。加收 10 bp 後累計 "+pct(t.stress)+"，移除最大 5 筆獲利後 "+pct(t.exclude5)+"。同平均投入的開盤對照回撤 "+pct(t.same_util_mdd)+"。"));
   const stress=node("details");
   stress.append(node("summary","檢查成本、尾端損失與進場日期"));
   stress.append(node("p","趨勢與波動 · "+t.orders+" 次嘗試，"+t.fills+" 次假設進場。總獲利與總虧損比 "+t.pf.toFixed(2)+"。最差 5% 的平均單筆報酬 "+pct(t.cvar)+"，最差一筆 "+pct(t.worst)+"。"));
   stress.append(node("p","以起始資金為分母，含股利的累計毛報酬為 "+pct(t.gross)+"，累計費稅占 "+pct(t.cost)+"，扣除後為 "+pct(t.total)+"。"));
   stress.append(node("small","三段各自重算的淨報酬　"+t.folds.map(pct).join("、")+"。額外成本 5／10／20 bp 下的全期淨報酬　"+t.stress_totals.map(pct).join("、")+"。"));
   stress.append(node("small","從第一個可驗證日起順延 0 至 "+(t.lag_sharpe.length-1)+" 日，年化夏普依序為 "+t.lag_sharpe.map(x=>x.toFixed(2)).join("、")+"。不同起點共用行情。"));
   if(t.distinct_histories===1)stress.append(node("small","上述起點的首次進場皆為 "+t.first_trade+"，後續交易完全相同，不能用來證明穩定性。"));
   stress.append(node("p","再按交易日曆每 "+h+" 日評估一次，當次未進場就持有現金至下個週期。各個起點都列出，不參與選模。以下為年化夏普。"));
   table(stress,[["順延日數","開盤","甜蜜價","趨勢與波動"],...t.phase.map(x=>[x.offset,...[x.open,x.sweet,x.rule].map(y=>y.sharpe.toFixed(2))])]);
   body.append(stress);
   newsAnalysis(body,h);
  }else body.append(node("p","分時新聞檢核資料暫不可用，沿用原機率。"));
  const old=node("details");old.id="previous-news";
  old.append(node("summary","前版實驗 · 日線模型與事件等權"));
  body.append(old);
  const p=n.active.plain, j=n.active.joint, o=n.active.offset, a=n.adaptive;
  old.append(node("small","事件等權與 CORE 比較，另兩種加權與未加新聞的量價模型比較。改善段數以各自基準計算。"));
  old.append(node("p",n.days+" 個有訊號的交易日，來自 "+n.stories+" 個獨立事件。Brier 分數越低越好。"));
  table(old,[["開盤進場","Brier","Log Loss","Recall","改善段數"],...[["CORE",n.active.original],["事件等權",{...a,folds:a.original.folds}],["未加新聞",p],["四類新聞聯合估計",j],["單獨加權",o]].map(([label,x])=>[label,x.brier.toFixed(6),x.loss.toFixed(5),pct(x.recall),x.folds?x.folds.filter(v=>v>0).length+" / 3":"基準"])]);
  old.append(node("p","每則事件只分配一份權重後，Brier 較 CORE 改善 "+a.original.increment.toFixed(6)+"，95% 區間 "+a.original.ci.map(v=>v.toFixed(6)).join(" 至 ")+"，含零。新聞權重僅供研究，獲利機率採 CORE。"));
  old.append(node("small",e.day+" 歷史試算　CORE "+pct(a.prior)+" → 事件等權 "+pct(e.weighted)+"。當期訓練至 "+n.evidence.through+"。"));
  old.append(node("small","單獨加權實例　"+e.day+" 開盤進場的 "+h+" 日估計由 "+pct(e.base)+" 修正為 "+pct(e.adjusted)+"。取最後一個有訊號的回放日，僅供查核。"));
 }
 for(const h of ["3","5"]){
  const b=node("button",h+" 日");b.type="button";b.dataset.term=h;b.addEventListener("click",()=>auditHorizon(h));switcher.append(b);
 }
 auditHorizon("3");
 function extra(title){
  const det=node("details");det.append(node("summary",title));card.append(det);return det;
 }
 const ladder=extra("比較 "+q.eligible+" 個合格限價");
 const best=h=>q.ladder.reduce((a,b)=>b[h]>a[h]?b:a);
 ladder.append(node("p",["3","5"].map(h=>{
  const row=best("p"+h);
  return "只看 "+h+" 日，"+fmt(row.price)+" 元的估計勝率最高，為 "+pct(row["p"+h])+"（穿價率 "+pct(row.hit)+"）";
 }).join("。")+"。各期排名僅供比較，歷史驗證採共同限價。"));
 ladder.append(node("p","以收盤參考價 "+fmt(d.ref)+" 元以下的 "+q.legal+" 個合法價位試算，保留預估穿價率至少 25%、有效穿價樣本至少 60 的價位。優先選擇兩個持有期都獲利的條件機率最高者。"));
 table(ladder,[["限價","穿價率","3 日勝率","5 日勝率","兩期均獲利"],...q.ladder.map(r=>[fmt(r.price),pct(r.hit),pct(r.p3),pct(r.p5),pct(r.both)])]);
 ladder.querySelectorAll("tr")[1+q.ladder.findIndex(r=>r.price===q.price)].classList.add("chosen-row");
 ladder.append(node("p","表內勝率均以穿價為條件。共同候選限價的穿價且兩期都獲利機率為 "+pct(q.joint_opportunity)+"。信賴區間固定這個價位，未包含重新選價的不確定性。"));
 const validation=extra("檢視動態開盤與機率的歷史驗證");
 validation.append(node("p",m.price.new.n+" 個歷史開發日，依日期擴張訓練。每段前隔離 10 個交易日，以 20 日區塊重抽 10,000 次。這些日期曾參與研究。"));
 table(validation,[["開盤指標","動態模型"],...[
  ["開盤 RMSE（元）","rmse",2],["開盤 MAE（元）","mae",2],["開盤價 R²","r2",6],["跳空報酬 R²","gap_r2",5]
 ].map(([l,k,n])=>[l,fmt(m.price.new[k],n)])]);
 table(validation,[["開盤進場","CORE Brier","CORE Recall"],...["3","5"].map(h=>{
  const r=m["p"+h];return [h+" 日",r.base.brier.toFixed(6),pct(r.base.recall)]
 })]);
 validation.append(node("p","Brier 越低越好。Recall 以 50% 為分類界線。上表為歷史開發資料，獲利機率的研究試算與首頁分開。市場特徵在各段訓練期內依序估計權重，這次 3 日占 "+pct(d.blend["3"])+"，5 日占 "+pct(d.blend["5"])+"。新聞只測試機率修正，不參與選價。"));
 table(validation,[["持有","假設穿價","勝率","每機會","加 10 bp"],...["3","5"].map(h=>{
  const v=m["limit"+h].new;return [h+" 日",v.penetrated+" / "+v.n,pct(v.win),pct(v.opportunity),pct(v.cost10)]
 })]);
 validation.append(node("p","最後兩欄為共同限價策略每次機會的平均淨報酬，以及成本多 0.10 個百分點的結果。未穿價以零報酬計。限價表只採兩期均成熟的 "+m.limit3.new.n+" 日。持倉回放按各自到期日計算，3 日多 "+(m.p3.new.n-m.limit3.new.n)+" 日。歷史 "+d.both_history.n+" 次假設穿價中有 "+d.both_history.wins+" 次兩期都獲利。重疊日期不可當成獨立交易。"));
 if(d.quant){
  const r=d.quant.recent;
  validation.append(node("p",r.start+" 至 "+r.end+" 另核對 "+r.n+" 日。動態開盤 RMSE "+fmt(r.estimate.rmse)+" 元，MAE "+fmt(r.estimate.mae)+" 元。有 "+r.missing_minutes+" 日缺前一日完整分鐘資料，未補作穿價驗證。"));
 }
 const receipts=d.quant?.settlement_check;
 if(receipts){
  const panel=extra("核對已到期的開盤預測 · 4 日");
  panel.append(node("p",stamp(receipts.at)+" 另按日線、持有期間現金股利及原費稅複算。假設以開盤價進場，第三或第五個交易日收盤出場。"));
  table(panel,[["開盤日","絕對誤差","3 日淨報酬","5 日淨報酬"],...receipts.rows.map(r=>[r.day,fmt(r.error)+" 元",pct(r.h3),pct(r.h5)])]);
  panel.append(node("p","同一日期會出現在不同持有期，不能當成 8 筆獨立交易。此表不寫入正式結算帳本，截至當時，12 月 22 日尚未到期。"));
 }
 const inputs=extra("資料日期與新聞權重");
 const check=d.quant?.at_close;
 if(check){
  const label=check.t86==="confirmed"?"法人買賣超與初版相符":check.t86==="revised"?"法人數字已更新":"未取得新版法人資料";
  const timing=check.active==null?"可用新聞涵蓋不足":check.active?"有訊號，歷史檢驗未通過":"未有合格新聞訊號";
  inputs.append(node("p",stamp(check.cutoff)+" 資料截止 · "+stamp(check.completed)+" 完成複算。"+label+"，"+timing+"。保留原 CORE 預測及先前預覽。"));
 }
 inputs.append(node("p","量價、均線、波動、RSI、尾盤與三大法人資料截至 "+d.day+"。美股使用已收盤的台積電 ADR、費半與 Nasdaq，截至 "+d.market.us_through+"。晚間複查法人買賣超與初版一致。成交量依 19:58 取得的交易所日線更新。"));
 inputs.append(node("p","新聞使用 "+d.news.total+" 則歷史金融事件，涵蓋 CPI、非農、聯準會與台積電營收，權重半衰期 24 小時。20:00 複算未取得有效期內可核實的訊號，未套用新聞修正。歷史時點採重建假設。"));
 inputs.append(node("p","資料來源包括臺灣證券交易所、FinMind、富果本機授權行情與原 NPA 事件庫。只展示彙總研究結果，未寫入前瞻帳本。"));
 root.replaceChildren(card);root.hidden=false;

}

function archivedMetrics(data,holderRoot){
 function section(title,desc){const section=node("section",null,"section-block");section.append(node("h2",title),node("p",desc));holderRoot.append(section);return section;}
 const hv=data.historical_validation;if(!hv){text("study","此股票未取得模型研究紀錄。");return}
 const p=section("歷史績效　·　"+hv.cohort+" 個開發交易日","三段時間驗證。Brier分數越低，機率誤差越小。固定50%預測的分數為0.2500。開盤誤差以相對報酬表示，盤中最低價誤差以元表示。");
 const select=node("select");select.setAttribute("aria-label","模型時點");
 for(const val of ["opening","09:05","10:30","12:00","13:00"])select.add(new Option(val==="opening"?"隔日開盤":val,val));
 const holder=node("div");p.append(select,holder);
 select.onchange=()=>{holder.replaceChildren();table(holder,[["分段","訓練日","驗證日","平均絕對誤差","區間涵蓋率","持有3日 Brier","持有5日 Brier"],
 ...hv.folds.filter(f=>f.task===select.value).map(f=>[f.fold,f.training_dates,f.validation_dates,f.task==="opening"?pct(f.price.mae):fmt(f.price.mae),pct(f.price.coverage80),fmt(f.wins["3"].brier,5),fmt(f.wins["5"].brier,5)])])};select.onchange();
 const n=section("候選模型追蹤　·　新聞機率修正","A 為原機率，B 為校準對照，D 加入結構化金融事件。下列為歷史重建分數，未證實穩定增益，未更新首頁機率。");
 table(n,[["盤後","有效日","新聞日","獨立事件","A","B","D"],...["3","5"].map(h=>{const r=data.npa_historical_bootstrap.groups["evening/H"+h];return ["持有"+h+"日",r.days,r.news_days,r.stories,...["A","B","D"].map(k=>fmt(r.brier[k],5))]})]);

}

function archivedReview(){
 const details=node("details",null,"section-block frozen-review");
 const body=node("div");
 details.append(node("summary","2330 歷史研究 · 2026-12-22 甜蜜價、時點與倉位比較"),body);
 study.append(details);
 let busy=false;
 details.ontoggle=async()=>{
   if(!details.open||busy)return;
   busy=true;
   body.replaceChildren(node("p","正在讀取歷史研究…"));
   try{
     const a=await get("/api/v4/forecasts/"+sym+"/archive/?market="+market);
     if(sym!=="2330"||a.study.symbol!==sym||a.study.production!==false)throw Error("資料不符");
     const card=node("div");
     body.replaceChildren(node("p","這是當時保存的分析，僅限 2330。資料時間、價格、新聞及結算狀態均以當時為準。"),card);
     dailyContext(a.study,false,card);
     archivedMetrics(a.summary,body);
   }catch(e){busy=false;body.replaceChildren(node("p","歷史研究暫不可用。"+message(e)))}
 };
}
