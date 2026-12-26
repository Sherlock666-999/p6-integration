"use strict";

(() => {
  const root = document.querySelector("#market-assistant");
  if (!root) return;
  const byId = id => document.getElementById(id);
  const panel = byId("assistant-panel");
  const launcher = byId("assistant-launch");
  const input = byId("assistant-question");
  const log = byId("assistant-log");
  const send = byId("assistant-send");
  const examples = [...root.querySelectorAll(".assistant-examples button")];
  const stocks = {
    "2330": ["台積電", "TWSE", /台積|TSMC/i],
    "2303": ["聯電", "TWSE", /聯電|UMC/i],
    "5347": ["世界先進", "TPEX", /世界先進|世界|\bVIS\b/i],
    "6770": ["力積電", "TWSE", /力積電|力積|PSMC/i]
  };
  const price = value => value == null ? "未提供" : Number(value).toLocaleString("zh-TW", {maximumFractionDigits: 2}) + " 元";
  const probability = value => value == null ? "資料不足" : (value * 100).toFixed(2) + "%";
  const reportTime = new Intl.DateTimeFormat("zh-TW", {timeZone:"Asia/Taipei", dateStyle:"short", timeStyle:"short"});
  let busy = false;

  function setOpen(open) {
    panel.hidden = !open;
    launcher.setAttribute("aria-expanded", String(open));
    if (open) byId("assistant-close").focus();
    else launcher.focus();
  }

  function message(content, author) {
    const item = document.createElement("div");
    item.className = "assistant-message" + (author === "user" ? " user" : "");
    item.textContent = content;
    log.append(item);
    log.scrollTop = log.scrollHeight;
    return item;
  }

  function newsAnswerText(summary) {
    const timeNote = "(?:(?:資料|發布|刊登|報導)?(?:時間|日期)|時效(?:與持續性)?)(?:未(?:能|完全|經)?(?:核實|確認|驗證)|(?:仍)?待(?:核實|確認|驗證))";
    return summary.split(/(?<=[。！？])/u)
      .filter(sentence => !new RegExp("^\\s*(?:但|不過)?[，、：]?\\s*" + timeNote + "[。！？]?\\s*$").test(sentence))
      .map(sentence => sentence.replace(new RegExp("[，；、]\\s*(?:但|不過|且)?\\s*" + timeNote + "(?=[。！？]|$)", "g"), ""))
      .join("").trim();
  }

  async function read(path) {
    const response = await fetch(path, {signal: AbortSignal.timeout(8000)});
    if (!response.ok) throw Error("unavailable");
    return response.json();
  }

  async function answer(question) {
    const mentioned = question.match(/\b\d{4}\b/g)?.filter(code => !/^20[0-2]\d$/.test(code)) ?? [];
    const matched = Object.keys(stocks).filter(code => mentioned.includes(code) || stocks[code][2].test(question));
    if (mentioned.some(code => !stocks[code])) return "目前支援台積電 2330、聯電 2303、世界先進 5347、力積電 6770。";
    if (matched.length > 1) return "請一次問一檔股票，我可以分別查出各檔的預測、風險或新聞。";
    const symbol = matched[0] ?? root.dataset.symbol;
    const [name, market] = stocks[symbol];
    const horizon = question.match(/([35三五])\s*(?:日|天)/g);
    const periods = horizon?.length ? [...new Set(horizon.map(value => /[3三]/.test(value) ? 3 : 5))] : [3, 5];
    const formula = /什麼意思|何謂|怎麼算|定義|是什麼|區別|差別/.test(question);

    if (formula && /甜蜜/.test(question)) {
      return "甜蜜價是模型比較不同限價後選出的試算買入價，會依持有 3 日或 5 日而不同。預測開盤價則是對次日開盤的估計。";
    }
    if (formula && /穿價/.test(question)) {
      return "穿價指價格嚴格低於買進限價。模型把符合這個條件視為假設進場，真實成交仍取決於撮合和掛單順位。";
    }
    if (/風險|黑天鵝|急跌/.test(question)) {
      const result = await read("/api/v1/market-stress/" + symbol + "/");
      return name + "（" + symbol + "）未來 20 個交易日急跌風險為「" + result.level + "」。" + result.reason +
        "\n截至 " + result.as_of + "，統計期間共出現 " + result.event_count + " 波急跌。";
    }
    if (/新聞|利多|利空|股市消息|市場情報/.test(question)) {
      const {report} = await read("/api/v1/ai-news/latest/");
      const marketWide = /全球|美股|美國|半導體|市場總覽/.test(question) && matched.length === 0;
      const scope = marketWide ? "市場" : name;
      const stock = report?.stock_analysis?.[symbol];
      const requested = /利多/.test(question) && !/利空/.test(question) ? stock?.positive?.[0]?.text :
        /利空/.test(question) && !/利多/.test(question) ? stock?.negative?.[0]?.text : stock?.sentiment?.reason;
      const summary = newsAnswerText((marketWide ? report?.market_summary?.text : requested) ?? "");
      if (!summary) return "現有報告沒有可回答這題的" + scope + "資訊。";
      const asOf = reportTime.format(new Date(report.generated_at));
      return scope + "｜既有 AI 新聞報告 " + asOf + "\n" + summary;
    }
    if (/股價|收盤|成交價/.test(question) && !/預測|開盤|甜蜜/.test(question)) {
      const quote = await read("/api/v1/quotes/" + symbol + "/?market=" + market);
      if (quote.price == null || !quote.provider_asof) return "目前沒有可用的 " + name + " 行情。";
      return name + (quote.data_mode === "minute" ? "最近成交價 " : "最近收盤價 ") + price(quote.price) +
        "。\n行情時間：" + reportTime.format(new Date(quote.provider_asof)) + " · " + quote.source;
    }
    if (horizon || /開盤|預測|甜蜜|買入價|獲利|機率|勝率/.test(question)) {
      const data = await read("/api/v4/forecasts/" + symbol + "/?market=" + market + "&view=summary");
      const record = data.forecasts?.opening;
      if (!record) return "目前沒有 " + name + " 的開盤預測。";
      const entries = periods.map(h => {
        const result = record.forecast.returns?.[h];
        const sweet = data.decision_review?.[h]?.price;
        return "持有 " + h + " 日｜甜蜜價 " + price(sweet) + "，開盤進場獲利機率 " + probability(result?.win_probability) + "。";
      });
      return name + "（" + symbol + "）預測交易日 " + record.target_session + "，預測開盤 " + price(record.forecast.predicted_open) + "。\n" + entries.join("\n");
    }
    return "我可以查四檔股票的行情、甜蜜價、3／5 日機率、近期新聞與急跌風險。可以試問「聯電為什麼急跌風險偏高？」";
  }

  async function ask(question) {
    question = question.trim();
    if (busy || !question || question.length > 180) return;
    busy = true;
    send.disabled = true;
    message(question, "user");
    const result = message("正在讀取網站資料…");
    try {
      result.textContent = await answer(question);
    } catch {
      result.textContent = "這項資料暫時無法讀取，請稍後再問一次。";
    } finally {
      busy = false;
      send.disabled = false;
      log.scrollTop = log.scrollHeight;
    }
  }

  launcher.onclick = () => setOpen(panel.hidden);
  byId("assistant-close").onclick = () => setOpen(false);
  panel.addEventListener("keydown", event => {
    if (event.key === "Escape") setOpen(false);
  });
  byId("assistant-form").addEventListener("submit", event => {
    event.preventDefault();
    if (busy || !input.value.trim()) return;
    const question = input.value;
    input.value = "";
    ask(question);
  });
  examples.forEach(button => button.addEventListener("click", () => ask(button.textContent)));
})();
