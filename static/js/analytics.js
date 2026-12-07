// Reports page: sales charts + AI forecast
const rangeSel = document.getElementById("rangeSel");
if (rangeSel) {
  const charts = {};
  const draw = (id, config) => {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(document.getElementById(id), config);
  };
  const opts = { responsive: true, maintainAspectRatio: false };
  const short = (iso) => iso.slice(5);   // MM-DD
  const change = (v) => v === null || v === undefined ? "" :
    `<small style="color:${v >= 0 ? "#166534" : "#991b1b"}">${v >= 0 ? "▲" : "▼"} ${Math.abs(v)}% vs previous period</small>`;
  const RISK = { critical: "Critical", warning: "Reorder soon", ok: "OK", "no-data": "Not enough data" };

  async function loadReports() {
    const q = "?days=" + rangeSel.value;
    document.getElementById("exportBtn").href = "/api/analytics/export.csv" + q;
    const [sum, trend, top, cat, moves] = await Promise.all([
      api("/api/analytics/summary" + q), api("/api/analytics/sales-trend" + q),
      api("/api/analytics/top-products" + q), api("/api/analytics/by-category" + q),
      api("/api/analytics/movements-trend" + q)]);

    document.getElementById("repStats").innerHTML = [
      ["Revenue", money(sum.revenue), change(sum.revenue_change)],
      ["Estimated profit", money(sum.profit), change(sum.profit_change)],
      ["Units sold", sum.units, change(sum.units_change)],
      ["Sales transactions", sum.transactions, ""],
    ].map(([l, n, c]) => `<div class="card stat"><div class="lbl">${l}</div><div class="num">${esc(n)}</div>${c}</div>`).join("");

    draw("trendChart", { type: "line", options: { ...opts, scales: { y: { beginAtZero: true, title: { display: true, text: "Revenue" } },
        y2: { position: "right", beginAtZero: true, grid: { drawOnChartArea: false }, title: { display: true, text: "Units" } } } },
      data: { labels: trend.map((r) => short(r.date)), datasets: [
        { label: "Revenue", data: trend.map((r) => r.revenue), borderColor: "#4f46e5", backgroundColor: "#4f46e522", fill: true, tension: .3 },
        { label: "Units", data: trend.map((r) => r.units), borderColor: "#f59e0b", yAxisID: "y2", tension: .3 }] } });

    draw("topChart", { type: "bar", options: { ...opts, indexAxis: "y", plugins: { legend: { display: false } } },
      data: { labels: top.map((r) => r.name), datasets: [{ label: "Revenue", data: top.map((r) => r.revenue), backgroundColor: "#4f46e5" }] } });

    draw("catPie", { type: "doughnut", options: opts,
      data: { labels: cat.map((r) => r.category), datasets: [{ data: cat.map((r) => r.revenue),
        backgroundColor: ["#4f46e5", "#f59e0b", "#10b981", "#ef4444", "#06b6d4", "#8b5cf6", "#ec4899"] }] } });

    draw("moveChart", { type: "bar", options: opts,
      data: { labels: moves.map((r) => short(r.date)), datasets: [
        { label: "Stock in", data: moves.map((r) => r.stock_in), backgroundColor: "#10b981" },
        { label: "Stock out", data: moves.map((r) => r.stock_out), backgroundColor: "#ef4444" }] } });
  }

  async function loadForecast() {
    const pid = document.getElementById("fcProduct").value;
    const info = document.getElementById("fcInfo");
    if (!pid) { info.textContent = "Add products and record sales to see forecasts."; return; }
    const f = await api(`/api/ai/forecast/${pid}?days=${document.getElementById("fcHorizon").value}`);
    const hLabels = f.history.dates.map(short), fLabels = f.forecast_dates.map(short);
    const pad = new Array(hLabels.length - 1).fill(null);
    const last = f.history.values[f.history.values.length - 1];
    draw("fcChart", { type: "line", options: opts, data: { labels: [...hLabels, ...fLabels], datasets: [
      { label: "Actual sales (units)", data: [...f.history.values, ...fLabels.map(() => null)], borderColor: "#4f46e5", tension: .3 },
      { label: "AI forecast", data: f.forecast.length ? [...pad, last, ...f.forecast] : [], borderColor: "#f59e0b", borderDash: [6, 4], tension: .3 }] } });
    if (f.message) { info.textContent = f.message; return; }
    const methodName = { "linear-regression": "regression (trend + weekday pattern)", "moving-average": "7-day average (limited history)" }[f.method];
    info.innerHTML = `<strong>${esc(f.product.name)}</strong>: expect about <strong>${f.total_demand}</strong> units over ${f.horizon} days
      (${f.avg_daily}/day). In stock: ${f.product.quantity}. ` +
      (f.days_left === null ? "No stock-out expected." : `Stock-out in about <strong>${f.days_left} days</strong>. `) +
      `Suggested reorder: <strong>${f.suggested_reorder}</strong> units. <small>Method: ${methodName}, based on ${f.history_days} days of sales.</small>`;
  }

  async function loadPredictions() {
    const rows = await api("/api/ai/predictions");
    document.getElementById("predTable").innerHTML = rows.length ? rows.map((r) =>
      `<tr><td>${esc(r.name)} <small>(${esc(r.sku)})</small></td><td>${r.quantity}</td>
       <td>${r.avg_daily ?? "-"}</td><td>${r.days_left ?? "-"}</td>
       <td><span class="badge ${r.risk}">${RISK[r.risk]}</span></td>
       <td>${r.suggested_reorder === null ? "-" : r.suggested_reorder}</td></tr>`).join("")
      : `<tr><td colspan="6">No products yet.</td></tr>`;
  }

  async function init() {
    const products = await api("/api/products");
    document.getElementById("fcProduct").innerHTML = products.map((p) => `<option value="${p.id}">${esc(p.name)} (${esc(p.sku)})</option>`).join("");
    rangeSel.onchange = loadReports;
    document.getElementById("fcProduct").onchange = loadForecast;
    document.getElementById("fcHorizon").onchange = loadForecast;
    await Promise.all([loadReports(), loadForecast(), loadPredictions()]);
  }
  init().catch((e) => console.error(e));
}
