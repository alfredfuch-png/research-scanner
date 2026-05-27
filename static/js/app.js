const STEP_ORDER = ["searching", "curating", "phase1_done", "analyzing", "done"];

let selectedModel = "deepseek-direct";
let pollTimer = null;
let currentHistoryReportId = null;

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    let msg = err.detail || res.statusText || "请求失败";
    if (Array.isArray(msg)) {
      msg = msg.map((d) => d.msg || JSON.stringify(d)).join("; ");
    }
    throw new Error(typeof msg === "string" ? msg : "请求失败");
  }
  return res.json();
}

function parseList(text) {
  return text
    .split(/[,，\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString("zh-CN");
  } catch {
    return iso;
  }
}

async function loadModels() {
  const { models, default: defaultId } = await api("/api/models");
  const bar = document.getElementById("model-bar");
  bar.innerHTML = "";
  selectedModel = defaultId;

  models.forEach((m) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "model-chip" + (m.id === defaultId ? " selected" : "");
    btn.textContent = m.label;
    btn.dataset.id = m.id;
    btn.addEventListener("click", () => {
      selectedModel = m.id;
      bar.querySelectorAll(".model-chip").forEach((c) => {
        c.classList.toggle("selected", c.dataset.id === m.id);
      });
    });
    bar.appendChild(btn);
  });
}

function setStepActive(currentStep) {
  const idx = STEP_ORDER.indexOf(currentStep);
  document.querySelectorAll(".step").forEach((el) => {
    const step = el.dataset.step;
    const stepIdx = STEP_ORDER.indexOf(step);
    el.classList.remove("active", "done");
    if (stepIdx < idx) el.classList.add("done");
    else if (stepIdx === idx) el.classList.add("active");
  });
}

function articleCopyText(art) {
  return [
    art.title,
    art.url,
    `分类: ${art.category}`,
    art.summary,
    art.source_keyword ? `关键词: ${art.source_keyword}` : "",
    art.language ? `语言: ${art.language}` : "",
  ]
    .filter(Boolean)
    .join("\n");
}

function analysisCopyText(item) {
  return [
    `重要程度: ${item.importance}`,
    item.analysis,
    `解释: ${item.explanation}`,
    item.related_article_ids?.length
      ? `关联文章: ${item.related_article_ids.join(", ")}`
      : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function bindCopy(btn, text) {
  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "已复制";
      btn.classList.add("copied");
      setTimeout(() => {
        btn.textContent = "复制";
        btn.classList.remove("copied");
      }, 1600);
    } catch {
      btn.textContent = "复制失败";
    }
  });
}

function renderArticles(container, articles) {
  const tpl = document.getElementById("tpl-article");
  container.innerHTML = "";

  articles.forEach((art) => {
    const node = tpl.content.cloneNode(true);
    const root = node.querySelector(".article-item");
    const cat = node.querySelector(".category");
    cat.textContent = art.category || "Others";
    cat.classList.add(art.category === "Relevant" ? "Relevant" : "Others");

    node.querySelector(".title").textContent = art.title || "（无标题）";
    const link = node.querySelector(".url");
    link.href = art.url || "#";
    link.textContent = art.url || "";
    node.querySelector(".summary").textContent = art.summary || "";

    const meta = [];
    if (art.source_keyword) meta.push(`关键词: ${art.source_keyword}`);
    if (art.language) meta.push(`语言: ${art.language}`);
    node.querySelector(".meta").textContent = meta.join(" · ");

    bindCopy(node.querySelector(".btn-copy"), articleCopyText(art));
    container.appendChild(node);
  });
}

function renderAnalyses(container, analyses) {
  const tpl = document.getElementById("tpl-analysis");
  container.innerHTML = "";

  analyses.forEach((item) => {
    const node = tpl.content.cloneNode(true);
    const imp = node.querySelector(".importance");
    imp.textContent = item.importance || "中";
    imp.classList.add(item.importance || "中");

    node.querySelector(".analysis-text").textContent = item.analysis || "";
    node.querySelector(".explanation span").textContent = item.explanation || "";

    bindCopy(node.querySelector(".btn-copy"), analysisCopyText(item));
    container.appendChild(node);
  });
}

function showReport(report) {
  const articles = report.phase1?.articles || [];
  const analyses = report.phase2?.analyses || [];

  document.getElementById("results").classList.remove("hidden");
  document.getElementById("article-count").textContent = `${articles.length} 条`;
  document.getElementById("analysis-count").textContent = `${analyses.length} 条`;

  const articlesEl = document.getElementById("articles-list");
  const analysesEl = document.getElementById("analyses-list");

  if (!articles.length) {
    const raw = report.meta?.raw_result_count;
    articlesEl.innerHTML = `<p class="empty">未筛选出文章${raw != null ? `（原始搜索 ${raw} 条）` : ""}。请重新扫描。</p>`;
  } else {
    renderArticles(articlesEl, articles);
  }

  if (!analyses.length) {
    analysesEl.innerHTML = '<p class="empty">暂无深入分析。</p>';
  } else {
    renderAnalyses(analysesEl, analyses);
  }
}

function showPhase1Only(phase1) {
  const articles = phase1?.articles || [];
  if (!articles.length) return;

  document.getElementById("results").classList.remove("hidden");
  document.getElementById("article-count").textContent = `${articles.length} 条（分析进行中）`;
  renderArticles(document.getElementById("articles-list"), articles);
  document.getElementById("analyses-list").innerHTML =
    '<p class="empty">深度分析生成中…</p>';
  document.getElementById("analysis-count").textContent = "—";
}

function clearError() {
  document.querySelectorAll(".error-banner").forEach((el) => el.remove());
}

function showError(msg) {
  clearError();
  const el = document.createElement("div");
  el.className = "error-banner";
  el.textContent = msg;
  document.getElementById("panel-scan").prepend(el);
}

async function pollJob(jobId) {
  const data = await api(`/api/scan/${jobId}`);
  setStepActive(data.step === "error" ? "searching" : data.step);
  document.getElementById("progress-message").textContent = data.message || "";

  if (data.phase1 && data.step === "analyzing") {
    showPhase1Only(data.phase1);
  }

  if (data.status === "completed" && data.report) {
    clearInterval(pollTimer);
    pollTimer = null;
    setStepActive("done");
    showReport(data.report);
    document.getElementById("btn-start").disabled = false;
    loadHistory();
    return;
  }

  if (data.status === "failed") {
    clearInterval(pollTimer);
    pollTimer = null;
    showError(data.message || "扫描失败");
    document.getElementById("btn-start").disabled = false;
  }
}

async function startScan() {
  clearError();
  const extra = parseList(document.getElementById("extra-keywords").value);
  const competitors = parseList(document.getElementById("competitors").value);

  document.getElementById("btn-start").disabled = true;
  document.getElementById("progress").classList.remove("hidden");
  document.getElementById("results").classList.add("hidden");
  setStepActive("searching");
  document.getElementById("progress-message").textContent = "正在启动…";

  try {
    const { job_id } = await api("/api/scan/start", {
      method: "POST",
      body: JSON.stringify({
        model: selectedModel,
        extra_keywords: extra,
        competitors,
      }),
    });

    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(() => pollJob(job_id), 1500);
    await pollJob(job_id);
  } catch (e) {
    showError(e.message);
    document.getElementById("btn-start").disabled = false;
  }
}

async function loadHistory() {
  const { reports } = await api("/api/reports");
  const list = document.getElementById("history-list");

  if (!reports.length) {
    list.innerHTML = '<p class="empty">暂无历史报告，完成一次扫描后会自动保存。</p>';
    return;
  }

  list.innerHTML = "";
  reports.forEach((r) => {
    const item = document.createElement("div");
    item.className = "history-item";
    item.innerHTML = `
      <div class="history-item-body">
        <div class="date">${formatDate(r.created_at)}</div>
        <div class="stats">${r.article_count} 篇文章 · ${r.analysis_count} 条分析 · ${r.model}</div>
      </div>
      <div class="history-item-actions">
        <button type="button" class="btn-delete" data-id="${r.id}" title="删除报告">删除</button>
        <span class="history-arrow">→</span>
      </div>
    `;
    item.querySelector(".history-item-body").addEventListener("click", () =>
      openHistoryReport(r.id)
    );
    item.querySelector(".history-arrow").addEventListener("click", () =>
      openHistoryReport(r.id)
    );
    item.querySelector(".btn-delete").addEventListener("click", (e) => {
      e.stopPropagation();
      deleteHistoryReport(r.id);
    });
    list.appendChild(item);
  });
}

async function deleteHistoryReport(id) {
  if (!confirm("确定删除这条历史报告？此操作不可恢复。")) return;

  try {
    await api(`/api/reports/${id}`, { method: "DELETE" });
    const detail = document.getElementById("history-detail");
    if (!detail.classList.contains("hidden")) {
      detail.classList.add("hidden");
      document.querySelector("#panel-history .card").classList.remove("hidden");
    }
    await loadHistory();
  } catch (e) {
    alert(e.message || "删除失败");
  }
}

async function openHistoryReport(id) {
  currentHistoryReportId = id;
  const report = await api(`/api/reports/${id}`);
  document.getElementById("history-list").parentElement.classList.add("hidden");
  const detail = document.getElementById("history-detail");
  detail.classList.remove("hidden");
  document.getElementById("history-title").textContent =
    `报告 · ${formatDate(report.created_at)}`;

  renderArticles(document.getElementById("history-articles"), report.phase1?.articles || []);
  renderAnalyses(document.getElementById("history-analyses"), report.phase2?.analyses || []);
}

function downloadReportExport(format) {
  if (!currentHistoryReportId) return;
  window.location.href = `/api/reports/${currentHistoryReportId}/export/${format}`;
}

function setupTabs() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`panel-${tab.dataset.tab}`).classList.add("active");
      if (tab.dataset.tab === "history") loadHistory();
    });
  });
}

document.getElementById("btn-start").addEventListener("click", startScan);

document.getElementById("btn-back-history").addEventListener("click", () => {
  currentHistoryReportId = null;
  document.getElementById("history-detail").classList.add("hidden");
  document.querySelector("#panel-history .card").classList.remove("hidden");
  loadHistory();
});

document.getElementById("btn-export-md")?.addEventListener("click", () =>
  downloadReportExport("markdown")
);
document.getElementById("btn-export-pdf")?.addEventListener("click", () =>
  downloadReportExport("pdf")
);

async function loadAutoScanStatus() {
  const grid = document.getElementById("auto-scan-status");
  const badge = document.getElementById("auto-scan-badge");
  if (!grid) return;
  try {
    const s = await api("/api/auto-scan/status");
    const enabled = s.enabled ? "已开启" : "已关闭";
    const last = s.last_success_at ? formatDate(s.last_success_at) : "尚无";
    const next = s.next_due_at ? formatDate(s.next_due_at) : "等待首次 11:00 检查";
    const email = s.email_to || "未配置";
    const mailOk = s.email_configured ? "已配置" : "未配置 SMTP";
    const statusLabel = s.last_status_label || "尚无";

    badge.textContent = statusLabel;
    badge.className = "auto-scan-badge";
    if (s.last_status === "success") badge.classList.add("ok");
    else if (s.last_status === "failed") badge.classList.add("err");
    else if (s.running || s.is_overdue) badge.classList.add("warn");

    const stats = [
      ["状态", `${enabled} · ${statusLabel}`],
      ["调度", `${s.schedule}（${s.timezone}）`],
      ["提醒邮件", `${email}（${mailOk}）`],
      ["上次成功", last],
      ["下次预计", s.is_overdue ? `${next} · 已逾期，将补跑` : next],
      ["失败重试", `最多 ${s.max_retries ?? 2} 次`],
    ];
    if (s.last_error) stats.push(["最近异常", s.last_error]);

    grid.innerHTML = stats
      .map(
        ([label, value]) =>
          `<div class="auto-scan-stat"><div class="label">${label}</div><div class="value">${value}</div></div>`
      )
      .join("");
  } catch {
    grid.innerHTML = '<p class="empty">自动扫描状态加载失败</p>';
    if (badge) badge.textContent = "异常";
  }
}

function openReportFromQuery() {
  const id = new URLSearchParams(window.location.search).get("report");
  if (!id) return;
  document.querySelector('.tab[data-tab="history"]')?.click();
  openHistoryReport(id);
}

(async function init() {
  setupTabs();
  await loadModels();
  await loadHistory();
  await loadAutoScanStatus();
  openReportFromQuery();
  setInterval(loadAutoScanStatus, 60000);
})();
