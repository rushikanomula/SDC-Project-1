// Triage worklist page.
// Owns: rendering GET /api/triage.
// Calls: ui.js helpers for layout, forms.js reviewForm to open a case from a row.
import {
  $,
  api,
  esc,
  num,
  money,
  reportHref,
  href,
  formError,
  pageHead,
  cardTitle,
  pill,
  icon,
  empty,
  loading,
} from "./ui.js";
import { reviewForm } from "./forms.js";

const PAGE_SIZE = 25;
const TIERS = ["High", "Medium", "Low"];
const pct = (v, d = 1) => (v == null ? "—" : (100 * Number(v)).toFixed(d) + "%");

/** One clickable tier card: count of customers with returns/cancellations in that priority tier. */
function tierCard(tier, count, total, active) {
  const share = total ? ((100 * count) / total).toFixed(1) : "0.0";
  return `<button type="button" class="card tier-card ${tier.toLowerCase()} ${active ? "active" : ""}" data-tier="${tier}" aria-pressed="${active}">
    <span class="tier-top">${pill(tier)}<small>${share}% of returning customers</small></span>
    <strong>${num(count)}</strong>
    <small>${{ High: "Rapid same-quantity return (≤ 60 min)", Medium: "2+ return invoices within 30 days", Low: "Isolated return or cancellation" }[tier]}</small>
  </button>`;
}

/** Inline bar so the return share can be scanned down the column. */
function shareBar(rate) {
  const w = Math.max(2, Math.min(100, 100 * rate));
  return `<span class="share"><span class="share-bar"><i style="width:${w}%"></i></span><span>${pct(rate)}</span></span>`;
}

function outcomeSummary(outcomes) {
  if (!outcomes.length)
    return `<p class="callout">${icon("info", 16)}<span>No closed review decisions yet. As analysts close Triage cases, the share of Escalate vs No action per tier appears here.</span></p>`;
  return `<div class="table-wrap"><table><thead><tr><th>Priority</th><th>Decision</th><th class="num">Closed reviews</th></tr></thead><tbody>${outcomes
    .map(
      (o) =>
        `<tr><td>${pill(o.priority)}</td><td>${esc(o.decision)}</td><td class="num">${num(o.n)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}

export async function worklist(priority = "", page = 1) {
  const root = $("#main");
  root.innerHTML =
    pageHead(
      "Triage",
      "Customers with return and cancellation evidence and no active review, ranked by invoice rules.",
    ) + loading("Ranking returning customers");
  try {
    const data = await api("/triage?" + new URLSearchParams({ priority, page }));
    const total = Object.values(data.rates).reduce((a, b) => a + b, 0);
    const first = data.total ? (page - 1) * PAGE_SIZE + 1 : 0,
      last = Math.min(page * PAGE_SIZE, data.total);
    root.innerHTML =
      pageHead(
        "Triage",
        "Customers with return and cancellation evidence and no active review, ranked by invoice rules.",
        priority
          ? `<button type="button" class="btn secondary" data-tier="">${icon("close", 15)}Clear filter</button>`
          : "",
      ) +
      `
      <section class="tier-grid" aria-label="Filter by priority">${TIERS.map((t) => tierCard(t, data.rates[t] || 0, total, priority === t)).join("")}</section>
      <div class="triage-layout">
        <section class="card">
          ${cardTitle("layers", priority ? priority + " priority worklist" : "Ranked worklist", `<span class="tag">${num(data.total)} customers · scroll list</span>`)}
          ${
            data.items.length
              ? `<div class="table-wrap triage-scroll"><table class="triage-table"><thead><tr><th>#</th><th>Customer</th><th>Priority</th><th class="num">Pairs</th><th class="num">Sales / Returns</th><th class="num">Returned</th><th>Share</th><th></th></tr></thead><tbody>${data.items
                  .map(
                    (r, i) =>
                      `<tr><td class="rank">${first + i}</td><td><a class="customer-link" href="${reportHref(r.customer_id)}">#${r.customer_id}</a></td><td>${pill(r.priority)}</td><td class="num">${num(r.pairs)}</td><td class="num nowrap">${r.sales_count != null ? `${num(r.sales_count)} / ${num(r.cancel_count)}<small>${num(r.sold_units)} sold · ${num(r.returned_units)} ret</small>` : "—"}</td><td class="num nowrap">${money(r.value)}</td><td>${shareBar(r.rate)}</td><td class="actions end"><button type="button" class="btn primary small" title="Open review" data-review="${r.customer_id}">${icon("plus", 14)}Review</button></td></tr>`,
                  )
                  .join("")}</tbody></table></div>`
              : empty("Nothing to triage", "Every customer in this tier already has an active review.")
          }
          <div class="pager"><span>${num(first)}–${num(last)} of ${num(data.total)} (scroll to view all ${data.items.length} on page)</span><div>
            <button type="button" class="icon-btn" id="prev" aria-label="Previous page" ${page <= 1 ? "disabled" : ""}>${icon("prev", 15)}</button>
            <button type="button" class="icon-btn" id="next" aria-label="Next page" ${page * PAGE_SIZE >= data.total ? "disabled" : ""}>${icon("next", 15)}</button></div></div>
        </section>
        <aside class="stack">
          <section class="card">${cardTitle("info", "How the ranking works")}
            <ol class="rule-list">
              <li><b>Tier</b> from evidence rules: High, then Medium, then Low.</li>
              <li><b>Rapid pairs</b>: purchase and return lines with the same stock code and quantity within 60 minutes.</li>
              <li><b>Returned value</b> in £, then <b>return share</b> of all invoices alongside sales volume.</li>
            </ol>
            <p class="callout">${icon("warning", 16)}<span>A rapid pair is a prompt to investigate. In retail data it can reflect a data-entry correction as well as a return anomaly.</span></p>
          </section>
          <section class="card">${cardTitle("check", "Analyst outcomes by tier")}${outcomeSummary(data.outcomes)}</section>
        </aside>
      </div>`;
    root
      .querySelectorAll("[data-tier]")
      .forEach((b) => (b.onclick = () => worklist(b.dataset.tier === priority ? "" : b.dataset.tier)));
    $("#prev").onclick = () => worklist(priority, page - 1);
    $("#next").onclick = () => worklist(priority, page + 1);
    root
      .querySelectorAll("[data-review]")
      .forEach(
        (b) =>
          (b.onclick = () =>
            reviewForm(
              Number(b.dataset.review),
              (r) => location.assign(href("reviews", { case_id: r.review_id })),
              true,
            )),
      );
  } catch (e) {
    root.innerHTML = pageHead("Triage", "") + formError(e.message);
  }
}
