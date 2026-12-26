"use strict";
function renderReview(data){
 const root=$("daily-context"), f=data.forecasts.opening?.forecast;
 const review=data.review||{}, hist=review.history, prices=review.prices;
 root.replaceChildren(); root.hidden=false;
 if(f?.order){
  const q=f.order, card=node("section",null,"section-block trial");
  const cap=node("div",null,"trial-cap");
  cap.append(node("h2","兩期共用甜蜜價與獲利信心"),node("span",sym+"　"+data.forecasts.opening.target_session+" 試算"));
  const rail=node("div",null,"trial-rail");
  const same=(q["3"].win_probability+q["5"].win_probability)/2;
  const direction=r=>r.win_probability>.5&&r.mean>0?"偏正向":r.win_probability<.5&&r.mean<0?"偏保守":"訊號分歧";
  const tone=direction(q["3"])===direction(q["5"])?direction(q["3"]):"兩期分歧";
  for(const [title,value,small] of [
    ["預測開盤價",priceText(f.predicted_open),"最近合法價位 "+priceText(f.nearest_tick)+" 元"],
    ["甜蜜點價格",priceText(q.price),"預估穿價率 "+pct(q.penetration)],
    ["綜合信心",tone,"兩期等權獲利機率 "+pct(same)]
  ]){
   const cell=node("div");
   cell.append(node("span",title),node("strong",value),node("small",small));rail.append(cell);
  }
  const compare=node("div",null,"trial-compare");
  ["3","5"].forEach((h,i)=>{
   const c=node("div"), v=q[h], op=f.returns[h], title=node("h3","持有 "+h+" 日");
   title.append(node("span",direction(v)));c.append(title);
   pair(c,"開盤獲利機率",pct(op.win_probability));pair(c,"開盤平均淨報酬",pct(op.mean));
   pair(c,"甜蜜價穿價後獲利機率",pct(v.win_probability));pair(c,"穿價後平均淨報酬",pct(v.mean));
   const ci=prices?.intervals?.[i];
   if(ci){
    const range=node("div",null,"trial-range"),band=node("div"),point=node("b");
    range.setAttribute("aria-hidden","true");
    band.style.left=ci[0]*100+"%";band.style.width=(ci[1]-ci[0])*100+"%";point.style.left=v.win_probability*100+"%";
    range.append(band,point);c.append(range,node("small","穿價後獲利機率 95% 區間　"+ci.map(pct).join(" – ")));
   }
   compare.append(c);
  });
  card.append(cap,rail,compare,node("p","穿價後兩期都獲利的估計機率 "+pct(q.both)+"，穿價且兩期都獲利 "+pct(q.both*q.penetration)+"。穿價樣本 "+q.samples+" 筆。"));
  card.append(node("small","勝率高於一半且平均淨報酬為正才標示偏正向，兩者皆低則偏保守。區間固定候選價格，以 20 交易日區塊重抽，未計入重新選價的不確定性。"));
  card.append(node("p","共同甜蜜價試算。最低價須嚴格低於限價，開盤已穿價時按開盤估算，盤中按限價估算。無法保證成交或獲利。","trial-caution"));
  if(prices?.rows?.length){
    const list=prices.rows, detail=node("details");
    detail.append(node("summary","檢視 "+list.length+" 個合法限價 · 共評估 "+q.ticks+" 個價位"));
    detail.append(node("p","完整列出合法候選價位。候選資格需同時達到預估穿價率至少 25%、有效樣本至少 60；未達資格的價格仍保留作診斷，但不產生前瞻模擬候選。甜蜜價與各持有期最適價是不同決策。"));
    for(const h of ["3","5"]){
     const key="p"+h, candidates=list.filter(v=>v.eligible&&v[key]!=null);
     if(candidates.length){
      const top=candidates.reduce((a,b)=>a[key]>b[key]?a:b);
      detail.append(node("p",h+" 日合格候選中估計最高為 "+priceText(top.price)+" 元，穿價後獲利機率 "+pct(top[key])+"，穿價率 "+pct(top.penetration)+"。"));
     }else detail.append(node("p",h+" 日目前沒有同時符合穿價率與有效樣本門檻的價格。"));
    }
    table(detail,[["限價","候選資格","穿價率","3 日獲利","5 日獲利","兩期均獲利","3 日淨報酬","5 日淨報酬"],...list.map(v=>[priceText(v.price),v.eligible?"符合":"未符合",pct(v.penetration),pct(v.p3),pct(v.p5),pct(v.both),...v.means.map(pct)])]);
    const tr=detail.querySelectorAll("tr")[list.findIndex(v=>v.price===q.price)+1];
    tr?.classList.add("chosen-row");card.append(detail);
    if(prices.methods){
     const methods=node("details"),methodRows=[["方法","持有期","價格","資格","穿價率","穿價且獲利","每次掛單期望","尾端風險","有效樣本"]];
     const methodNames={P0:"原 CORE",P1:"最高聯合獲利",P2:"最高掛單期望",P3:"風險調整期望"};
     for(const h of ["3","5"])for(const id of ["P0","P1","P2","P3"]){
      const m=prices.methods[h][id];
      methodRows.push([methodNames[id],h+" 日",priceText(m.price),m.eligible?"符合":"未符合",pct(m.penetration),pct(m.p_joint_win),pct(m.e_order),pct(m.downside_per_order),fmt(m.ess,1)]);
     }
     methods.append(node("summary","比較 P0 至 P3 獨立選價"));
     methods.append(node("p","每次掛單期望 = 嚴格穿價機率 × 穿價後平均淨報酬。未穿價報酬計零。P3 風險係數 λ = "+prices.protocol.risk_lambda+"，風險為穿價機率乘穿價條件 CVaR95。"));
     table(methods,methodRows);card.append(methods);
    }
  }else card.append(node("small","本次缺少可核對的模型或輸入快照，僅顯示已保存結果。"));
  root.append(card);
 }
 if(data.decision_review){
  const section=node("section",null,"section-block trial"),head=node("div",null,"trial-cap");
  head.append(node("h2","四檔橫向候選排名"),node("span","依每次掛單期望排序"));section.append(head);
  const ledger=data.paper_ledger||{count:0};
  section.append(node("small","本機前瞻影子帳本："+ledger.count+" 筆；只記錄正式預測時點新產生的候選，不回填歷史預測。"));
  const statusNames={QUALIFIED:"正式合格",PAPER_TRADE:"前瞻模擬",WATCH:"觀察",NO_TRADE:"不交易",INSUFFICIENT_DATA:"資料不足",STALE_DATA:"資料過期",RISK_BLOCKED:"風險阻擋",HISTORICAL:"歷史紀錄"};
  for(const h of ["3","5"]){
   const d=data.decision_review[h];if(!d?.peers)continue;
   section.append(node("h3",h+" 日 · "+(statusNames[d.status]||d.status)));
   table(section,[["排名","股票","相對強弱名次","參考價","每次掛單期望"],...d.peers.map(v=>[v.rank,v.symbol,v.relative_strength_rank,priceText(v.price),pct(v.ev)])]);
   section.append(node("small",d.reasons?.join("；")||"符合候選條件。網站不送出券商委託。"));
  }
  root.append(section);
 }
 if(hist){
  const panel=node("section",null,"section-block trial"),head=node("div",null,"trial-cap");
  const group=node("div",null,"segmented"),body=node("div");
  group.setAttribute("role","group");group.setAttribute("aria-label","研究持有期");
  head.append(node("h2","持倉風險與新聞驗證"),group);panel.append(head,body);
  let slot="evening";
  function draw(h){
   for(const b of group.children)b.setAttribute("aria-pressed",String(b.dataset.term===h));
   body.replaceChildren(node("p",hist.start+" 年至 "+hist.last+" 的歷史開發結果。每次一張、不重疊，已計入費稅。歷史樣本不計入自然前瞻。"));
   const offer=data.decision_review?.[h], stats=offer?.audit;
   if(offer){
     body.append(node("h3",h+" 日獨立甜蜜價 · "+offer.status));
     body.append(node("p","限價 "+priceText(offer.price)+" 元 · 穿價率 "+pct(offer.penetration)+" · 穿價後獲利 "+pct(offer.win_probability)+" · 每次掛單期望 "+pct(offer.ev)));
     body.append(node("small","各持有期獨立選擇扣費後每次掛單期望最高的合格價格，未穿價計零。"+offer.reasons.join("。")));
   }
   if(stats){
     body.append(node("h3","動態開盤獲利試算 · "+pct(offer.dynamic)));
     table(body,[["歷史開發","Recall","Brier","預測達 50% 日數","命中率"],...[stats.base,stats.dynamic].map((m,i)=>[i?"動態試算":"原機率",pct(m.recall),fmt(m.brier,6),m.signals,pct(m.precision)])]);
     body.append(node("p","2024–2026 年度重播 · "+stats.days+" 個成熟日。限價研究條件成立 "+stats.signals+" 日，平均間隔 "+(stats.wait==null?"無法估計":fmt(stats.wait,1)+" 個交易日")+"，其中 "+stats.hit+" 日穿價，非重疊 "+stats.trades+" 筆。"));
     body.append(node("small","另有 "+stats.miss+" 日條件未成立但事後穿價且獲利，含重疊持有窗。動態機率尚未通過穩定性驗收。"));
   }
   const audit=review.validation;
   if(audit?.policies?.[h] && audit.gap?.length===2){
    const [a,b]=audit.gap;
    body.append(node("h3","08:45 盤前開盤價驗證"));
    body.append(node("p","2024 年至 "+audit.end+"，共 "+audit.days+" 日。"+(audit.enabled?"盤前啟用美股隔夜估計，資料未更新時沿用原估計。":"維持原開盤模型。")+" 開盤價驗證不代表交易策略通過。"));
    table(body,[["開盤估計","RMSE（元）","MAE（元）","跳空 R²","方向命中"],
      ...[a,b].map((v,i)=>[i?"美股隔夜":"原模型",fmt(v.rmse,3),fmt(v.mae,3),fmt(v.r2,4),pct(v.direction)])]);
    body.append(node("h3","策略驗證 · 持有 "+h+" 日"));
    table(body,[["歷史策略","筆數","勝率","夏普","Sortino","Calmar","PF","最大回撤","EV","Alpha"],
      ...Object.entries(audit.policies[h]).map(([k,v])=>[k==="pressure"?"融資融券":"趨勢基準",v.trades,pct(v.win),fmt(v.sharpe,3),fmt(v.sortino,3),fmt(v.calmar,3),fmt(v.pf,3),pct(v.mdd),pct(v.ev),pct(v.alpha)])]);
    body.append(node("small","融資融券自 "+audit.start+" 起。趨勢基準使用各股可用歷史，兩者樣本分開統計，均未通過交易門檻。"));
    if(sym==="5347")body.append(node("p","已核對 2024 年兩次延後收盤及停牌日。10 月 1 日現增除權按不參與認購計算。"));
    body.append(node("h3","先前研究"));
   }
   const labels={earlier:"早期開盤",paired_history:"接續原樣本",extended:"長期訓練",passive:"被動限價"};
   table(body,[["研究方案","筆數","勝率","夏普","Sortino","Calmar","PF","最大回撤","EV","Alpha"],
     ...Object.entries(hist.groups[h]).map(([k,v])=>[labels[k]+(v.unresolved.length?"＊":""),v.trades,pct(v.win),fmt(v.sharpe,3),fmt(v.sortino,3),fmt(v.calmar,3),fmt(v.pf,3),pct(v.mdd),pct(v.ev),pct(v.alpha)])]);
   body.append(node("small","接續原樣本保留 2024 年以後原研究交易。長期訓練依當時已成熟的資料重估。＊代表持有期間的特殊公司行動待核對。"));
   const picker=node("select");picker.setAttribute("aria-label","新聞驗證時點");
   picker.add(new Option("盤後 20:00","evening"));picker.add(new Option("盤前 08:45","preopen"));picker.value=slot;
   const bar=node("div",null,"trial-cap news-picker"),box=node("div");
   bar.append(node("h3","新聞加權效果"),picker);body.append(bar,box);
   function change(){
     slot=picker.value;
     const r=hist.news[slot+h];
     box.replaceChildren(node("p",r.first+" 至 "+r.last+"　"+r.counts[0]+" 個成熟日，"+r.counts[1]+" 個有效新聞日，"+r.counts[2]+" 則獨立事件。以下只比較有訊號的日期。"));
     const extra=audit?.news?.[slot+h];
     if(extra)box.append(node("p","相對強弱加權在 "+extra.days+" 個新聞日的 Brier 差為 "+fmt(extra.delta,6)+"（負值較佳），未通過增量驗證。正式機率維持 CORE。"));
     table(box,[["方法","Brier","Log Loss","Recall"],...r.scores.map((v,i)=>[["原 CORE","截距校準","新聞加權"][i],v[0].toFixed(6),v[1].toFixed(6),pct(r.recall[i])])]);
     box.append(node("p","新聞相較 CORE 的 Brier 差值 "+r.delta.toFixed(6)+"，95% 區間 "+r.ci.map(x=>x.toFixed(6)).join(" 至 ")+"。負值代表改善。"));
     box.append(node("small","使用 CPI、非農及聯準會利率"+(["2330","2303"].includes(sym)?"與本檔 SEC 月營收":"，缺少可驗證的本檔營收發布版本")+"。尚未通過統計驗收，首頁沿用 CORE。"));
   }
   picker.onchange=change;change();
  }
  for(const h of ["3","5"]){
   const b=node("button",h+" 日");b.type="button";b.dataset.term=h;b.onclick=()=>draw(h);group.append(b);
  }
  if(hist.facts?.length){
   const files=node("details");
   files.append(node("summary","查閱 "+sym+" 個股申報 · "+hist.storyCount+" 個獨立事件"));
   files.append(node("p",sym==="2303"?"月營收只在歷史研究測試。申報日按美東日終保守估算，再等下一個採集窗口。":"以下由合作方在 SEC 申報，同一交易的後續披露合併計數。沒有足夠證據評估方向，未用於模型。"));
   for(const v of hist.facts){
    const src=new URL(v.source);
    if(src.origin!=="https://www.sec.gov" || !src.pathname.startsWith("/Archives/edgar/"))continue;
    const link=node("a",(v.followup?"後續披露　":"")+v.fact);
    link.href=src.href;link.target="_blank";link.rel="noopener noreferrer";
    const row=node("div",null,"filing");
    row.append(link,node("small","申報 "+v.filing+"　·　模擬可用 "+stamp(v.observed)));files.append(row);
   }
   panel.append(files);
  }
  draw(new URLSearchParams(location.search).get("hold")==="5"?"5":"3");root.append(panel);
 }
 if(location.hash==="#daily-context")requestAnimationFrame(()=>root.scrollIntoView());
}
