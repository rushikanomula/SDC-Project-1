// Shared navigation, dialogs, formatting, and same-origin API access.
export const $ = (selector) => document.querySelector(selector);
export const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
export const num = (n) => Number(n || 0).toLocaleString("en-GB");
export const money = (n) =>
  new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 4 }).format(
    Number(n),
  );
export const caseId = (id) => "RD-" + String(id).padStart(3, "0");
export const statuses = ["Pending", "Investigating", "Closed"];
export const decisions = ["Needs follow-up", "No action", "Escalate"];
export const dispositions = ["Benign mistake", "Product issue", "Abuse escalated"];
export function dispositionField(current, status) {
  return `<label>Closure disposition<select name="disposition" ${status === "Closed" ? "required" : "disabled"}><option value="">Select disposition</option>${opts(dispositions, current)}</select></label>`;
}
export function syncDisposition(status, select) {
  select.disabled = status !== "Closed";
  select.required = !select.disabled;
  if (select.disabled) select.value = "";
}
export const opts = (arr, current) =>
  arr.map((v) => `<option value="${esc(v)}" ${v === current ? "selected" : ""}>${esc(v)}</option>`).join("");
export const params = () => new URLSearchParams(location.search);
export const meta = {};
const rangeKey = "reversal-desk.range.v1";
export const fmtDay = (value) =>
  value
    ? new Intl.DateTimeFormat("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(String(value).slice(0, 10) + "T12:00:00Z"))
    : "—";
export const fmtTime = (value) => (value ? fmtDay(value) + " · " + String(value).slice(11, 16) : "—");
export const pct = (v, d = 1) =>
  v == null || Number.isNaN(Number(v)) ? "—" : (100 * Number(v)).toFixed(d) + "%";
export const pounds = (v) => "£" + num(Math.round(Number(v || 0)));

const paths = {
  cart: '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.8 12h11l3-9H6M8 17h12"/>',
  undo: '<path d="M8 4 3 9l5 5M4 9h10a6 6 0 0 1 0 12h-4"/>',
  bell: '<path d="M4 17h16l-2-3V9a6 6 0 0 0-12 0v5zM10 20a2 2 0 0 0 4 0"/>',
  users:
    '<circle cx="9" cy="8" r="3.2"/><path d="M2 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 3a5 5 0 0 1 5 5"/>',
  user: '<circle cx="12" cy="7" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  left: '<path d="M20 12H4m7-7-7 7 7 7"/>',
  prev: '<path d="m15 6-6 6 6 6"/>',
  next: '<path d="m9 6 6 6-6 6"/>',
  warning:
    '<path d="M10.3 4.1 2.5 18a1.7 1.7 0 0 0 1.5 2.5h16a1.7 1.7 0 0 0 1.5-2.5l-7.8-13.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 3.5v.1"/>',
  layers: '<path d="m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
  report: '<path d="M5 2h9l5 5v15H5zM14 2v6h5m-11 9v-3m4 3v-6m4 6v-4"/>',
  file: '<path d="M5 2h9l5 5v15H5zM14 2v6h5M8 12h8m-8 4h8"/>',
  activity: '<path d="M3 20h18M5 17v-5m5 5V8m5 9V4m5 13v-7"/>',
  line: '<path d="M3 19h18M4 15l5-6 4 3 7-8"/>',
  search: '<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.2"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="2.7"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  network:
    '<circle cx="12" cy="5" r="3"/><circle cx="4" cy="19" r="3"/><circle cx="20" cy="19" r="3"/><path d="m10.5 8-5 8m8-8 5 8"/>',
  edit: '<path d="m3 16 12-12 5 5L8 21H3zM13 6l5 5"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="m5 5 14 14M19 5 5 19"/>',
  save: '<path d="M3 3h14l4 4v14H3zM7 3v6h9V3M7 21v-8h10v8"/>',
  play: '<path d="M6 3.5 21 12 6 20.5z"/>',
  shield: '<path d="m12 2 8 3v6c0 5-4 8.5-8 11-4-2.5-8-6-8-11V5z"/><path d="m8 11 3 3 5-6"/>',
  message: '<path d="M4 3h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H9l-6 5V4z"/>',
  db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v13c0 4 16 4 16 0V5M4 11c0 4 16 4 16 0"/>',
  box: '<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10"/>',
  sort: '<path d="m8 9 4-4 4 4m-8 6 4 4 4-4"/>',
  link: '<path d="m9 15 6-6m-6-2 2-2a5 5 0 0 1 7 7l-2 2m-1 3-2 2a5 5 0 0 1-7-7l2-2"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
  filter: '<path d="M3 5h18l-7 8.5V20l-4-2v-4.5z"/>',
  archive: '<rect x="3" y="3" width="18" height="5" rx="1"/><path d="M5 8v12h14V8m-10 4h6"/>',
};
export function icon(name, size = 18) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || ""}</svg>`;
}
export function pill(v) {
  return `<span class="pill ${esc(String(v).toLowerCase())}">${esc(v)}</span>`;
}
export function btn(label, action, params = "", style = "secondary", symbol = "") {
  return `<button type="button" class="btn ${style}" data-action="${action}" ${params}>${symbol ? icon(symbol, 16) : ""}${esc(label)}</button>`;
}
export function iconBtn(label, action, id, symbol) {
  return `<button type="button" class="icon-btn" title="${esc(label)}" aria-label="${esc(label)}" data-action="${action}" data-id="${Number(id)}">${icon(symbol, 16)}</button>`;
}
export const empty = (title, desc = "") =>
  `<div class="empty"><strong>${esc(title)}</strong>${desc ? `<span>${esc(desc)}</span>` : ""}</div>`;
export const loading = (label) => `<div class="loading" role="status">${esc(label)}…</div>`;
export function formError(msg) {
  return `<div class="inline-error" role="alert">${icon("warning", 17)}<span>${esc(msg)}</span></div>`;
}
export function toast(msg, error = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = error ? "show error" : "show";
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.className = ""), error ? 7500 : 3500);
}
export async function api(path, method = "GET", data) {
  let response;
  const multipart = data instanceof FormData;
  try {
    response = await fetch("/api" + path, {
      method,
      headers: data && !multipart ? { "Content-Type": "application/json" } : {},
      body: multipart ? data : data ? JSON.stringify(data) : undefined,
    });
  } catch {
    throw new Error("The workspace is unreachable. Check the local server and retry.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const d = body.detail;
    throw new Error(
      Array.isArray(d)
        ? d.map((x) => x.loc.slice(1).join(" ") + " — " + x.msg.replace("Value error, ", "")).join(" · ")
        : d || "The request failed. Please retry.",
    );
  }
  return body;
}
export function query(data) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(data)) if (v !== undefined && v !== null && v !== "") p.set(k, v);
  return p.toString();
}
export function href(view, more = {}) {
  return "/index.html?" + query({ view, ...more });
}
export function reportHref(id, more = {}) {
  return "/reports.html?" + query({ customer_id: id, ...more });
}
export async function refreshMeta() {
  Object.assign(meta, await api("/meta"));
}
export function range() {
  try {
    return JSON.parse(sessionStorage.getItem(rangeKey)) || {};
  } catch {
    return {};
  }
}
export function activeDates() {
  const r = range();
  return { start: r.start || meta.first_day, end: r.end || meta.last_day };
}
export const rangeLabel = () => {
  const r = activeDates();
  return fmtDay(r.start) + " – " + fmtDay(r.end);
};

export function header(view, context = {}) {
  const tabs = [
    ["overview", "Overview"],
    ["orders", "Orders"],
    ["reviews", "Reviews"],
    ["triage", "Triage"],
    ["insights", "Insights"],
  ];
  $("#topbar").innerHTML =
    `<div class="top-inner"><div class="brand-row"><a class="brand" href="${href("overview")}"><img src="/static/mark.svg" alt="" width="41" height="41"><span><b>Reversal Desk</b><small>E-commerce trust analyst</small></span></a><button type="button" class="icon-btn" id="nav-toggle" aria-controls="workspace-nav">${icon("layers", 16)}</button></div>
    <nav id="workspace-nav" aria-label="Main navigation">${tabs.map(([id, label]) => `<a class="${id === view ? "active" : ""}" ${id === view ? 'aria-current="page"' : ""} aria-label="${label}" title="${label}" href="${href(id, (id === "orders" || id === "customers") && context.customer_id ? { customer_id: context.customer_id } : id === "reviews" && context.case_id ? { case_id: context.case_id } : {})}">${icon({ overview: "activity", orders: "cart", reviews: "layers", triage: "filter", insights: "line" }[id], 18)}<span>${label}</span></a>`).join("")}</nav>
    <div class="timeline-control"><span>Ledger &amp; date range</span><button type="button" id="date-filter" class="date-btn" title="Filter invoice activity" aria-label="Filter invoice activity">${icon("calendar", 17)}<span>${esc(rangeLabel())}</span>${icon("down", 14)}</button><button type="button" id="import-csv" title="Import CSV" aria-label="Import CSV" class="btn secondary">${icon("plus", 15)}<span>Import CSV</span></button></div></div>`;
  const toggle = $("#nav-toggle");
  const wide = window.matchMedia("(min-width:1001px)");
  function syncMenu() {
    const folded = wide.matches
      ? sessionStorage.getItem("rd.folded") === "yes"
      : document.body.classList.contains("mobile-folded");
    document.body.classList.toggle("sidebar-folded", wide.matches && folded);
    toggle.setAttribute("aria-expanded", String(!folded));
    toggle.title = folded ? "Expand navigation" : "Collapse navigation";
    toggle.setAttribute("aria-label", toggle.title);
  }
  toggle.onclick = () => {
    if (wide.matches)
      sessionStorage.setItem("rd.folded", toggle.getAttribute("aria-expanded") === "true" ? "yes" : "no");
    else document.body.classList.toggle("mobile-folded");
    syncMenu();
  };
  if (header.resizeHandler) window.removeEventListener("resize", header.resizeHandler);
  header.resizeHandler = syncMenu;
  window.addEventListener("resize", syncMenu);
  syncMenu();
  const indicator = document.createElement("span");
  indicator.className = "system-status";
  indicator.setAttribute("role", "status");
  indicator.innerHTML = "<i></i><span>Connecting…</span>";
  document.querySelector(".top-inner").append(indicator);
  const setStatus = (text, state) => {
    indicator.dataset.state = state;
    indicator.title = text;
    indicator.querySelector("span").textContent = text;
  };
  api("/health")
    .then(() => setStatus("Live ledger ready", "ok"))
    .catch(() => setStatus("Database unavailable", "warn"));
  $("#date-filter").onclick = editDates;
  $("#import-csv").onclick = uploadInvoices;
  $("#footer").innerHTML = `<span>${icon("db", 14)} Invoice workspace</span>`;
}
export function pageHead(title, desc, actions = "") {
  return `<div class="page-head"><div><h1>${esc(title)}</h1>${desc ? `<p>${esc(desc)}</p>` : ""}</div>${actions ? `<div class="actions">${actions}</div>` : ""}</div>`;
}
export function cardTitle(symbol, title, extra = "") {
  return `<div class="card-head"><h2>${icon(symbol, 21)}${esc(title)}</h2>${extra}</div>`;
}
export function kpi(label, value, symbol, help, tone = "") {
  return `<div class="card kpi ${tone}"><span class="icon-tile">${icon(symbol, 25)}</span><div><span class="kpi-label">${esc(label)}</span><strong>${num(value)}</strong><small>${esc(help)}</small></div></div>`;
}
export function pager(data, name) {
  const first = data.total ? (data.page - 1) * data.size + 1 : 0;
  return `<div class="pager"><span>${num(first)}–${num(Math.min(data.page * data.size, data.total))} of ${num(data.total)}</span><div><button class="icon-btn" data-action="${name}" data-page="${data.page - 1}" aria-label="Previous page" ${data.page <= 1 ? "disabled" : ""}>${icon("prev", 15)}</button><button class="icon-btn" data-action="${name}" data-page="${data.page + 1}" aria-label="Next page" ${data.page * data.size >= data.total ? "disabled" : ""}>${icon("next", 15)}</button></div></div>`;
}
export function setUrl(changes) {
  const url = new URL(location.href);
  for (const [k, v] of Object.entries(changes)) {
    if (v === null || v === undefined) url.searchParams.delete(k);
    else url.searchParams.set(k, v);
  }
  history.replaceState(null, "", url);
}

export function dialog(title, body, submit, callback, { danger = false, afterOpen } = {}) {
  const el = $("#dialog");
  if (el.open) el.close();
  el.innerHTML = `<form id="dialog-form"><div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button type="button" class="icon-btn dismiss" aria-label="Close dialog">${icon("close")}</button></div>
    <div class="dialog-body">${body}</div><div class="dialog-error"></div><div class="dialog-foot"><button type="button" class="btn secondary dismiss">${submit ? "Cancel" : "Close"}</button>${submit ? `<button type="submit" class="btn ${danger ? "danger" : "primary"}">${esc(submit)}</button>` : ""}</div></form>`;
  el.querySelectorAll(".dismiss").forEach((b) => (b.onclick = () => el.close()));
  const form = el.querySelector("form");
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!submit) return;
    const b = form.querySelector("[type=submit]");
    b.disabled = true;
    try {
      await callback(Object.fromEntries(new FormData(form)), form);
      el.close();
    } catch (err) {
      form.querySelector(".dialog-error").innerHTML = formError(err.message);
    } finally {
      b.disabled = false;
    }
  };
  el.showModal();
  afterOpen?.(form);
}
export function confirmDelete(title, description, callback) {
  dialog(title, `<p class="confirm-copy">${esc(description)}</p>`, "Delete", callback, { danger: true });
}
function uploadInvoices() {
  dialog(
    "Upload invoice data",
    `<div class="fields">
    <label class="upload-drop" id="drop-csv">Drop a CSV here or choose a file
      <input name="file" type="file" accept=".csv,text/csv" required>
    </label>
    <p class="field-help">Upload complete new invoices. The import skips invoice numbers already stored for the same customer and counts rows without a customer ID separately.</p>
    <details><summary>CSV format</summary><p class="field-help">UTF-8 CSV, up to 64 MiB. Use ISO dates or day-first dates with time. Prices are in GBP.</p>
      <code>InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, CustomerID, Country</code></details>
    </div>`,
    "Import invoices",
    async (values, form) => {
      const file = values.file;
      if (!file.size || file.size > 64 * 1024 * 1024)
        throw new Error("Choose a nonempty CSV of at most 64 MiB.");
      const payload = new FormData();
      payload.set("file", file);
      const d = await api("/imports", "POST", payload);
      window.dispatchEvent(new Event("rangechange"));
      setTimeout(
        () =>
          dialog(
            "Import complete",
            `<p>${esc(file.name)}</p><dl class="facts">
        <dt>Added invoices</dt><dd>${num(d.new_invoices)}</dd><dt>Added lines</dt><dd>${num(d.new_lines)}</dd>
        <dt>New customer profiles</dt><dd>${num(d.new_customers)}</dd><dt>Rows on existing invoices</dt><dd>${num(d.existing_lines)}</dd>
        <dt>Rows without a customer ID</dt><dd>${num(d.anonymous)}</dd></dl>`,
            null,
          ),
        0,
      );
    },
    {
      afterOpen: (form) => {
        const drop = form.querySelector("#drop-csv");
        drop.ondragover = (e) => {
          e.preventDefault();
          drop.classList.add("dragging");
        };
        drop.ondragleave = () => drop.classList.remove("dragging");
        drop.ondrop = (e) => {
          e.preventDefault();
          drop.classList.remove("dragging");
          if (e.dataTransfer.files.length === 1) form.elements.file.files = e.dataTransfer.files;
          else toast("Choose one CSV at a time.");
        };
      },
    },
  );
}

function editDates() {
  const r = activeDates();
  dialog(
    "Invoice date range",
    `<p class="field-help">Applies to invoice charts and order lists. Reports use each customer’s complete saved history. The review queue includes all cases.</p><div class="fields two"><label>From<input name="start" type="date" value="${esc(r.start)}" required></label><label>Through<input name="end" type="date" value="${esc(r.end)}" required></label></div><button type="button" class="text-btn" id="all-dates">Use full timeline</button>`,
    "Apply range",
    async (v) => {
      if (v.end < v.start) throw new Error("The end date must be on or after the start date.");
      if (v.start === meta.first_day && v.end === meta.last_day) sessionStorage.removeItem(rangeKey);
      else sessionStorage.setItem(rangeKey, JSON.stringify(v));
      window.dispatchEvent(new Event("rangechange"));
    },
    {
      afterOpen: (form) =>
        (form.querySelector("#all-dates").onclick = () => {
          form.elements.start.value = meta.first_day;
          form.elements.end.value = meta.last_day;
        }),
    },
  );
}
export function evidenceBox(ev) {
  if (!ev) return empty("No saved evidence");
  const rows = [ev.sale, ev.cancellation].filter(Boolean);
  return `<div class="evidence-list">${rows.map((r) => `<div class="evidence-row"><div><span class="pill ${r.invoice_type === "Sale" ? "sale" : "cancellation"}">${esc(r.invoice_no)}</span><small>${fmtTime(r.occurred_at)}</small></div><strong>${esc(r.product_name)}</strong><span class="subtle">${esc(r.stock_code)} · ${Number(r.quantity) > 0 ? "+" : ""}${num(r.quantity)} units · ${money(r.unit_price)} each</span></div>`).join("") || empty("No invoice evidence", "This case was opened without a saved transaction.")}</div>${ev.minutes != null ? `<div class="match-note">${icon("clock", 15)} ${num(ev.minutes)} minutes apart <span>· Possible match, verify before a decision.</span></div>` : ""}`;
}
export function errorPage(err) {
  $("#main").innerHTML =
    pageHead("Workspace unavailable", "") +
    formError(err.message) +
    `<button class="btn secondary retry" onclick="location.reload()">Retry</button>`;
}
export function bindActions(root, handlers) {
  root.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-action]");
    if (!b || b.disabled || !root.contains(b)) return;
    const fn = handlers[b.dataset.action];
    if (fn) {
      try {
        await fn(b);
      } catch (err) {
        toast(err.message, true);
      }
    }
  });
}


export function analysisNotice(record) {
  const versions = [record?.model_version, record?.before?.version, record?.after?.version];
  if (!versions.some(value => String(value || "").startsWith("Hosted unavailable"))) return "";
  return `<div class="analysis-notice" role="status">${icon("warning", 18)}<div><strong>Local analysis used</strong><p>The hosted analysis service was unavailable. This saved result was calculated locally using the bundled files.</p></div></div>`;
}
