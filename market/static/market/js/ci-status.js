(() => {
  "use strict";
  const panel = document.getElementById("ci-status-panel");
  if (!panel) return;
  const message = document.getElementById("ci-status-message");
  const list = document.getElementById("ci-status-runs");
  const labels = Object.freeze({
    success: "通過", failure: "失敗", running: "執行中", queued: "排隊中",
    action_required: "需處理", cancelled: "已取消", skipped: "已略過",
    neutral: "中立", stale: "已失效", unknown: "未知",
  });
  const dateFormat = new Intl.DateTimeFormat("zh-TW", {
    dateStyle: "short", timeStyle: "short", timeZone: "Asia/Taipei",
  });
  const time = (raw) => {
    const date = typeof raw === "string" ? new Date(raw) : null;
    return date && Number.isFinite(date.valueOf()) ? dateFormat.format(date) : "時間不明";
  };
  let timer;
  let pending = false;

  function render(data) {
    const rows = document.createDocumentFragment();
    const runs = Array.isArray(data.runs) ? data.runs.slice(0, 8) : [];
    for (const run of runs) {
      if (!run || !/^[0-9]{1,16}$/.test(run.id)) continue;
      const row = document.createElement("li");
      const link = document.createElement("a");
      link.href = "https://github.com/Sherlock666-999/p6-integration/actions/runs/" + run.id;
      link.textContent = (run.workflow || "工作流程") + " #" + run.id;
      row.append(link, document.createTextNode(
        " · " + (Object.hasOwn(labels, run.state) ? labels[run.state] : labels.unknown) +
        " · " + (run.branch || "分支不明") + " · " + run.sha + " · " + time(run.updated_at)
      ));
      rows.append(row);
    }
    const states = {
      live: (runs.length ? "最近查核：" : "尚無執行紀錄。最近查核：") + time(data.checked_at) + "（台灣時間）",
      stale: "目前無法取得最新結果；下方為 " + time(data.checked_at) + "（台灣時間）的上次紀錄。",
      disabled: "本機自動查核尚未啟用，請從 GitHub Actions 查看。",
      not_configured: "本機尚未設定 GitHub 唯讀憑證，請從 GitHub Actions 查看。",
      loading: "正在讀取測試紀錄。",
      unavailable: "暫時無法取得測試紀錄，請從 GitHub Actions 查看。",
    };
    const next = Object.hasOwn(states, data.state) ? states[data.state] : states.unavailable;
    if (message.textContent !== next) message.textContent = next;
    list.hidden = rows.childNodes.length === 0;
    if (list.textContent !== rows.textContent) list.replaceChildren(rows);
  }

  async function refresh() {
    clearTimeout(timer);
    if (document.hidden || pending) return;
    pending = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 6000);
    try {
      const result = await fetch(panel.dataset.statusUrl, {
        cache: "no-store", credentials: "same-origin", signal: controller.signal,
      });
      if (!result.ok) throw new Error("test status unavailable");
      render(await result.json());
    } catch {
      render({ state: "unavailable" });
    } finally {
      clearTimeout(timeout);
      pending = false;
      if (!document.hidden) timer = setTimeout(refresh, 90000);
    }
  }

  document.addEventListener("visibilitychange", refresh);
  refresh();
})();
