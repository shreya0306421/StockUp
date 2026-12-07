async function loadDashboard() {
  const d = await api("/api/dashboard/stats");
  const t = d.totals;
  const cards = [
    ["Total products", t.total_products, ""],
    ["Units in stock", t.total_units, ""],
    ["Inventory value (cost)", money(t.inventory_value), ""],
    ["Low-stock items", t.low_stock_count, t.low_stock_count > 0 ? "warn" : ""],
    ["Out of stock", t.out_of_stock_count, t.out_of_stock_count > 0 ? "warn" : ""],
    ["Pending orders", t.pending_orders, ""],
    ["Stock in / out today", `${d.today.moves_in} / ${d.today.moves_out}`, ""],
  ];
  document.getElementById("stats").innerHTML = cards.map(
    ([l, n, c]) => `<div class="card stat ${c}"><div class="lbl">${l}</div><div class="num">${esc(n)}</div></div>`).join("");

  document.getElementById("lowStock").innerHTML = d.low_stock.length
    ? d.low_stock.map((p) => `<tr><td>${esc(p.name)}</td><td><span class="badge low">${p.quantity}</span></td><td>${p.reorder_level}</td></tr>`).join("")
    : `<tr><td colspan="3">All products are well stocked 🎉</td></tr>`;

  new Chart(document.getElementById("catChart"), {
    type: "bar",
    data: { labels: d.by_category.map((c) => c.category),
            datasets: [{ label: "Units", data: d.by_category.map((c) => c.units), backgroundColor: "#4f46e5" }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });
}
loadDashboard().catch((e) => console.error(e));

async function loadAiRestock() {
  const rows = await api("/api/ai/predictions?only_risky=1&limit=5");
  document.getElementById("aiRestock").innerHTML = rows.length
    ? rows.map((r) => `<tr><td>${esc(r.name)}</td><td>${r.quantity}</td><td><span class="badge ${r.risk}">${r.days_left ?? "-"}</span></td><td>+${r.suggested_reorder}</td></tr>`).join("")
    : `<tr><td colspan="4">No stock-outs predicted in the next 2 weeks.</td></tr>`;
}
loadAiRestock().catch((e) => console.error(e));
