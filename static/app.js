// Overview, directory, invoice desk and review queue all read the same MySQL-backed API.
import {
  $,
  api,
  esc,
  num,
  money,
  pct,
  pounds,
  caseId,
  icon,
  pill,
  btn,
  iconBtn,
  empty,
  loading,
  toast,
  query,
  href,
  reportHref,
  refreshMeta,
  range,
  rangeLabel,
  header,
  pageHead,
  cardTitle,
  kpi,
  pager,
  setUrl,
  fmtDay,
  fmtTime,
  params,
  confirmDelete,
  bindActions,
  errorPage,
  formError,
} from "./ui.js";
import { chart, disposeCharts } from "./charts.js";
import { worklist } from "./triage.js";
import { insightsPage } from "./insights.js";
import { customerForm, reviewForm } from "./forms.js";
import { startReviews, reviewActions } from "./review-workspace.js";

const s = {
  view: params().get("view") || "overview",
  cid: Number(params().get("customer_id")) || null,
  customerPage: 1,
  orderPage: 1,
  search: "",
  sort: "customer_id",
  direction: "asc",
  alert: "Pending",
  customers: null,
  orders: null,
};
let directoryRequest = 0,
  orderRequest = 0;
const customerHref = (id) => href("orders", { customer_id: id });
const caseHref = (id) => href("reviews", { case_id: id });
function caseLink(id, label = "Open review", style = "primary") {
  return `<a class="btn ${style} small" href="${caseHref(id)}">${esc(label)}</a>`;
}
function sendNotice(err) {
  toast(err.message, true);
}

async function loadAttention() {
  const el = $("#attention");
  if (!el) return;
  try {
    const d = await api("/attention");
    if (!$("#attention")) return;
    el.innerHTML = d.items.length
      ? `<ol class="attention-list">${d.items.map((r) => `<li><a class="customer-link" href="${reportHref(r.customer_id)}">#${r.customer_id}</a><span class="attention-meta">${num(r.pairs)} rapid ${r.pairs === 1 ? "pair" : "pairs"} · £${num(Math.round(r.value))} cancelled</span><button type="button" class="btn primary small" data-attention="${r.customer_id}">${icon("plus", 13)}Open review</button></li>`).join("")}</ol><p class="table-note">${num(d.total)} High-priority customers waiting in Triage.</p>`
      : empty("Nothing urgent", "Every High-priority customer already has a review.");
    el.querySelectorAll("[data-attention]").forEach(
      (b) =>
        (b.onclick = () =>
          reviewForm(
            Number(b.dataset.attention),
            (r) => location.assign(href("reviews", { case_id: r.review_id })),
            true,
          )),
    );
  } catch (e) {
    el.innerHTML = formError(e.message);
  }
}
async function loadOverviewData() {
  const data = await api("/overview?" + query(range()));
  const totals = data.totals;
  const queue = data.investigations;
  const invReturnRate = totals.sales ? totals.cancellations / totals.sales : 0;
  const valReturnRate = totals.gross_sales_value ? totals.cancelled_value / totals.gross_sales_value : 0;
  $("#main").innerHTML =
    pageHead("Overview", "Sales activity, returns & cancellations, priority alerts, and active reviews") +
    `
    <section class="kpi-grid" aria-label="Workspace metrics">
      ${kpi("Sale invoices", totals.sales, "cart", pounds(totals.gross_sales_value) + " gross · " + num(totals.sold_units) + " units")}
      ${kpi("Returns & cancellations", totals.cancellations, "undo", num(totals.returned_units) + " units · " + pct(invReturnRate, 1) + " of sales", "pink")}
      <a class="card kpi kpi-link" href="${href("triage")}"><span class="icon-tile">${icon("filter", 25)}</span><div><span class="kpi-label">Returned value</span><strong>${pounds(totals.cancelled_value)}</strong><small>${pct(valReturnRate, 1)} of sales · open Triage ${icon("next", 12)}</small></div></a>${kpi("Open reviews", Number(totals.pending) + Number(totals.investigating), "layers", num(totals.refund_requests_count) + " refund requests · " + pounds(totals.refund_requests_value))}
    </section>
    <section class="card overview-chart">${cardTitle("activity", "Sales vs. returns & cancellations")}
      <div id="monthly"></div></section>
    <div class="overview-split">
    <section class="card attention-card">
      ${cardTitle("warning", "Needs attention", `<a class="btn secondary small" href="${href("triage", {})}">Open Triage ${icon("next", 14)}</a>`)}
      <p class="card-caption caption-top">High-priority customers with a rapid same-quantity return and no review yet.</p>
      <div id="attention">${loading("Ranking customers")}</div>
    </section>
    <section class="card cases-card">
      ${cardTitle("layers", "Review queue", `<a class="btn secondary small" href="${href("reviews")}">All reviews ${icon("next", 14)}</a>`)}
      ${
        queue.length
          ? `<div class="table-wrap"><table><thead><tr><th>Review</th><th>Customer</th><th>Priority</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>${queue.map((r) => `<tr><td class="id">${caseId(r.review_id)}</td><td><a class="customer-link" href="${customerHref(r.customer_id)}">#${r.customer_id}</a></td><td>${pill(r.priority)}</td><td>${pill(r.status)}</td><td>${caseLink(r.review_id, "Open review", "secondary")}</td></tr>`).join("")}</tbody></table></div>`
          : empty("No open reviews", "New investigations will appear here.")
      }
    </section>
    </div>`;
  loadAttention();
  chart("monthly", data.monthly, {
    mode: "mixed",
    title: "Sales and return invoices by " + data.monthly.grain,
  });
}
function searchBox() {
  return `<label class="search">${icon("search", 17)}<input type="search" id="customer-search" aria-label="Find customer by number or country" placeholder="Customer number or country…" value="${esc(s.search)}"></label>`;
}
async function startCustomers() {
  const directory = s.view === "customers";
  const ov = await api("/overview?" + query(range()));
  const t = ov.totals;
  $("#main").innerHTML =
    pageHead(
      directory ? "Customers" : "Customer orders & returns",
      directory
        ? "Find customer profiles, update details, and open their order and return history."
        : "Choose a customer to inspect their purchase orders, returns, and refund requests side by side.",
      directory ? btn("Add customer", "add-customer", "", "primary", "plus") : "",
    ) +
    `<section class="kpi-grid three">${kpi("Customers with activity", t.customers, "users", "Distinct customers in range")}${kpi("Sale invoices", t.sales, "cart", pounds(t.gross_sales_value) + " gross · " + num(t.sold_units) + " units")}${kpi("Returns & cancellations", t.cancellations, "undo", pounds(t.cancelled_value) + " returned · " + pct(t.gross_sales_value ? t.cancelled_value / t.gross_sales_value : 0, 1) + " rate", "pink")}</section>` +
    (directory
      ? `<section class="card">${cardTitle("users", "Customer directory")}<div class="directory-toolbar">${searchBox()}</div><div id="customer-list"></div></section>`
      : `<div class="orders-layout ${s.cid ? "has-selection" : ""}" id="orders-layout"><section class="card">${cardTitle("users", "Find a customer", "")}<div class="aside-filter stack"><div class="btn-group">${btn("New", "add-customer", "", "primary small", "plus")}${btn("Edit", "edit-selected", "", "secondary small", "edit")}${btn("Delete", "delete-selected", "", "secondary small", "trash")}</div>${searchBox()}${btn(rangeLabel(), "invoice-dates", "", "secondary", "calendar")}</div><div id="customer-list"></div></section><div class="stack" id="order-detail">${loading("Loading invoices")}</div></div>`);
  $("#customer-search").oninput = (e) => {
    s.search = e.target.value;
    s.customerPage = 1;
    clearTimeout(startCustomers.timer);
    startCustomers.timer = setTimeout(() => loadCustomers().catch(sendNotice), 160);
  };
  await loadCustomers();
  if (!directory) {
    if (s.cid) await selectCustomer(s.cid);
    else
      $("#order-detail").innerHTML = empty("Select a customer", "Choose a row to open its invoice history.");
  }
}
async function loadCustomers() {
  const token = ++directoryRequest;
  const d = await api(
    "/customers?" +
      query({
        ...range(),
        q: s.search,
        page: s.customerPage,
        size: s.view === "customers" ? 12 : 7,
        sort: s.sort,
        direction: s.direction,
      }),
  );
  if (token !== directoryRequest) return;
  s.customers = d;
  if (d.total && s.customerPage > Math.ceil(d.total / d.size)) {
    s.customerPage = Math.ceil(d.total / d.size);
    return loadCustomers();
  }
  const dir = s.view === "customers";
  const head = (key, label) =>
    `<th><button type="button" class="th-btn" data-action="sort-customers" data-key="${key}" title="Sort by ${label}">${label} ${icon("sort", 12)}</button></th>`;
  $("#customer-list").innerHTML =
    (d.items.length
      ? `<div class="table-wrap"><table class="customer-table"><thead><tr>${head("customer_id", "Customer")}${dir ? "<th>Country</th>" : ""}${head("sales", "Sales")}${head("cancellations", "Returns")}${head("last_activity", "Last activity")}${dir ? "<th>Source</th>" : ""}<th>${dir ? "Actions" : "View"}</th></tr></thead><tbody>
  ${d.items
    .map(
      (
        c,
      ) => `<tr class="${c.customer_id === s.cid ? "selected" : ""}" data-customer="${c.customer_id}"><td><a class="customer-link" href="${customerHref(c.customer_id)}" ${dir ? "" : `data-action="customer" data-id="${c.customer_id}"`}>#${c.customer_id}</a></td>${dir ? `<td>${esc(c.country || "—")}</td>` : ""}<td>${num(c.sales)}</td><td>${num(c.cancellations)}</td><td>${fmtDay(c.last_activity)}</td>
  ${dir ? `<td><span class="tag">${esc(c.origin)}</span></td><td><div class="action-inline"><a class="btn small secondary" href="${customerHref(c.customer_id)}">Open orders</a>${iconBtn("Edit customer", "edit-customer", c.customer_id, "edit")}${Number(c.can_delete) ? iconBtn("Delete unused profile", "delete-customer", c.customer_id, "trash") : ""}</div></td>` : `<td>${iconBtn("View customer " + c.customer_id, "customer", c.customer_id, "eye")}</td>`}</tr>`,
    )
    .join("")}</tbody></table></div>`
      : empty("No matching customers", "Try another customer number or country.")) +
    pager(d, "customer-page");
  if (!dir)
    $("#customer-list").ondblclick = (e) => {
      const row = e.target.closest("tr[data-customer]");
      if (row && Number(row.dataset.customer) === s.cid) closeCustomer();
    };
  if (!dir)
    $("#customer-list")
      .querySelectorAll("tr[data-customer]")
      .forEach(
        (tr) =>
          (tr.onclick = (e) => {
            if (!e.target.closest("button,a")) selectCustomer(Number(tr.dataset.customer)).catch(sendNotice);
          }),
      );
}
function closeCustomer() {
  ++orderRequest;
  s.cid = null;
  s.orders = null;
  $("#orders-layout")?.classList.remove("has-selection");
  setUrl({ customer_id: null });
  header("orders");
  $("#customer-list .selected")?.classList.remove("selected");
  $("#order-detail").innerHTML = empty("Select a customer", "Choose a row to open its invoice history.");
  disposeCharts();
}
async function selectCustomer(cid, keepPage = false) {
  s.cid = Number(cid);
  $("#orders-layout")?.classList.add("has-selection");
  if (!keepPage) s.orderPage = 1;
  setUrl({ customer_id: s.cid });
  header("orders", { customer_id: s.cid });
  $("#customer-list")
    ?.querySelectorAll("tr[data-customer]")
    .forEach((tr) => tr.classList.toggle("selected", Number(tr.dataset.customer) === s.cid));
  const token = ++orderRequest;
  const panel = $("#order-detail");
  panel.innerHTML = loading("Loading order history");
  try {
    const d = await api("/customers/" + s.cid + "/orders?" + query({ ...range(), page: s.orderPage }));
    if (token !== orderRequest) return;
    s.orders = d;
    if (d.total && s.orderPage > Math.ceil(d.total / d.size)) {
      s.orderPage = Math.ceil(d.total / d.size);
      return selectCustomer(s.cid, true);
    }
    const requests = d.refund_requests;
    const refunds = `<article class="card">${cardTitle("file", "Return & refund requests")}
      ${
        requests.length
          ? `<div class="table-wrap"><table><thead><tr><th>Review</th><th>Recorded</th><th>Status</th><th class="num">Requested amount</th></tr></thead><tbody>
        ${requests.map((r) => `<tr><td><a href="${href("reviews", { case_id: r.review_id, scope: r.archived_at ? "archived" : "active" })}">${caseId(r.review_id)}</a></td><td>${fmtDay(r.created_at)}</td><td>${r.archived_at ? "Archived" : esc(r.status)}</td><td class="num">${money(r.amount)}</td></tr>`).join("")}
        </tbody></table></div><p class="card-caption">Refund amounts recorded by analysts across all review dates.</p>`
          : empty(
              "No refund requests recorded",
              "Amounts appear here when an analyst records a request in a review.",
            )
      }
      </article>`;
    const retShare = d.gross_sales_value ? pct(d.cancelled_value / d.gross_sales_value, 1) : "—";
    panel.innerHTML = `<article class="card"><div class="row-head order-head"><div class="heading-group"><span class="icon-tile">${icon("user", 22)}</span><div><h2>Customer #${s.cid} · Orders &amp; returns</h2><div class="status-group"><span class="pill sale">${num(d.sales)} ${Number(d.sales) === 1 ? "sale" : "sales"}</span><span class="pill cancellation">${num(d.cancellations)} ${Number(d.cancellations) === 1 ? "return" : "returns"}</span></div></div></div><div class="btn-group"><a class="btn primary" href="${reportHref(s.cid)}">${icon("report", 15)} View report</a>${iconBtn("Close details", "close-customer", s.cid, "close")}</div></div>
    <p class="card-caption caption-top">${esc(d.customer.country || "Country unrecorded")} · ${esc(d.customer.origin)} profile · <button class="text-btn" data-action="edit-customer" data-id="${s.cid}">Edit customer</button></p>
    <div class="balance-grid compact-balance">
      <div class="balance-cell sale"><span>Gross sales</span><strong>${money(d.gross_sales_value)}</strong><small>${num(d.sold_units)} units sold</small></div>
      <div class="balance-cell return"><span>Returned value</span><strong>${money(d.cancelled_value)}</strong><small>${num(d.returned_units)} units returned</small></div>
      <div class="balance-cell"><span>Net retained</span><strong>${money(d.net_retained)}</strong><small>${retShare} return rate</small></div>
    </div>
    ${
      d.items.length
        ? `<div class="table-wrap"><table class="order-table"><thead><tr><th>Date &amp; time</th><th>Invoice / type</th><th>Product</th><th class="num">Quantity</th><th class="num">Value (£)</th></tr></thead><tbody>
    ${d.items.map((r) => `<tr class="${r.quantity < 0 ? "return-row" : ""}" ><td class="nowrap">${fmtDay(r.occurred_at)}<small>${esc(r.occurred_at.slice(11, 16))}</small></td><td><b>${esc(r.invoice_no)}</b><small>${pill(r.invoice_type === "Cancellation" ? "Return" : "Sale").replace(/class="pill return"/, 'class="pill cancellation"')}</small></td><td class="line-product">${esc(r.product_name)}<small>${esc(r.stock_code)} · ${money(r.unit_price)} each</small></td><td class="num">${r.quantity > 0 ? "+" : ""}${num(r.quantity)}</td><td class="num nowrap ${r.quantity < 0 ? "negative" : ""}">${money(r.line_value)}</td></tr>`).join("")}</tbody></table></div>`
        : empty("No invoice lines in this period", "Choose another date range to inspect recorded activity.")
    }${pager(d, "order-page")}</article>
    <article class="card">${cardTitle("activity", "Customer sales vs. return activity", `<span class="net-retained" title="Sum of signed line values across all pages in the selected period">Net retained <strong>${money(d.net_retained)}</strong></span>`)}<div class="card-caption">Distinct sales and return invoices by ${esc(d.chart.grain)} · Net retained uses all invoice lines in range</div><div id="customer-chart"></div></article>${refunds}`;
    chart("customer-chart", d.chart, { mode: "bar", title: "Customer sales and return invoices" });
  } catch (err) {
    if (token === orderRequest) panel.innerHTML = formError(err.message);
  }
}
async function reloadCustomerPage() {
  await refreshMeta();
  header(s.view, { customer_id: s.cid });
  await startCustomers();
}
function getCustomer(id) {
  return (
    s.customers?.items.find((c) => c.customer_id === id) ||
    (s.orders?.customer.customer_id === id ? s.orders.customer : null)
  );
}
const handlers = {
  "close-customer": closeCustomer,
  "invoice-dates": () => $("#date-filter").click(),
  "delete-selected": () => {
    if (!s.cid) {
      toast("Select a customer first.");
      return;
    }
    if (Number(getCustomer(s.cid)?.can_delete) === 0) {
      toast("Only profiles without invoices, reports or reviews can be deleted.");
      return;
    }
    handlers["delete-customer"]({ dataset: { id: s.cid } });
  },
  "edit-selected": () => {
    const c = getCustomer(s.cid);
    if (c) customerForm(c, reloadCustomerPage);
    else toast("Select a customer first.");
  },
  customer: (b) => selectCustomer(Number(b.dataset.id)),
  "customer-page": (b) => {
    s.customerPage = Number(b.dataset.page);
    return loadCustomers();
  },
  "order-page": (b) => {
    s.orderPage = Number(b.dataset.page);
    return selectCustomer(s.cid, true);
  },
  "sort-customers": (b) => {
    const k = b.dataset.key;
    s.direction = s.sort === k && s.direction === "asc" ? "desc" : "asc";
    s.sort = k;
    s.customerPage = 1;
    return loadCustomers();
  },
  "add-customer": () =>
    customerForm(null, async (c) => {
      s.cid = c.customer_id;
      s.search = String(c.customer_id);
      s.customerPage = 1;
      await reloadCustomerPage();
    }),
  "edit-customer": (b) => customerForm(getCustomer(Number(b.dataset.id)), reloadCustomerPage),
  "delete-customer": (b) => {
    const id = Number(b.dataset.id);
    confirmDelete(
      "Delete unused profile #" + id + "?",
      "This removes this empty customer profile.",
      async () => {
        await api("/customers/" + id, "DELETE");
        if (s.cid === id) s.cid = null;
        await reloadCustomerPage();
        toast("Unused profile deleted.");
      },
    );
  },
  ...reviewActions,
};
async function render() {
  if (s.view === "customers") {
    s.view = "orders";
    setUrl({ view: "orders" });
  }
  if (s.view === "model") {
    s.view = "insights";
    setUrl({ view: "insights" });
  }
  if (!["overview", "orders", "customers", "reviews", "triage", "insights"].includes(s.view))
    s.view = "overview";
  document.title =
    s.view === "reviews"
      ? "Reviews · Reversal Desk"
      : s.view[0].toUpperCase() + s.view.slice(1) + " · Reversal Desk";
  await refreshMeta();
  header(s.view, { customer_id: s.cid, case_id: params().get("case_id") });
  disposeCharts();
  if (s.view === "overview") await loadOverviewData();
  else if (s.view === "triage") await worklist();
  else if (s.view === "insights") await insightsPage();
  else if (s.view === "reviews") await startReviews();
  else await startCustomers();
}
$("#main").addEventListener("click", (e) => {
  if (e.target.closest('a[data-action="customer"]')) e.preventDefault();
});
bindActions($("#main"), handlers);
window.addEventListener("rangechange", () => render().catch(errorPage));
render().catch(errorPage);
