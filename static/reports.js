import { showComparisons } from "./comparison.js";
// Opening a row binds the display to the stored snapshot, including its original evidence.
import {
  $,
  api,
  analysisNotice,
  esc,
  num,
  money,
  pct,
  icon,
  pill,
  btn,
  iconBtn,
  empty,
  toast,
  query,
  href,
  refreshMeta,
  range,
  header,
  pageHead,
  cardTitle,
  setUrl,
  fmtTime,
  params,
  caseId,
  confirmDelete,
  bindActions,
  errorPage,
  formError,
  evidenceBox,
  statuses,
  opts,
  dialog,
  dispositionField,
  syncDisposition,
} from "./ui.js";
import { chart } from "./charts.js";
import { reviewForm, reviewerFields, reviewerData } from "./forms.js";
import { eventList, changeNote } from "./review-workspace.js";

const cid = Number(params().get("customer_id"));
const s = {
  reports: [],
  orders: null,
  selected: Number(params().get("report_id")) || null,
  caseId: Number(params().get("case_id")) || null,
  sort: "saved_at",
  direction: -1,
};
let caseVersion = 0;

function inputMetric(symbol, feature, value, definition, tone = "") {
  return `<div class="input-metric ${tone}"><span>${icon(symbol, 14)}${esc(feature)}</span><strong>${esc(value)}</strong><small>${esc(definition)}</small></div>`;
}

function profileStatus(r, live) {
  const saved = r?.evidence?.behaviour?.values;
  const unitRate = saved ? saved.UnitReturnRate : live?.sold_units ? live.returned_units / live.sold_units : null;
  const invTotal = (live?.sales || 0) + (live?.cancellations || 0);
  const invRate = saved ? saved.CancellationInvoiceRate : invTotal ? live.cancellations / invTotal : null;
  if (unitRate == null && invRate == null) return { label: "Return ratios not recorded", short: "Not recorded", tone: "neutral" };
  const elevated = unitRate >= 0.25 || invRate >= 0.3;
  return elevated
    ? { label: "Higher recorded return share", short: "Higher return share", tone: "high" }
    : { label: "Lower recorded return share", short: "Lower return share", tone: "low" };
}

const METRIC_META = {
  Recency: { label: "Days since last order", fmt: (v) => num(Math.round(v)) + " days" },
  Frequency: { label: "Total invoices", fmt: (v) => num(Math.round(v)) },
  Monetary: { label: "Gross sales value", fmt: (v) => money(v) },
  CancelledValueRate: { label: "Reversed value / purchase value", fmt: (v) => pct(v, 1) },
  UnitReturnRate: { label: "Unit return rate", fmt: (v) => pct(v, 1) },
  CancellationInvoiceRate: { label: "Return invoice share", fmt: (v) => pct(v, 1) },
  RapidPairs: { label: "Rapid return pairs (≤ 60m)", fmt: (v) => num(Math.round(v)) },
};

function behaviourPanel(b) {
  const rows = Object.entries(b.values || {})
    .map(([key, value]) => {
      const m = METRIC_META[key] || { label: key, fmt: (v) => num(v) };
      const customerVal = value == null ? "—" : m.fmt(value);
      const pctl = b.percentiles?.[key] != null ? `${Number(b.percentiles[key]).toFixed(0)}th` : "—";
      const peerVal = b.medians?.[key] != null ? m.fmt(b.medians[key]) : "—";
      return `<tr><th scope="row">${esc(m.label)}</th><td class="num">${esc(customerVal)}</td><td class="num">${esc(pctl)}</td><td class="num">${esc(peerVal)}</td></tr>`;
    })
    .join("");
  return `<div class="detail-section"><h3>Return &amp; purchase benchmarks</h3><p class="field-help">Peer profile median · ${esc(b.name || "Recorded purchase and return activity")}</p><div class="table-wrap"><table class="benchmark-table"><thead><tr><th>Metric</th><th class="num">Customer</th><th class="num">Percentile</th><th class="num">Peer median</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}

function liveBalanceStrip(live, status) {
  if (!live) return "";
  const totalInv = live.sales + live.cancellations;
  const invReturnRate = totalInv ? live.cancellations / totalInv : 0;
  const valReturnRate = live.gross_sales_value ? live.cancelled_value / live.gross_sales_value : 0;
  return `<div class="live-balance">
    <div class="balance-head">
      <div class="balance-title">${icon("activity", 18)}<div><b>Real-time sales &amp; return summary</b><small>Calculated directly from all recorded invoices and return lines</small></div></div>
      <span class="pill ${status.tone}">${esc(status.label)}</span>
    </div>
    <div class="balance-grid">
      <div class="balance-cell sale"><span>Sales</span><strong>${money(live.gross_sales_value)}</strong><small>${num(live.sales)} invoices · ${num(live.sold_units)} units sold</small></div>
      <div class="balance-cell return"><span>Returns &amp; cancellations</span><strong>${money(live.cancelled_value)}</strong><small>${num(live.cancellations)} invoices · ${num(live.returned_units)} units returned</small></div>
      <div class="balance-cell"><span>Net retained value</span><strong>${money(live.net_retained)}</strong><small>${pct(valReturnRate, 1)} value return rate · ${pct(invReturnRate, 1)} invoice share</small></div>
    </div>
  </div>`;
}

function renderSnapshot() {
  const r = s.reports.find((x) => x.report_id === s.selected);
  const isLatest = r && s.reports[0].report_id === r.report_id;
  const live = s.orders?.all_time;
  const status = profileStatus(null, live);
  $("#snapshot").innerHTML =
    cardTitle(
      "activity",
      r ? (isLatest ? "Customer & return analysis" : "Historical analysis snapshot") : "Customer & return analysis",
    ) +
    liveBalanceStrip(live, status) +
    (r
      ? `${analysisNotice(r)}<div class="inputs">
          ${inputMetric("calendar", "Days since activity", num(r.recency_days) + " days", "Elapsed since latest invoice")}
          ${inputMetric("layers", "Total invoices", num(r.frequency), "Sales & return invoices")}
          ${inputMetric("cart", "Gross sales value", money(r.monetary), "Positive purchase lines")}
          ${inputMetric("undo", "Returned units", num(r.return_quantity), "Units on return lines", "return-tone")}
        </div>
        ${r.evidence?.behaviour ? behaviourPanel(r.evidence.behaviour) : ""}
        <div class="snapshot-meta"><span>Analysis recorded ${fmtTime(r.saved_at)} UTC</span><span>Higher share means ≥25% of units returned or ≥30% cancellation invoices; it does not establish intent.</span></div>`
      : empty("No saved analysis yet", "Click Run analysis above to compute and save a full customer & return snapshot."));
  $("#report-evidence").innerHTML =
    cardTitle("file", "Invoice & return evidence") +
    (r ? evidenceBox(r.evidence) : empty("No snapshot selected", "Evidence is captured automatically with each analysis."));
  renderHistory();
}

function renderHistory() {
  const rows = [...s.reports].sort((a, b) => {
    const x = a[s.sort],
      y = b[s.sort];
    return (x > y ? 1 : x < y ? -1 : 0) * s.direction || b.report_id - a.report_id;
  });
  const sort = (name, key) =>
    `<th><button type="button" class="th-btn" data-action="sort" data-key="${key}">${name} ${icon("sort", 12)}</button></th>`;
  const live = s.orders?.all_time;
  $("#history").innerHTML =
    cardTitle("report", "Saved analysis history", `<span class="tag">${num(rows.length)} saved</span>`) +
    (live
      ? `<p class="card-caption caption-top">Current live totals: <b>${num(live.sales)} sales</b> (${money(live.gross_sales_value)}) vs. <b>${num(live.cancellations)} returns</b> (${money(live.cancelled_value)}) · Net retained <b>${money(live.net_retained)}</b>.</p>`
      : "") +
    (rows.length
      ? `<div class="table-wrap"><table><thead><tr>${sort("Recorded · UTC", "saved_at")}${sort("Invoices", "frequency")}<th class="num"><button type="button" class="th-btn" data-action="sort" data-key="monetary">Gross sales ${icon("sort", 12)}</button></th><th class="num"><button type="button" class="th-btn" data-action="sort" data-key="return_quantity">Returned units ${icon("sort", 12)}</button></th><th>Saved return share</th><th>Actions</th></tr></thead><tbody>
    ${rows
      .map((r) => {
        const st = profileStatus(r);
        return `<tr class="${r.report_id === s.selected ? "selected" : ""}">
          <td class="nowrap">${fmtTime(r.saved_at)}<small>Snapshot #${r.report_id}</small></td>
          <td class="num">${num(r.frequency)}</td>
          <td class="num">${money(r.monetary)}</td>
          <td class="num">${num(r.return_quantity)}</td>
          <td>${pill(st.short)}${String(r.model_version || "").startsWith("Hosted unavailable") ? '<small class="fallback-label">Local fallback</small>' : ""}</td>
          <td><div class="report-actions">${btn("View", "snapshot", `data-id="${r.report_id}"`, "secondary small", "eye")}${iconBtn("Delete saved analysis", "delete-report", r.report_id, "trash")}</div></td>
        </tr>`;
      })
      .join("")}
    </tbody></table></div>`
      : empty("No report history"));
}

function loadSavedReportSnapshot(id) {
  s.selected = Number(id);
  setUrl({ report_id: id });
  renderSnapshot();
  window.scrollTo(0, 0);
}

async function runAnalysis(b) {
  b.disabled = true;
  const label = b.innerHTML;
  b.textContent = "Analyzing orders & returns…";
  $("#analysis-error").innerHTML = "";
  try {
    const r = await api("/customers/" + cid + "/analyze", "POST");
    s.selected = r.report_id;
    setUrl({ report_id: r.report_id });
    await loadPage();
    toast("Analysis saved to report history.");
  } catch (err) {
    $("#analysis-error").innerHTML = formError(err.message);
  } finally {
    b.disabled = false;
    b.innerHTML = label;
  }
}

async function loadCase() {
  const box = $("#review-outcome");
  const v = ++caseVersion;
  if (!s.caseId) {
    s.case = null;
    box.innerHTML =
      cardTitle("shield", "Review outcome") +
      empty("No review for this customer", "Open a review to record an analyst decision.") +
      btn("New review", "new-review", "", "primary", "plus");
    $("#report-notes").innerHTML = cardTitle("message", "Analyst notes") + empty("No review notes yet");
    return;
  }
  const r = await api("/reviews/" + s.caseId);
  if (v !== caseVersion) return;
  s.case = r;
  const archived = Boolean(r.archived_at);
  $("#report-notes").innerHTML =
    cardTitle(
      "message",
      "Analyst notes",
      archived ? "" : btn("Add note", "add-note", "", "secondary small", "plus"),
    ) +
    (r.history.some((e) => e.current_note)
      ? eventList(
          r.history.filter((e) => e.current_note),
          archived,
        )
      : empty("No active notes", archived ? "Archived review" : caseId(r.review_id)));
  box.innerHTML =
    cardTitle("shield", "Review outcome") +
    `<div class="field-stack">${s.cases.length > 1 ? `<label>Review<select id="change-review">${s.cases.map((c) => `<option value="${c.review_id}" ${c.review_id === s.caseId ? "selected" : ""}>${caseId(c.review_id)} · ${c.archived_at ? "Archived" : esc(c.status)}</option>`).join("")}</select></label>` : ""}
    <div class="inline"><a class="text-btn" href="${href("reviews", { case_id: r.review_id, scope: archived ? "archived" : "active" })}">Open ${caseId(r.review_id)}</a>${pill(r.priority)}</div>
    ${
      archived
        ? `<p><strong>Archived · ${esc(r.disposition)}</strong></p><p class="subtle">${fmtTime(r.archived_at)} UTC</p>${btn("New review", "new-review", "", "secondary", "plus")}`
        : `${reviewerFields(r)}<label>Analyst status<select id="review-status">${opts(statuses, r.status)}</select></label>${dispositionField(r.disposition, r.status)}
    <div id="outcome-error"></div><div>${btn("Save review", "save-outcome", "", "primary", "save")}</div>`
    }</div>`;
  if (!archived)
    $("#review-status").onchange = (e) =>
      syncDisposition(e.target.value, box.querySelector("[name=disposition]"));
  if ($("#change-review"))
    $("#change-review").onchange = (e) => {
      s.caseId = Number(e.target.value);
      setUrl({ case_id: s.caseId });
      loadCase().catch((err) => toast(err.message, true));
    };
}

async function loadPage() {
  if (!cid) {
    throw new Error("Open reports from a customer’s order history to select a customer.");
  }
  await refreshMeta();
  header("orders", { customer_id: cid, case_id: s.caseId });
  const [data, orders] = await Promise.all([
    api("/customers/" + cid + "/reports"),
    api("/customers/" + cid + "/orders?" + query({ ...range(), size: 1 })),
  ]);
  s.reports = data.items;
  s.orders = orders;
  s.cases = data.cases;
  if (!s.reports.some((r) => r.report_id === s.selected)) s.selected = s.reports[0]?.report_id || null;
  if (!s.cases.some((c) => c.review_id === s.caseId)) s.caseId = s.cases[0]?.review_id || null;
  setUrl({ report_id: s.selected, case_id: s.caseId });
  document.title = "Customer #" + cid + " reports · Reversal Desk";
  $("#main").innerHTML =
    `<div class="crumbs"><a href="${href("orders")}">Orders &amp; returns</a> / <a href="${href("orders", { customer_id: cid })}">Customer #${cid}</a> / Reports</div>` +
    pageHead(
      "Customer #" + cid + " · Reports",
      "Real-time purchase and return performance alongside saved historical analyses.",
      `<a class="btn secondary" href="${href("orders", { customer_id: cid })}">${icon("left", 16)} Back to orders</a>` +
        btn("Run analysis", "analyze", "", "primary", "play"),
    ) +
    `<div id="analysis-error"></div><div class="reports-layout"><div class="stack"><article class="card" id="snapshot"></article><article class="card" id="comparison"></article>
    <article class="card">${cardTitle("activity", "Customer sales & return activity")}<p class="card-caption">Recorded sales and return invoices in the selected date range</p><div id="report-chart"></div></article>
    <article class="card" id="history"></article></div><div class="stack"><article class="card" id="report-evidence"></article><article class="card" id="report-notes"></article><article class="card" id="review-outcome"></article></div></div>`;
  renderSnapshot();
  chart("report-chart", orders.chart, { mode: "bar", title: "Customer sales and return invoices" });
  await Promise.all([loadCase(), showComparisons($("#comparison"), cid)]);
}

const handlers = {
  "edit-note": (b) => changeNote(s.case, b.dataset.id, false, loadCase),
  "remove-note": (b) => changeNote(s.case, b.dataset.id, true, loadCase),
  analyze: runAnalysis,
  snapshot: (b) => loadSavedReportSnapshot(b.dataset.id),
  sort: (b) => {
    s.direction = s.sort === b.dataset.key ? -s.direction : 1;
    s.sort = b.dataset.key;
    renderHistory();
  },
  "delete-report": (b) => {
    const id = Number(b.dataset.id);
    confirmDelete(
      "Delete analysis #" + id + "?",
      "This removes this saved analysis snapshot, its computed metrics, and its captured invoice evidence.",
      async () => {
        await api("/reports/" + id, "DELETE");
        await loadPage();
        toast("Analysis deleted.");
      },
    );
  },
  "new-review": () =>
    reviewForm(cid, async (r) => {
      s.caseId = r.review_id;
      await loadPage();
    }),
  "add-note": () =>
    dialog(
      "Add note to " + caseId(s.caseId),
      reviewerFields(s.case) + '<label>Analyst note<textarea name="note" maxlength="5000" required autofocus></textarea></label>',
      "Save note",
      async (v) => {
        await api("/reviews/" + s.caseId + "/notes", "POST", { note: v.note, ...reviewerData(v) });
        await loadCase();
        toast("Note added.");
      },
    ),
  "save-outcome": async (b) => {
    b.disabled = true;
    try {
      await api("/reviews/" + s.caseId, "PUT", {
        reviewer_name: $("#review-outcome [name=reviewer_name]").value.trim() || null,
        reviewer_role: $("#review-outcome [name=reviewer_role]").value || null,
        status: $("#review-status").value,
        decision: s.case.decision,
        disposition: $("#review-outcome [name=disposition]").value || null,
        note: "",
        expected_update: s.case.updated_at,
      });
      await loadCase();
      toast("Review outcome saved.");
    } catch (err) {
      $("#outcome-error").innerHTML = formError(err.message);
    } finally {
      b.disabled = false;
    }
  },
};
bindActions($("#main"), handlers);
window.addEventListener("rangechange", () => loadPage().catch(errorPage));
loadPage().catch(errorPage);
