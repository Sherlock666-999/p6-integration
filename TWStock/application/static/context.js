"use strict";
// Data for this view is deliberately absent from the main forecast payload.
function dailyContext(d) {
 const root=$("daily-context"), q=d.sweet, open=d.opening, m=d.metrics;
 const card=node("section",null,"section-block trial");
 const aged=stamp(new Date()).slice(0,10)>=d.target;
 const cap=node("div",null,"trial-cap");
 cap.append(node("h2","甜蜜價與獲利信心"),node("span",aged?"歷史試算":"研究試算"));
 card.append(cap,node("p",stamp(d.generated_at)+" 產生，預測 "+d.target+"。驗證未達標，首頁保留 CORE。"));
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
  pair(c,"開盤進場獲利機率",pct(o.p));
  pair(c,"開盤進場平均淨報酬",pct(o.mean));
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
 function auditHorizon(h){
  const decision=d.review[h], r=d.analysis.risk[h], n=d.analysis.news[h], e=n.example;
  for(const el of switcher.children)el.setAttribute("aria-pressed",String(el.dataset.term===h));
  body.replaceChildren(node("p",h+" 日觀望 · "+decision.reason+"。試算期間 2025/02/11 至 2026/11/09，最後一筆持有至到期。"));
  const series=[["open","開盤一張"],["close","參考價一張"],["sweet","甜蜜價一張"],["fixed","固定四成"],["vol","波動調整"],["screen","成本篩選一張"]];
  table(body,[["進場方式","筆數","勝率","累計淨報酬","夏普","最大回撤","平均投入"],...series.map(([k,label])=>{
   const v=r[k];return [label,v.fills,pct(v.win),pct(v.total),v.sharpe.toFixed(2),pct(v.mdd),pct(v.util)];
  })]);
  const riskGrid=body.querySelector(".scrollable");
  riskGrid.classList.add("risk-grid");
  const headings=riskGrid.querySelectorAll("th");
  for(const cell of riskGrid.querySelectorAll("td"))cell.dataset.label=headings[cell.cellIndex].textContent;
  riskGrid.querySelectorAll("tr")[3].classList.add("chosen-row");
  body.append(node("small","起始資金 1,000 萬元。各組單獨回放，不重疊持倉。固定四成與波動調整按整張計，買不到一張時略過。每日收盤盯市，現金利息為零，夏普按 252 日年化。"));
  body.append(node("p","成本篩選要求兩期估計淨報酬在加計 0.10 個百分點後仍為正。本次 "+d.stress_ladder.length+" 個價位都未通過。回放平均投入僅 "+pct(r.screen.util)+"，較小回撤也反映現金增加。"));
  body.append(node("h3","新聞有幫助嗎？"));
  const p=n.active.plain, j=n.active.joint, o=n.active.offset, a=n.adaptive;
  body.append(node("small","事件等權與 CORE 比較，另兩種加權與未加新聞的量價模型比較。改善段數以各自基準計算。"));
  body.append(node("p",n.days+" 個有訊號的交易日，來自 "+n.stories+" 個獨立事件。Brier 分數越低越好。"));
  table(body,[["開盤進場","Brier","Log Loss","Recall","改善段數"],...[["CORE",n.active.original],["事件等權",{...a,folds:a.original.folds}],["未加新聞",p],["四類新聞聯合估計",j],["單獨加權",o]].map(([label,x])=>[label,x.brier.toFixed(6),x.loss.toFixed(5),pct(x.recall),x.folds?x.folds.filter(v=>v>0).length+" / 3":"基準"])]);
  body.append(node("p","每則事件只分配一份權重後，Brier 較 CORE 改善 "+a.original.increment.toFixed(6)+"，95% 區間 "+a.original.ci.map(v=>v.toFixed(6)).join(" 至 ")+"，含零。三種加權均未通過，正式預測沿用 CORE。"));
  body.append(node("small",e.day+" 歷史試算　CORE "+pct(a.prior)+" → 事件等權 "+pct(e.weighted)+"。當期訓練至 "+n.evidence.through+"。"));
  body.append(node("small","單獨加權實例　"+e.day+" 開盤進場的 "+h+" 日估計由 "+pct(e.base)+" 修正為 "+pct(e.adjusted)+"。取最後一個有訊號的回放日，僅供查核。"));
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
 const validation=extra("檢視三段歷史驗證與原模型比較");
 validation.append(node("p",m.price.new.n+" 個歷史開發日，依日期擴張訓練。每段前隔離 10 個交易日，以 20 日區塊重抽 10,000 次。這些日期曾參與研究。"));
 table(validation,[["開盤指標","原 CORE","動態試算"],...[
  ["開盤 RMSE（元）","rmse",2],["開盤 MAE（元）","mae",2],["開盤價 R²","r2",6],["跳空報酬 R²","gap_r2",5]
 ].map(([l,k,n])=>[l,fmt(m.price.base[k],n),fmt(m.price.new[k],n)])]);
 table(validation,[["開盤進場","原 Brier","新 Brier","原 Recall","新 Recall"],...["3","5"].map(h=>{
  const r=m["p"+h];return [h+" 日",r.base.brier.toFixed(6),r.new.brier.toFixed(6),pct(r.base.recall),pct(r.new.recall)]
 })]);
 validation.append(node("p","Brier 越低越好。Recall 以 50% 為分類界線。價格誤差三段都下降，但配對差異未達顯著。3 日 Brier 變差，5 日只略低於原模型。市場特徵在各段訓練期內依序估計權重，這次 3 日占 "+pct(d.blend["3"])+"，5 日占 "+pct(d.blend["5"])+"。新聞只測試機率修正，不參與選價。"));
 table(validation,[["持有","假設穿價","勝率","每機會","加 10 bp"],...["3","5"].map(h=>{
  const v=m["limit"+h].new;return [h+" 日",v.penetrated+" / "+v.n,pct(v.win),pct(v.opportunity),pct(v.cost10)]
 })]);
 validation.append(node("p","最後兩欄為共同限價策略每次機會的平均淨報酬，以及成本多 0.10 個百分點的結果。未穿價以零報酬計。歷史 "+d.both_history.n+" 次假設穿價中有 "+d.both_history.wins+" 次兩期都獲利。重疊日期不可當成獨立交易。"));
 const inputs=extra("資料日期與新聞權重");
 inputs.append(node("p","量價、均線、波動、RSI、尾盤與三大法人資料截至 "+d.day+"。美股使用已收盤的台積電 ADR、費半與 Nasdaq，截至 "+d.market.us_through+"。本次採用盤後初版法人資料，可能修訂。"));
 inputs.append(node("p","新聞使用 "+d.news.total+" 則歷史金融事件，涵蓋 CPI、非農、聯準會與台積電營收，權重半衰期 24 小時。這次未取得有效期內可核實的訊號，不加新聞修正。歷史時點採重建假設。"));
 inputs.append(node("p","資料來源包括臺灣證券交易所、FinMind、富果本機授權行情與原 NPA 事件庫。只展示彙總研究結果，未寫入前瞻帳本。"));
 root.replaceChildren(card);root.hidden=false;
 if(location.hash==="#daily-context")requestAnimationFrame(()=>root.scrollIntoView());
}
