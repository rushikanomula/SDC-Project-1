import { esc, num, empty } from "./ui.js";

const mounted = new Map();
export function disposeCharts() {
  for (const [id, instance] of mounted) {
    if (!document.getElementById(id)) {
      instance.destroy();
      mounted.delete(id);
    }
  }
}
function label(iso, grain, long = false) {
  const d = new Date(iso + "T12:00:00Z");
  const options =
    grain === "year"
      ? { year: "numeric" }
      : grain === "month"
        ? { month: "short", year: long ? "numeric" : "2-digit" }
        : { day: "numeric", month: "short", ...(long ? { year: "numeric" } : {}) };
  return new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" }).format(d);
}
export function chart(container, series, { mode = "line", single = false, title = "Invoice activity" } = {}) {
  const el = document.getElementById(container);
  if (!el) return;
  mounted.get(container)?.destroy();
  mounted.delete(container);
  disposeCharts();
  const points = series.points;
  if (!points.length || !points.some((p) => p.sales || p.cancellations)) {
    el.innerHTML = empty("No invoice activity", "Choose another period to inspect recorded invoices.");
    return;
  }
  const fields = single ? ["cancellations"] : ["sales", "cancellations"];
  const names = { sales: "Sale invoices", cancellations: "Return / cancellation invoices" };
  const labels = points.map((p) => label(p.date, series.grain));
  const rows = points
    .map(
      (p, i) =>
        `<tr><td>${esc(label(p.date, series.grain, true))}</td>${fields.map((k) => `<td class="num">${num(p[k])}</td>`).join("")}</tr>`,
    )
    .join("");
  el.innerHTML = `<div class="legend">${fields.map((k) => `<span><i class="swatch ${k === "cancellations" ? "line-key" : "bar-key"}"></i>${names[k]}</span>`).join("")}${mode === "mixed" ? '<span><i class="swatch rate-key"></i>Returns per 100 sales (right axis)</span>' : ""}</div><div class="chart-frame ${mode === "bar" ? "bars" : ""}"><canvas aria-label="${esc(title)}" role="img"></canvas></div>
    <details class="chart-data"><summary>View chart data</summary><div class="table-wrap"><table><thead><tr><th>Period starting</th>${fields.map((k) => `<th class="num">${names[k]}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div></details>`;
  if (!window.Chart) {
    el.querySelector(".chart-frame").remove();
    el.querySelector("details").open = true;
    return;
  }
  const ctx = el.querySelector("canvas").getContext("2d");
  const datasets = fields.map((k) => {
    const type = mode === "mixed" ? (k === "sales" ? "bar" : "line") : mode;
    const color = k === "sales" ? "#A9BEC4" : "#3D4A50";
    return {
      type,
      yAxisID: "y",
      label: names[k],
      data: points.map((p) => p[k]),
      borderColor: color,
      backgroundColor: color,
      order: type === "line" ? 0 : 1,
      fill: false,
      tension: 0,
      borderWidth: type === "bar" ? 0 : 2.5,
      borderRadius: 3,
      maxBarThickness: 46,
      pointRadius: points.length < 20 ? 3 : 0,
      pointHitRadius: 10,
    };
  });
  if (mode === "mixed") {
    datasets.push({
      type: "line",
      label: "Returns per 100 sales",
      data: points.map((p) => (p.sales ? (100 * p.cancellations) / p.sales : null)),
      yAxisID: "rate",
      borderColor: "#B67F64",
      backgroundColor: "#B67F64",
      borderDash: [5, 4],
      borderWidth: 2,
      tension: 0.25,
      pointRadius: points.length < 20 ? 2.5 : 0,
      order: 0,
    });
  }
  const instance = new window.Chart(ctx, {
    type: mode === "mixed" ? "bar" : mode,
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { intersect: false, mode: "index" },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#382F2B",
          callbacks: { title: (items) => label(points[items[0].dataIndex].date, series.grain, true) },
        },
      },
      scales: {
        ...(mode === "mixed"
          ? {
              rate: {
                position: "right",
                beginAtZero: true,
                title: {
                  display: true,
                  text: "Returns per 100 sales",
                  color: "#B67F64",
                  font: { size: 11 },
                },
                ticks: { color: "#B67F64", font: { size: 11 }, maxTicksLimit: 5 },
                grid: { drawOnChartArea: false },
                border: { display: false },
              },
            }
          : {}),
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: { maxTicksLimit: 6, maxRotation: 0, color: "#716862", font: { size: 11 } },
        },
        y: {
          beginAtZero: true,
          grace: "6%",
          ticks: { precision: 0, maxTicksLimit: 5, color: "#716862", font: { size: 11 } },
          grid: { color: "#D8CFC6" },
          border: { display: false },
        },
      },
    },
  });
  mounted.set(container, instance);
}
