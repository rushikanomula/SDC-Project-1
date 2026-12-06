import { analysisNotice, api, esc, fmtTime, money, num, pct, icon, evidenceBox, cardTitle, formError, empty } from "./ui.js";

const fields = [
  ["Recency", "Days since previous activity", num],
  ["Frequency", "Total distinct invoices", num],
  ["Monetary", "Cumulative gross sales (£)", money],
  ["ReturnQuantity", "Cumulative returned units", num],
];

/** Before-and-after return behaviour comparison at the selected cancellation event. */
function behaviourReplay({ before, after }) {
  const rate = (p) => (p && p.values?.UnitReturnRate != null ? pct(p.values.UnitReturnRate, 1) : "—");
  const invRate = (p) =>
    p && p.values?.CancellationInvoiceRate != null ? pct(p.values.CancellationInvoiceRate, 1) : "—";
  const pctl = (p) =>
    p && p.percentiles?.UnitReturnRate != null ? Math.round(p.percentiles.UnitReturnRate) + "th" : "—";
  const pairs = (p) => (p && p.values?.RapidPairs != null ? num(Math.round(p.values.RapidPairs)) : "—");
  const summary = (p) => (p ? p.name : "—");
  const rows = [
    ["Activity summary", summary(before), summary(after)],
    ["Units returned / purchased", rate(before), rate(after)],
    ["Reversed value / purchase value", ...[before, after].map((p) =>
      p?.values?.CancelledValueRate == null ? "—" : pct(p.values.CancelledValueRate, 1))],
    ["Return invoice share", invRate(before), invRate(after)],
    ["Total returned value", before ? money(before.cancelled_value) : "—", money(after.cancelled_value)],
    ["Unit-return percentile", pctl(before), pctl(after)],
    ["Rapid return pairs (≤ 60m)", pairs(before), pairs(after)],
  ];
  const changed = before && before.label !== after.label;
  return `<div class="replay-head"><h3>${icon("network", 17)}Purchase &amp; return impact</h3>${before ? `<span class="pill ${changed ? "high" : "low"}">${changed ? "Pattern shifted" : "Pattern consistent"}</span>` : ""}</div>
  <div class="table-wrap"><table class="replay-table"><thead><tr><th>Measure</th><th>Before</th><th>Through return</th></tr></thead><tbody>${rows
    .map(
      ([k, a, b]) =>
        `<tr><th scope="row">${esc(k)}</th><td>${esc(a)}</td><td class="${a !== b ? "delta" : ""}">${esc(b)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}

function resultTable(result) {
  const { before, after } = result;
  const when = fmtTime(result.occurred_at);
  const shifted = before && before.cluster !== after.cluster;

  return `${analysisNotice(result)}<p class="callout">${icon("info", 16)}<span>${before ? (shifted ? "The customer’s order and return profile shifted following this cancellation." : "The two histories fell in the same peer group.") : "No earlier invoice history is available for a before-and-after comparison."} Review the transaction evidence below before recording a decision.</span></p>
    <p class="replay-event"><span class="pill cancellation">${esc(result.invoice_no)}</span><span>${esc(when)} · evaluated timestamp for both snapshots</span></p>
    ${result.behaviour ? behaviourReplay(result.behaviour) : ""}
    <div class="replay-head"><h3>${icon("layers", 17)}Order &amp; return totals</h3><span class="pill ${before ? (shifted ? "high" : "low") : "low"}">${before ? (shifted ? "Profile shifted" : "Consistent") : "First recorded event"}</span></div>
    <div class="table-wrap"><table class="replay-table">
    <thead><tr><th>Metric</th><th>Before</th><th>Through return</th><th>Change</th></tr></thead><tbody>
    ${fields.map(([key, label, format]) => {
      const prev = before ? format(before.inputs[key]) : "—";
      const curr = format(after.inputs[key]);
      const delta = before ? after.inputs[key] - before.inputs[key] : null;
      const deltaText = delta == null ? "—" : (delta > 0 ? "+" : "") + format(delta);
      return `<tr><th scope="row">${label}</th><td>${esc(prev)}</td><td>${esc(curr)}</td><td>${esc(deltaText)}</td></tr>`;
    }).join("")}
    </tbody></table></div>
    ${result.evidence ? evidenceBox(result.evidence) : ""}
    <p class="table-note">Saved comparison #${num(result.comparison_id)} · Both columns evaluate the customer ledger strictly prior to vs. through ${esc(when)}.</p>`;
}

export async function showComparisons(element, customer, readOnly = false, selectedIndex = 0) {
  const path = "/customers/" + customer + "/comparisons";
  element.innerHTML =
    cardTitle("network", "Return pattern comparison") + '<p role="status">Loading return history…</p>';
  try {
    const data = await api(path);
    if (!data.events.length) {
      element.innerHTML =
        cardTitle("network", "Return pattern comparison") +
        empty("No return or cancellation invoices for this customer");
      return;
    }
    element.innerHTML =
      cardTitle("network", "Return pattern comparison") +
      `<p class="card-caption caption-top">Compare the customer’s purchase and return metrics immediately before vs. after a specific cancellation invoice.</p>
      <div class="fields"><label>Return / cancellation invoice<select data-invoice>${data.events.map((e, i) => `<option value="${i}">${esc(e.invoice_no)} · ${esc(fmtTime(e.occurred_at))}</option>`).join("")}</select></label>
      ${readOnly ? "" : '<button type="button" class="btn primary" data-run>Analyze and save comparison</button>'}</div>
      <div data-results aria-live="polite"></div>`;
    const select = element.querySelector("[data-invoice]"),
      results = element.querySelector("[data-results]");
    select.selectedIndex = Math.min(selectedIndex, data.events.length - 1);
    function render() {
      const event = data.events[Number(select.value)];
      const records = data.items.filter(
        (r) => r.invoice_no === event.invoice_no && r.occurred_at === event.occurred_at,
      );
      results.innerHTML = records.length
        ? resultTable(records[0])
        : '<p class="table-note">Select Analyze and save comparison to compute before-and-after metrics for this invoice.</p>';
      if (records.length > 1)
        results.innerHTML +=
          "<details class=\"chart-data\"><summary>Earlier saved comparisons (" +
          (records.length - 1) +
          ")</summary>" +
          records
            .slice(1)
            .map((r) => "<p class=\"table-note\">Saved " + esc(fmtTime(r.saved_at)) + " UTC</p>" + resultTable(r))
            .join("") +
          "</details>";
    }
    select.onchange = render;
    render();
    const button = element.querySelector("[data-run]");
    if (button)
      button.onclick = async () => {
        const event = data.events[Number(select.value)];
        button.disabled = true;
        select.disabled = true;
        button.textContent = "Analyzing invoice history…";
        try {
          await api(
            path,
            "POST",
            { invoice: event.invoice_no, at: event.occurred_at },
          );
          await showComparisons(element, customer, readOnly, select.selectedIndex);
        } catch (error) {
          render();
          results.insertAdjacentHTML("afterbegin", formError(error.message));
        } finally {
          button.disabled = false;
          select.disabled = false;
          button.textContent = "Analyze and save comparison";
        }
      };
  } catch (error) {
    element.innerHTML = cardTitle("network", "Return pattern comparison") + formError(error.message);
  }
}
