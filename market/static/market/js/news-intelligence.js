(() => {
  const root=document.querySelector("[data-news-intelligence]");
  if (!root) return;
  const filters=Object.fromEntries([...root.querySelectorAll("[data-news-filter]")]
    .map(control=>[control.dataset.newsFilter,control]));
  const eventList=root.querySelector("[data-news-intelligence-events]");
  const resultCount=root.querySelector("[data-news-result-count]");
  const scalar=(key,value)=>{ root.querySelector(key).textContent=value; };
  const sourceNames=new Map();
  const relationLabels={direct:"公司直接",company_news:"個股新聞",supply_chain:"供應鏈",industry:"同產業",macro:"全球經濟",
    insufficient:"關聯待確認",unrelated:"無關"};
  const sourceStatus={new_events:"取得新事件",checked:"已檢查，無新事件",not_modified:"未修改（304）",
    failed:"暫時失敗",permission_blocked:"權限需核對",rights_limited:"使用受限",not_observed:"尚未同步",
    checking:"檢查中",interrupted:"上次檢查中斷"};
  const claims={confirmed:"已發生或確認",reported:"官方發布",outlook:"展望",rumour:"傳聞",
    denied:"已否認",corrected:"更正",retracted:"撤回",negotiating:"進行中",unknown:"未確認"};
  const directions={positive:"正向",negative:"負向",neutral:"中性",unknown:"方向未評分"};
  const filingTypes={issuer_revenue_release:"營收公告",periodic_financial_report:"定期財報",
    results_of_operations:"營運成果公告"};
  function interpretation(event) {
    const facts=event.facts || {};
    if (event.event_impact==="filing_metadata" && facts.form && facts.sec_accepted_at) {
      const category=(facts.categories || []).map(key=>filingTypes[key]).filter(Boolean).join("、") || facts.form;
      const status=facts.amendment ? "已辨識修訂申報" : "已辨識申報";
      const impact=event.relation==="direct" ?
        "目前只取得申報索引，沒有可比對的實績與事前預期。" :
        "已確認供應鏈關係，但這份索引無法證明台積電取得新訂單或訂單減少。";
      return {status,reason:`${facts.issuer} 提交${category}。${impact}`};
    }
    if (event.research_eligible===false) return {status:"僅供閱讀",reason:event.reason};
    if (facts.revenue_thousand_twd!=null) return {status:"已擷取營收",
      reason:`官方申報營收 ${displayNumber.format(facts.revenue_thousand_twd)} 仟元${facts.month_yoy_pct == null ? "" : `，年增率 ${displayNumber.format(facts.month_yoy_pct)}%`}。${event.surprise==null ? "尚無同期間公告前共識可供比對。" : ""}`};
    if (event.event_impact==="macro_release" && facts.metric) return {status:"已擷取總經數據",reason:event.reason};
    if (event.direction_score!=null) return {status:"已判讀",reason:event.reason};
    if (event.source_quality==="official" && event.claim_status==="reported")
      return {status:"已辨識公告",reason:event.financial_facts?.length ? event.reason :
        "已核對公告身分，缺少可判定個股影響的具體證據。"};
    return {status:claims[event.claim_status] || "待核對",reason:event.reason};
  }
  const timeFormat=new Intl.DateTimeFormat("zh-TW",{timeZone:"Asia/Taipei",dateStyle:"short",timeStyle:"short"});
  const dayFormat=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Taipei",year:"numeric",month:"2-digit",day:"2-digit"});
  const date=value=>value && Number.isFinite(Date.parse(value)) ? timeFormat.format(new Date(value)) : "—";
  const direction=score=>score==null ? "unknown" : score===0 ? "neutral" : score>0 ? "positive" : "negative";
  const displayNumber=new Intl.NumberFormat("zh-TW",{maximumFractionDigits:1});
  const node=(tag,text="",className="")=>{
    const element=document.createElement(tag);
    element.textContent=text;
    if (className) element.className=className;
    return element;
  };
  function link(url,title) {
    try {
      const safe=new URL(url);
      if (safe.protocol!=="https:" || safe.username || safe.password) return null;
      const anchor=node("a",title);
      anchor.href=safe.href;
      anchor.rel="noopener noreferrer";
      anchor.target="_blank";
      return anchor;
    } catch { return null; }
  }

  let snapshot=null;
  function renderEvents() {
    const events=snapshot?.events || [];
    const values=Object.fromEntries(Object.entries(filters).map(([key,value])=>[key,value.value]));
    const now=Date.now(), today=dayFormat.format(now);
    const matching=events.filter(event=>{
      const when=Date.parse(event.published_at || event.received_at);
      const isIndustry=["supply_chain","industry"].includes(event.relation);
      return (!values.relation || (values.relation==="industry" ? isIndustry : event.relation===values.relation))
        && (!values.direction || direction(event.direction_score)===values.direction)
        && (!values.source || event.source_key===values.source)
        && (!values.days || (values.days==="1" ? dayFormat.format(when)===today : when>=now-Number(values.days)*86400000));
    });
    resultCount.textContent=snapshot ? `顯示 ${matching.length}／${events.length} 件已載入事件` : "";
    const open=new Set([...eventList.querySelectorAll("details[open]")].map(item=>item.dataset.eventKey));
    const articles=matching.map(event=>{
      const article=node("article","","intelligence-item");
      const eventDirection=direction(event.direction_score);
      const tag=["official_disclosure","material_operations"].includes(event.event_impact) &&
        event.published_at && dayFormat.format(new Date(event.published_at))===today
        ? "今日重大訊息 · " : "";
      const when=event.published_at ? date(event.published_at) : `發布時間未提供；取得 ${date(event.received_at)}`;
      article.append(node("p",`${tag}${sourceNames.get(event.source_key) || event.source_key} · ${when}`,"intelligence-meta"));
      const title=node("h3");
      title.append(link(event.url,event.title) || document.createTextNode(event.title));
      const {status,reason}=interpretation(event);
      article.append(title,node("p",`${relationLabels[event.relation] || "關聯待確認"} · ${status} · ${directions[eventDirection]}`,"intelligence-classification"),
        node("p",reason,"intelligence-reason"));
      const detail=node("details");
      detail.dataset.eventKey=event.source_key+":"+event.event_id;
      detail.open=open.has(detail.dataset.eventKey);
      detail.append(node("summary","取得時間與分析依據"),
        node("p",`取得 ${date(event.received_at)} · 可用 ${date(event.available_at)} · ${event.source_quality==="publisher" ? "媒體發布" : claims[event.claim_status] || "未確認"}`),
        node("p",`${event.event_impact==="filing_metadata" ? "申報身分證據" : "證據"} ${({strong:"強",medium:"中",weak:"弱",insufficient:"不足"})[event.evidence_strength] || "未分級"} · 市場預期差 ${event.surprise ?? "尚無配對"}`));
      if (event.facts?.sec_accepted_at) detail.append(node("p",`SEC 受理 ${date(event.facts.sec_accepted_at)}（台北時間） · 實際對外發布時間未提供`));
      if (event.first_seen_at && event.first_seen_at!==event.received_at) detail.append(node("p",`首次取得 ${date(event.first_seen_at)}`));
      if (event.corrected_at) detail.append(node("p",`更正觀測 ${date(event.corrected_at)}`));
      if (event.evidence_terms?.length) detail.append(node("p",`內文依據：${event.evidence_terms.join("、")}`));
      const original=link(event.url,event.source_key.endsWith("-announcements") ? "官方公告原始資料" : "來源原文");
      if (original) detail.append(original);
      article.append(detail);
      return article;
    });
    eventList.replaceChildren(...(articles.length ? articles : [node("p",snapshot ?
      "這個條件目前沒有已保存的事件。" : "正在讀取本機新聞快取。","status-line")]));
  }

  function renderHealth(data) {
    const sources=data?.sources || [];
    sourceNames.clear();
    for (const source of sources) sourceNames.set(source.feed.key,source.feed.name);
    const active=sources.filter(source=>source.enabled);
    const failed=active.filter(source=>["failed","permission_blocked"].includes(source.status));
    const restricted=sources.filter(source=>!source.enabled || source.status==="permission_blocked");
    const latest=active.map(source=>source.last_success_at).filter(Boolean).sort().at(-1);
    const next=active.filter(source=>source.status!=="permission_blocked").map(source=>source.next_at).filter(Boolean).sort()[0];
    const additions=active.filter(source=>source.latest_run?.finished_at)
      .reduce((total,source)=>total+(source.latest_run?.new_events || 0),0);
    scalar("[data-news-health-summary]",data?.status==="running" ?
      `蒐集程序運作中 · 最近成功 ${date(latest)}` : data?.status==="scheduled_idle" ?
      `目前為排程休息時段 · 最近成功 ${date(latest)}` : data?.status==="stopped" ?
      `蒐集程序離線 · 最近成功 ${date(latest)}` : data?.status==="cache_unavailable" ?
      "新快取暫不可讀" : "等待獨立蒐集");
    scalar("[data-news-health-detail]",`啟用 ${active.length} 個 · 失敗 ${failed.length} 個 · 受限 ${restricted.length} 個 · 最近各來源檢查新增合計 ${additions} 件 · 下次檢查 ${date(next)} · 本股研究事件 ${data?.research_events ?? "—"} 件 · 最近研究觀測 ${date(data?.latest_research_at)}`);
    root.querySelector("[data-news-health-sources]").replaceChildren(...sources.map(source=>{
      const item=node("li");
      item.append(node("strong",source.feed.name),node("p",
        `${sourceStatus[source.status] || "等待同步"}${source.http_status ? ` · HTTP ${source.http_status}` : ""}${source.stale ? " · 資料過期" : ""} · 最近成功 ${date(source.last_success_at)}`),
        node("p",source.restriction ||
          `顯示標題與連結 · ${source.analysis ? "可分析官方內文" : "僅標題索引"} · ${source.research ? "可供研究" : "研究方向未啟用"}`));
      const terms=link(source.feed.terms_url,"使用依據");
      if (terms) item.append(terms);
      if (source.latest_run?.error_code) item.append(node("p",`本次檢查原因 ${source.latest_run.error_code}`));
      return item;
    }));
    const selection=filters.source.value;
    const used=new Set((data?.events || []).map(event=>event.source_key));
    filters.source.replaceChildren(new Option("全部",""),...[...used].map(key=>new Option(sourceNames.get(key)||key,key)));
    if (used.has(selection)) filters.source.value=selection;
  }

  document.addEventListener("core:news-intelligence",event=>{
    snapshot=event.detail;
    scalar("#intelligence-title",[snapshot?.symbol,snapshot?.instrumentName,"新聞情報"].filter(Boolean).join(" "));
    renderHealth(snapshot);
    const latest=(snapshot?.events || []).filter(event=>event.relation==="direct" &&
      Date.parse(event.published_at || event.received_at)>=Date.now()-7*86400000);
    const rated=latest.map(event=>event.direction_score).filter(score=>score!=null);
    const positive=rated.some(score=>score>0), negative=rated.some(score=>score<0);
    const lean=positive&&negative ? "方向分歧" : positive ? "有正向證據" : negative ? "有負向證據" :
      rated.length ? "有中性證據" : "方向待確認";
    const summary=snapshot?.weightSummary;
    scalar("[data-news-sentiment]",summary ? `${summary.label} · ${summary.detail}` :
      snapshot ? `個股近七日 · ${lean} · ${latest.length} 件直接事件` : "等待個股新聞證據");
    renderEvents();
  });
  for (const filter of Object.values(filters)) filter.addEventListener("change",renderEvents);
})();
