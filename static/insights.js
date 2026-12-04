// Insights page: sales vs. returns concentration (products, countries, timing).
// Owns: rendering GET /api/insights for the selected timeline.
// Calls: ui.js helpers; the sidebar date filter re-renders this page via 'rangechange'.
import {
  $,
  api,
  esc,
  num,
  query,
  range,
  pageHead,
  cardTitle,
  icon,
  empty,
  loading,
  formError,
  rangeLabel,
} from "./ui.js";

const pct = (v, d = 1) => (100 * v).toFixed(d) + "%";
const pounds = (v) => "£" + num(Math.round(v));

/** Horizontal bar scaled to the largest value in its column. */
function bar(value, max, label, tone = "") {
  const w = max ? Math.max(2, (100 * value) / max) : 0;
  return `<span class="hbar ${tone}"><span class="hbar-track"><i style="width:${w}%"></i></span><span class="hbar-label">${esc(label)}</span></span>`;
}

function stat(label, value, help, symbol, tone = "") {
  return `<div class="card kpi ${tone}"><span class="icon-tile">${icon(symbol, 24)}</span><div><span class="kpi-label">${esc(label)}</span><strong>${value}</strong><small>${esc(help)}</small></div></div>`;
}

function productTable(products) {
  if (!products.length) return empty("No returned products", "Choose a wider period on the timeline.");
  const max = products[0].cancelled_value;
  return `<div class="table-wrap"><table class="insight-table"><thead><tr><th>#</th><th>Product</th><th class="num">Sold (units / £)</th><th>Returned value</th><th class="num">Units returned</th><th class="num">Return rate</th><th class="num">Customers</th></tr></thead><tbody>${products
    .map((p, i) => {
      const rate = p.sold_units ? p.cancelled_units / p.sold_units : null;
      return `<tr><td class="rank">${i + 1}</td><td class="line-product"><b>${esc(p.product_name)}</b><small>Stock code ${esc(p.stock_code)}</small></td><td class="num nowrap">${num(p.sold_units)}<small>${pounds(p.sales_value || 0)}</small></td><td>${bar(p.cancelled_value, max, pounds(p.cancelled_value), "warm")}</td><td class="num">${num(p.cancelled_units)}</td><td class="num">${rate == null ? '<span class="subtle">no sales</span>' : rate >= 0.5 ? `<span class="flag-text">${pct(rate, 0)}</span>` : pct(rate, 1)}</td><td class="num">${num(p.customers)}</td></tr>`;
    })
    .join("")}</tbody></table></div>`;
}

function countryTable(countries) {
  if (!countries.length)
    return empty("Not enough invoices", "Countries need at least 50 invoices in the period.");
  const max = Math.max(...countries.map((c) => c.cancellations / c.invoices));
  return `<div class="table-wrap"><table class="insight-table country-insight-table"><thead><tr><th>Country</th><th class="num">Sales / Returns</th><th>Return share</th><th class="num">Invoices</th></tr></thead><tbody>${countries
    .map(
      (c) =>
        `<tr><td><b>${esc(c.country)}</b><small>${num(c.customers)} customers</small></td><td class="num nowrap">${num(c.sales ?? c.invoices - c.cancellations)} / ${num(c.cancellations)}</td><td>${bar(c.cancellations / c.invoices, max, pct(c.cancellations / c.invoices), "cool")}</td><td class="num">${num(c.invoices)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}

export function heatmap(h) {
  const all = h.rows.flat(),
    max = Math.max(1, ...all);
  const days = h.days.map((d, i) => [d, h.rows[i]]).filter(([, r]) => r.some(Boolean));
  if (!days.length) return empty("No returns or cancellations in this period");
  const cols = `repeat(${h.hours.length},minmax(0,1fr))`;
  return `<div class="heat" role="table" aria-label="Return and cancellation invoices by weekday and hour">
    <div class="heat-row heat-head" role="row" style="grid-template-columns:44px ${cols}"><span></span>${h.hours.map((x) => `<span role="columnheader">${String(x).padStart(2, "0")}</span>`).join("")}</div>
    ${days.map(([d, r]) => `<div class="heat-row" role="row" style="grid-template-columns:44px ${cols}"><span role="rowheader">${d}</span>${r.map((n, j) => `<span role="cell" class="heat-cell" style="--a:${n ? 0.12 + (0.88 * n) / max : 0}" title="${esc(d)} ${String(h.hours[j]).padStart(2, "0")}:00 · ${num(n)} return invoices"><span class="screen-reader-only">${num(n)} invoices</span></span>`).join("")}</div>`).join("")}
    <div class="heat-scale"><span>Fewer</span><i></i><span>More return invoices</span></div>
  </div>`;
}

export async function insightsPage() {
  const root = $("#main");
  const head = pageHead("Insights", "Sales vs. returns & cancellations breakdown · " + rangeLabel());
  root.innerHTML = head + loading("Analyzing sales and return patterns");
  try {
    const d = await api("/insights?" + query(range()));
    const t = d.totals;
    const valReturnRate = t.gross_sales_value ? t.cancelled_value / t.gross_sales_value : 0;
    root.innerHTML =
      head +
      `
      <section class="kpi-grid" aria-label="Sales and return summary">
        ${stat("Sale invoices", num(t.sales || 0), pounds(t.gross_sales_value || 0) + " gross · " + num(t.sold_units || 0) + " units", "cart")}
        ${stat("Returns & cancellations", num(t.cancellations), pounds(t.cancelled_value) + " returned · " + num(t.returned_units || 0) + " units", "undo", "pink")}
        ${stat("Value return rate", pct(valReturnRate, 1), num(t.customers) + " returning customers · " + num(t.products) + " products", "box")}
        ${stat("Peak return slot", d.peak ? esc(d.peak.day + " " + String(d.peak.hour).padStart(2, "0") + ":00") : "—", d.peak ? num(d.peak.n) + " return invoices" : "No returns", "clock")}
      </section>
      <section class="card">${cardTitle("box", "Product sales & return hotspots", `<span class="tag">Top 10 by returned value</span>`)}
        ${d.products.length ? `<p class="card-caption caption-top">The top product accounts for <b>${pct(d.top_share)}</b> of returned value in this period. Compare the recorded sales and cancellations before investigating possible explanations. Invoice data alone does not establish a cause.</p>` : ""}
        ${productTable(d.products)}
      </section>
      <div class="insight-grid">
        <section class="card">${cardTitle("clock", "When returns & cancellations happen")}${heatmap(d.heatmap)}
          <p class="table-note">Invoice timestamps as recorded (UK time). Darker cells hold more return invoices.</p></section>
        <section class="card">${cardTitle("network", "Countries by return share")}${countryTable(d.countries)}
          <p class="table-note">Sales vs. return invoices per country. Countries with fewer than 50 invoices are excluded.</p></section>
      </div>
      <div class="insight-grid workflow-insights">
        <section class="card" id="rule-sensitivity">${cardTitle("clock", "Matching-window sensitivity")}${loading("Counting suggested pairs")}</section>
        <section class="card" id="review-timing">${cardTitle("check", "Review handling time")}${loading("Loading review timing")}</section>
      </div>`;
    await Promise.allSettled([loadSensitivity(root.querySelector("#rule-sensitivity")), loadReviewTiming(root.querySelector("#review-timing"))]);
  } catch (e) {
    root.innerHTML = head + formError(e.message);
  }
}


export function sensitivityTable(items, selected) {
  return `<div class="table-wrap"><table><thead><tr><th>Window</th><th class="num">Suggested pairs</th><th class="num">Customers</th></tr></thead><tbody>${items.map(row => `<tr class="${row.minutes === selected ? "selected" : ""}"><th scope="row">${num(row.minutes)} min${row.minutes === 60 ? " · default" : ""}</th><td class="num">${num(row.pairs)}</td><td class="num">${num(row.customers)}</td></tr>`).join("")}</tbody></table></div>`;
}

async function loadSensitivity(section) {
  const heading = cardTitle("clock", "Matching-window sensitivity");
  try {
    const data = await api("/insights/rule-sensitivity?" + query(range()));
    if (!section.isConnected) return;
    section.innerHTML = heading + `<p class="card-caption caption-top">Explore how the window changes the number of suggested matches. The review queue continues to use 60 minutes.</p><label class="sensitivity-control">Highlight a window<select data-window>${data.items.map(row => `<option value="${Number(row.minutes)}" ${row.minutes === 60 ? "selected" : ""}>${num(row.minutes)} minutes${row.minutes === 60 ? " (default)" : ""}</option>`).join("")}</select></label><div data-sensitivity-results aria-live="polite"></div><p class="table-note">Counts cancellations in the selected date range, including matches to earlier sales. Each sale is used once. These are review prompts, not verified fraud.</p>`;
    const results = section.querySelector("[data-sensitivity-results]");
    const select = section.querySelector("[data-window]");
    const render = () => { results.innerHTML = sensitivityTable(data.items, Number(select.value)); };
    select.onchange = render;
    render();
  } catch (error) {
    if (section.isConnected) section.innerHTML = heading + formError(error.message);
  }
}

export function timingTable(items) {
  if (!items.length) return empty("No closed reviews yet", "Close a review with a disposition to see its recorded handling time here.");
  return `<div class="table-wrap"><table><thead><tr><th>Priority</th><th>Disposition</th><th class="num">Closed</th><th class="num">Median hours</th></tr></thead><tbody>${items.map(row => `<tr><th scope="row">${esc(row.priority)}</th><td>${esc(row.disposition || "Not recorded")}</td><td class="num">${num(row.count)}</td><td class="num">${num(row.median_hours)}</td></tr>`).join("")}</tbody></table></div>`;
}

async function loadReviewTiming(section) {
  const heading = cardTitle("check", "Review handling time");
  try {
    const data = await api("/insights/review-timing");
    if (!section.isConnected) return;
    section.innerHTML = heading + `<p class="card-caption caption-top">Median accumulated time spent open, grouped by priority and final disposition.</p>` + timingTable(data.items) + `<p class="table-note">All review dates, including archived cases that are currently closed. Time spent closed is excluded; this card does not use the invoice date filter.</p>`;
  } catch (error) {
    if (section.isConnected) section.innerHTML = heading + formError(error.message);
  }
}
