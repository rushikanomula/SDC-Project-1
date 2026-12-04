import {
  $,
  api,
  params,
  query,
  esc,
  num,
  money,
  pct,
  caseId,
  icon,
  btn,
  pill,
  empty,
  loading,
  toast,
  href,
  reportHref,
  pageHead,
  cardTitle,
  statuses,
  decisions,
  opts,
  fmtTime,
  pager,
  setUrl,
  confirmDelete,
  evidenceBox,
  formError,
  dialog,
  iconBtn,
  dispositionField,
  syncDisposition,
} from "./ui.js";
import { reviewForm, reviewerFields, reviewerData } from "./forms.js";

const state = {
  q: "",
  scope: params().get("scope") === "archived" ? "archived" : "active",
  sort: "priority",
  status: params().get("status") || "",
  priority: "",
  id: Number(params().get("case_id")) || null,
  page: 1,
};
let queueVersion = 0,
  caseVersion = 0,
  timer;
function age(seconds) {
  const minutes = Math.floor(seconds / 60),
    hours = Math.floor(minutes / 60),
    days = Math.floor(hours / 24);
  if (days) return days + "d " + (hours % 24) + "h";
  if (hours) return hours + "h " + (minutes % 60) + "m";
  return minutes < 1 ? "<1m" : minutes + "m";
}
function refreshAges() {
  document.querySelectorAll("[data-age]").forEach((el) => {
    const delta = el.dataset.open === "true" ? (Date.now() - Number(el.dataset.read)) / 1000 : 0;
    el.textContent = age(Number(el.dataset.age) + Math.max(0, delta));
  });
}
export function eventList(history, readOnly = false) {
  return history.length
    ? `<ol class="history-list">${history
        .map(
          (
            e,
          ) => `<li><div class="row-head"><span><strong>${esc(e.event_type)}</strong> · ${esc(e.status)}${e.disposition ? " · " + esc(e.disposition) : ""}${e.decision ? " · " + esc(e.decision) : ""}</span>
    ${e.current_note && !readOnly ? `<div class="action-inline">${iconBtn("Edit analyst note", "edit-note", e.event_id, "edit")}${iconBtn("Remove analyst note", "remove-note", e.event_id, "trash")}</div>` : ""}</div>
    ${e.current_note ? `<p>${esc(e.current_note)}</p>` : e.note ? '<p class="subtle">Note removed</p>' : ""}<small class="note-meta">${fmtTime(e.recorded_at)} UTC · ${esc(e.reviewer_name || e.actor || "Not recorded")}${e.reviewer_role ? " · " + esc(e.reviewer_role) + " (recorded)" : ""}</small>
    ${e.revisions?.length ? `<details class="chart-data"><summary>Note history (${e.revisions.length + 1})</summary><p>${esc(e.note)} <small>· Original</small></p>${e.revisions.map((x) => `<p>${esc(x.note || "Note removed")} <small>· ${esc(x.change_type)} · ${fmtTime(x.changed_at)} UTC</small></p>`).join("")}</details>` : ""}</li>`,
        )
        .join("")}</ol>`
    : empty("No review history yet");
}
export function changeNote(record, eid, remove, onSaved) {
  const e = record.history.find((x) => x.event_id === Number(eid));
  if (!e?.current_note) return;
  const last = e.revisions.at(-1)?.revision_id || 0;
  const path = "/reviews/" + record.review_id + "/notes/" + e.event_id + "?expected_revision=" + last;
  if (remove)
    confirmDelete(
      "Remove this analyst note?",
      "The review history will retain the original text and record when it was removed.",
      async () => {
        await api(path, "DELETE");
        await onSaved();
        toast("Note removed from the active notes.");
      },
    );
  else
    dialog(
      "Edit analyst note",
      `<label>Note<textarea name="note" maxlength="5000" required>${esc(e.current_note)}</textarea></label>`,
      "Save correction",
      async (v) => {
        await api(path, "PUT", { note: v.note });
        await onSaved();
        toast("Note correction saved.");
      },
    );
}
export async function startReviews() {
  if (state.id && params().has("review_id")) {
    const target = await api("/reviews/" + state.id).catch(() => null);
    if (target) state.scope = target.archived_at ? "archived" : "active";
  }
  $("#main").innerHTML =
    pageHead("Reviews", "Investigate reviews, record decisions, and keep a dated history.") +
    `<div class="reviews-layout"><div class="stack"><section><div class="toolbar">
  ${btn("New review", "new-review", "", "primary", "plus")}<label class="search">${icon("search", 16)}<input id="review-search" type="search" aria-label="Search review, customer or invoice" placeholder="Review, customer, or invoice…" value="${esc(state.q)}"></label>
  <select id="status-filter" aria-label="Filter by status"><option value="">All statuses</option>${opts(statuses, state.status)}</select>
  <select id="priority-filter" aria-label="Filter by review priority"><option value="">All priorities</option>${opts(["High", "Medium", "Low"], state.priority)}</select></div><div id="review-counts" class="counter-grid"></div></section>
  <section class="card"><div id="queue">${loading("Loading reviews")}</div></section></div><section class="card inspector" id="inspector">${loading("Loading review")}</section></div>`;
  $("#review-search").oninput = (e) => {
    state.q = e.target.value;
    clearTimeout(timer);
    timer = setTimeout(() => refilter().catch((err) => toast(err.message, true)), 160);
  };
  $("#status-filter").onchange = (e) => {
    state.status = e.target.value;
    refilter().catch((err) => toast(err.message, true));
  };
  $("#priority-filter").onchange = (e) => {
    state.priority = e.target.value;
    refilter().catch((err) => toast(err.message, true));
  };
  clearInterval(startReviews.ageTimer);
  startReviews.ageTimer = setInterval(refreshAges, 15000);
  await loadQueue();
  if (params().get("new") === "1") reviewForm(Number(params().get("customer_id")) || null, afterCreate);
}
function refilter() {
  state.page = 1;
  state.id = null;
  setUrl({ case_id: null, status: state.status || null, scope: state.scope });
  return loadQueue();
}
async function loadQueue() {
  const v = ++queueVersion,
    d = await api(
      "/reviews?" +
        query({
          q: state.q,
          status: state.status,
          priority: state.priority,
          scope: state.scope,
          sort: state.sort,
          page: state.page,
        }),
    );
  if (v !== queueVersion) return;
  if (d.total && state.page > Math.ceil(d.total / d.size)) {
    state.page = Math.ceil(d.total / d.size);
    return loadQueue();
  }
  $("#review-counts").innerHTML = statuses
    .map(
      (x, i) =>
        `<div class="counter">${icon(["warning", "search", "check"][i], 17)} ${num(d.counters[x])} ${x.toLowerCase()}</div>`,
    )
    .join("");
  const scopeTabs = `<div class="segmented scope-tabs" aria-label="Review visibility">${["active", "archived"].map((k) => `<button type="button" data-action="scope" data-value="${k}" aria-pressed="${state.scope === k}" class="${state.scope === k ? "active" : ""}">${k === "active" ? "Active" : "Archived"}</button>`).join("")}</div>`;
  const exportHref = "/api/reviews/export.csv?" + query({q: state.q, status: state.status, priority: state.priority, scope: state.scope, sort: state.sort});
  const queueTools = `<div class="actions">${scopeTabs}<a class="btn secondary small" href="${esc(exportHref)}" download>Export CSV</a></div>`;

  $("#queue").innerHTML =
    cardTitle("layers", state.scope === "active" ? "Review queue" : "Review archive", queueTools) +
    (d.items.length
      ? `<div class="table-wrap"><table><thead><tr><th>Review ID</th><th>Customer</th><th>Priority</th><th>Status</th><th>Last updated · UTC</th><th><button class="th-btn" data-action="age-sort" title="Sort by time spent open">SLA age ${icon("sort", 12)}</button></th><th>Action</th></tr></thead><tbody>
    ${d.items.map((r) => `<tr data-case="${r.review_id}" class="${state.id === r.review_id ? "selected" : ""}"><td class="id">${caseId(r.review_id)}${r.origin === "Starter review" ? "<small>Starter review</small>" : ""}</td><td><a class="customer-link" href="${href("orders", { customer_id: r.customer_id })}">#${r.customer_id}</a></td><td>${pill(r.priority)}</td><td>${pill(r.status)}</td><td>${fmtTime(r.updated_at)}</td><td class="sla" data-age="${Number(r.sla_seconds)}" data-open="${Boolean(r.open_since)}" data-read="${Date.now()}">${esc(age(r.sla_seconds))}</td><td>${btn("View", "select-case", `data-id="${r.review_id}"`, "secondary small", "eye")}</td></tr>`).join("")}</tbody></table></div><p class="table-note">SLA age counts time spent open. The clock pauses at closure.</p>`
      : empty(
          state.scope === "archived" ? "No archived reviews match" : "No active reviews match",
          "Change the filters to see other reviews.",
        )) +
    pager(d, "case-page");
  $("#queue")
    .querySelectorAll("tr[data-case]")
    .forEach(
      (tr) =>
        (tr.onclick = (e) => {
          if (!e.target.closest("button,a"))
            selectReviewCase(Number(tr.dataset.case)).catch((err) => toast(err.message, true));
        }),
    );
  const targeted = params().get("case_id");
  const id =
    state.id && d.items.some((r) => r.review_id === state.id)
      ? state.id
      : targeted && state.id === Number(targeted)
        ? state.id
        : d.items[0]?.review_id || null;
  if (id) await selectReviewCase(id);
  else {
    state.id = null;
    state.record = null;
    setUrl({ case_id: null });
    ++caseVersion;
    $("#inspector").innerHTML = empty(
      "Select a review",
      "Its evidence, notes and decision will appear here.",
    );
  }
}
async function selectReviewCase(id) {
  const v = ++caseVersion;
  state.id = Number(id);
  setUrl({ case_id: id });
  $("#queue")
    .querySelectorAll("tr[data-case]")
    .forEach((tr) => tr.classList.toggle("selected", Number(tr.dataset.case) === state.id));
  const inspector = $("#inspector");
  inspector.innerHTML = loading("Loading review");
  try {
    const r = await api("/reviews/" + id);
    if (v !== caseVersion) return;
    state.record = r;
    const info = r.return_details || {};
    const returnSummary = Object.keys(info).length
      ? `<div class="detail-section"><h3>Analyst-entered review details</h3><dl class="review-facts">
      ${[
        ["Order ID", info.order_id],
        ["Product", info.product],
        ["Purchase date", info.purchase_date],
        ["Reported return date", info.return_date],
        ["Refund requested", info.refund_amount == null ? null : "£" + Number(info.refund_amount).toFixed(2)],
        ["Return reason", info.return_reason],
        ["Product condition", info.product_condition],
        ["Shipping information", info.shipping_information],
      ]
        .filter(([, value]) => value != null && value !== "")
        .map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`)
        .join("")}</dl></div>`
      : "";
    const ls = r.ledger_summary;
    const returnRate = ls?.gross_sales_value ? pct(ls.returned_value / ls.gross_sales_value, 1) : "—";
    const evidence = `<div class="inspector-evidence"><div><h3>Invoice &amp; return evidence</h3>${evidenceBox(r.evidence)}<a class="text-btn" href="${reportHref(r.customer_id, { case_id: id })}">${icon("report", 15)} View customer report</a></div>
      <div class="stack"><div class="context-card"><h3>${icon("activity", 17)}Sales &amp; return summary</h3>${ls ? `<div class="context-split"><div><small>Sales</small><strong>${money(ls.gross_sales_value)}</strong><span>${num(ls.sales_invoices)} inv · ${num(ls.sold_units)} units</span></div><div><small>Returns</small><strong>${money(ls.returned_value)}</strong><span>${num(ls.return_invoices)} inv · ${returnRate}</span></div></div>` : "<p>No invoice history.</p>"}</div>
      <div class="context-card"><h3>${icon("shield", 17)}Review priority ${pill(r.priority)}</h3></div></div></div>`;
    inspector.innerHTML =
      cardTitle("file", caseId(id) + " · Customer #" + r.customer_id) +
      returnSummary +
      evidence +
      (r.archived_at
        ? `<div class="detail-section archive-summary">${icon("archive", 18)}<div><strong>Archived · ${esc(r.disposition)}</strong><small>${fmtTime(r.archived_at)} UTC · ${esc(r.origin)}</small></div></div>`
        : `<form id="edit-review" class="detail-section"><div class="fields">${reviewerFields(r)}<div class="fields two"><label>Status<select name="status">${opts(statuses, r.status)}</select></label>${dispositionField(r.disposition, r.status)}</div>
      <label>Analyst note <span class="subtle">(appends to history)</span><textarea name="note" maxlength="5000" placeholder="Record what you checked or what needs follow-up."></textarea></label></div>
      <fieldset class="radio-group"><legend>Review decision</legend>${decisions.map((x) => `<label><input type="radio" name="decision" value="${esc(x)}" ${r.decision === x ? "checked" : ""}>${esc(x)}</label>`).join("")}</fieldset>
      <div id="review-error"></div><div class="actions"><button type="submit" class="btn primary">${icon("save", 16)} Save review</button></div></form>`) +
      `<div class="detail-section"><h3>Activity history</h3>${eventList(r.history, Boolean(r.archived_at))}</div>` +
      (r.archived_at
        ? ""
        : btn(
            "Archive review",
            "archive-review",
            r.status === "Closed" && r.disposition
              ? ""
              : 'disabled title="Save a closed review with a disposition to archive it"',
            "secondary",
            "archive",
          ));
    if (!r.archived_at) {
      const form = $("#edit-review");
      form.elements.status.onchange = () =>
        syncDisposition(form.elements.status.value, form.elements.disposition);
      form.onsubmit = (e) => {
        e.preventDefault();
        saveReviewCase(form, r);
      };
    }
  } catch (err) {
    if (v === caseVersion) inspector.innerHTML = formError(err.message);
  }
}
async function saveReviewCase(form, r) {
  const b = form.querySelector("[type=submit]");
  b.disabled = true;
  try {
    const v = Object.fromEntries(new FormData(form));
    await api("/reviews/" + r.review_id, "PUT", {
      ...v,
      decision: v.decision || null,
      expected_update: r.updated_at,
    });
    if (state.status && state.status !== v.status) {
      state.status = "";
      $("#status-filter").value = "";
      setUrl({ status: null });
    }
    await loadQueue();
    toast("Review saved.");
  } catch (err) {
    $("#review-error").innerHTML = formError(err.message);
  } finally {
    b.disabled = false;
  }
}
async function afterCreate(r) {
  state.status = "";
  state.priority = "";
  state.scope = "active";
  state.q = "";
  state.page = 1;
  state.id = r.review_id;
  setUrl({ case_id: r.review_id, new: null, status: null, scope: "active" });
  await startReviews();
}
export const reviewActions = {
  scope: (b) => {
    state.scope = b.dataset.value;
    state.status = "";
    $("#status-filter").value = "";
    return refilter();
  },
  "age-sort": () => {
    state.sort = state.sort === "oldest" ? "newest" : "oldest";
    return refilter();
  },
  "edit-note": (b) => changeNote(state.record, b.dataset.id, false, loadQueue),
  "remove-note": (b) => changeNote(state.record, b.dataset.id, true, loadQueue),
  "new-review": () =>
    reviewForm(state.record?.customer_id || Number(params().get("customer_id")) || null, afterCreate),
  "select-case": (b) => selectReviewCase(Number(b.dataset.id)),
  "case-page": (b) => {
    state.page = Number(b.dataset.page);
    state.id = null;
    setUrl({ case_id: null });
    return loadQueue();
  },
  "archive-review": () => {
    const r = state.record;
    dialog(
      "Archive " + caseId(r.review_id) + "?",
      "<p>The closed review, invoice evidence, disposition and notes will be available in Archived.</p>" + reviewerFields(r),
      "Archive review",
      async (values) => {
        await api("/reviews/" + r.review_id + "/archive", "POST", { expected_update: r.updated_at, ...reviewerData(values) });
        state.scope = "active";
        state.id = null;
        setUrl({ case_id: null, scope: "active" });
        await loadQueue();
        toast("Review archived. Find it under Archived.");
      },
    );
  },
};
