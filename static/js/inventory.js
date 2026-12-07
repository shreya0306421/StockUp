// ===== Products page =====
const productsTable = document.getElementById("productsTable");
if (productsTable) {
  const dialog = document.getElementById("productDialog");
  const form = document.getElementById("productForm");
  const formMsg = document.getElementById("formMsg");
  const pageMsg = document.getElementById("pageMsg");
  let products = [];

  async function loadProducts() {
    const q = document.getElementById("search").value.trim();
    products = await api("/api/products?search=" + encodeURIComponent(q));
    productsTable.innerHTML = products.length ? products.map((p) => {
      const low = p.quantity <= p.reorder_level;
      return `<tr><td>${esc(p.sku)}</td><td>${esc(p.name)}</td><td>${esc(p.category || "-")}</td><td>${esc(p.supplier_name || "-")}</td>
        <td>${money(p.price)}</td><td>${money(p.cost_price)}</td><td>${p.quantity}</td><td>${p.reorder_level}</td>
        <td><span class="badge ${low ? "low" : "ok"}">${low ? "Low stock" : "In stock"}</span></td>
        <td><button class="btn sm" data-edit="${p.id}">Edit</button>
            <button class="btn sm danger" data-del="${p.id}">Delete</button></td></tr>`;
    }).join("") : `<tr><td colspan="10">No products found.</td></tr>`;
  }

  function openDialog(p) {
    form.reset(); formMsg.textContent = "";
    document.getElementById("dialogTitle").textContent = p ? "Edit product" : "Add product";
    form.elements.quantity.disabled = !!p;   // quantity changes go through Stock in / out
    form.elements.quantity.title = p ? "Use the Stock page to change quantity" : "";
    if (p) for (const k of ["id", "sku", "name", "category", "price", "cost_price", "quantity", "reorder_level", "supplier_id"])
      form.elements[k].value = p[k] ?? "";
    dialog.showModal();
  }

  document.getElementById("addBtn").onclick = () => openDialog(null);
  document.getElementById("cancelBtn").onclick = () => dialog.close();
  let timer; document.getElementById("search").oninput = () => { clearTimeout(timer); timer = setTimeout(loadProducts, 300); };

  productsTable.addEventListener("click", async (e) => {
    const editId = e.target.dataset.edit, delId = e.target.dataset.del;
    if (editId) openDialog(products.find((p) => p.id == editId));
    if (delId && confirm("Delete this product and its stock history?")) {
      try { await api("/api/products/" + delId, "DELETE"); pageMsg.textContent = ""; loadProducts(); }
      catch (err) { pageMsg.textContent = err.message; }
    }
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    try {
      if (body.id) await api("/api/products/" + body.id, "PUT", body);
      else await api("/api/products", "POST", body);
      dialog.close(); loadProducts();
    } catch (err) { formMsg.textContent = err.message; }
  });
  api("/api/suppliers").then((sup) => {
    document.getElementById("supplierSelect").innerHTML = `<option value="">— None —</option>` +
      sup.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("");
  }).then(loadProducts);
}

// ===== Stock in / out page =====
const movesTable = document.getElementById("movesTable");
if (movesTable) {
  async function loadMoves() {
    const rows = await api("/api/stock/movements?limit=50");
    movesTable.innerHTML = rows.length ? rows.map((m) =>
      `<tr><td>${esc(m.created_at)}</td><td>${esc(m.product)} <small>(${esc(m.sku)})</small></td>
       <td><span class="badge ${m.type}">${m.type.toUpperCase()}</span></td><td>${m.quantity}</td>
       <td>${esc(m.note || "-")}</td><td>${esc(m.user || "-")}</td></tr>`).join("")
      : `<tr><td colspan="6">No stock movements yet.</td></tr>`;
  }
  async function loadSelects() {
    const products = await api("/api/products");
    const opts = products.length
      ? products.map((p) => `<option value="${p.id}">${esc(p.name)} — ${p.quantity} in stock</option>`).join("")
      : `<option value="">Add a product first</option>`;
    document.querySelectorAll(".productSelect").forEach((s) => (s.innerHTML = opts));
  }
  function bindMove(formId, url) {
    const f = document.getElementById(formId), msg = f.querySelector(".msg");
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = { product_id: f.elements.product_id.value, quantity: f.elements.quantity.value, note: f.elements.note.value };
      if (f.elements.is_sale) body.is_sale = f.elements.is_sale.checked;
      try {
        const r = await api(url, "POST", body);
        msg.className = "msg ok-msg";
        msg.textContent = `Done. New quantity: ${r.new_quantity}` + (r.low_stock ? " ⚠️ Low stock!" : "");
        f.elements.quantity.value = ""; f.elements.note.value = "";
        loadSelects(); loadMoves();
      } catch (err) { msg.className = "msg"; msg.textContent = err.message; }
    });
  }
  bindMove("inForm", "/api/stock/in");
  bindMove("outForm", "/api/stock/out");
  loadSelects(); loadMoves();
}

// ===== Suppliers page =====
const suppliersTable = document.getElementById("suppliersTable");
if (suppliersTable) {
  const dlg = document.getElementById("supplierDialog"), form = document.getElementById("supplierForm");
  const formMsg = document.getElementById("supFormMsg"), pageMsg = document.getElementById("supMsg");
  let suppliers = [];

  async function loadSuppliers() {
    suppliers = await api("/api/suppliers");
    suppliersTable.innerHTML = suppliers.length ? suppliers.map((s) =>
      `<tr><td>${esc(s.name)}</td><td>${esc(s.email || "-")}</td><td>${esc(s.phone || "-")}</td>
       <td>${esc(s.address || "-")}</td><td>${s.product_count}</td>
       <td><button class="btn sm" data-edit="${s.id}">Edit</button>
           <button class="btn sm danger" data-del="${s.id}">Delete</button></td></tr>`).join("")
      : `<tr><td colspan="6">No suppliers yet. Add your first one.</td></tr>`;
  }
  function openSupplier(s) {
    form.reset(); formMsg.textContent = "";
    document.getElementById("supTitle").textContent = s ? "Edit supplier" : "Add supplier";
    if (s) for (const k of ["id", "name", "email", "phone", "address"]) form.elements[k].value = s[k] ?? "";
    dlg.showModal();
  }
  document.getElementById("addSupplier").onclick = () => openSupplier(null);
  document.getElementById("supCancel").onclick = () => dlg.close();
  suppliersTable.addEventListener("click", async (e) => {
    if (e.target.dataset.edit) openSupplier(suppliers.find((s) => s.id == e.target.dataset.edit));
    if (e.target.dataset.del && confirm("Delete this supplier?")) {
      try { await api("/api/suppliers/" + e.target.dataset.del, "DELETE"); pageMsg.textContent = ""; loadSuppliers(); }
      catch (err) { pageMsg.textContent = err.message; }
    }
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    try {
      if (body.id) await api("/api/suppliers/" + body.id, "PUT", body);
      else await api("/api/suppliers", "POST", body);
      dlg.close(); loadSuppliers();
    } catch (err) { formMsg.textContent = err.message; }
  });
  loadSuppliers();
}

// ===== Orders page =====
const ordersTable = document.getElementById("ordersTable");
if (ordersTable) {
  const dlg = document.getElementById("orderDialog"), form = document.getElementById("orderForm");
  const rowsBox = document.getElementById("itemRows"), formMsg = document.getElementById("orderFormMsg");
  const pageMsg = document.getElementById("orderMsg"), totalEl = document.getElementById("orderTotal");
  let products = [];

  async function loadOrders() {
    const st = document.getElementById("statusFilter").value;
    const rows = await api("/api/orders" + (st ? "?status=" + st : ""));
    ordersTable.innerHTML = rows.length ? rows.map((o) =>
      `<tr><td>#${o.id}</td><td>${esc(o.created_at)}</td><td>${esc(o.supplier)}</td><td>${o.item_count}</td>
       <td>${money(o.total)}</td><td><span class="badge ${o.status}">${o.status}</span></td>
       <td><button class="btn sm outline" data-view="${o.id}">View</button>
       ${o.status === "pending" ? `<button class="btn sm" data-receive="${o.id}">Receive</button>
       <button class="btn sm danger" data-cancel="${o.id}">Cancel</button>` : ""}</td></tr>`).join("")
      : `<tr><td colspan="7">No orders found.</td></tr>`;
  }

  function updateTotal() {
    let t = 0;
    rowsBox.querySelectorAll(".item-row").forEach((r) => (t += Number(r.querySelector(".iq").value || 0) * Number(r.querySelector(".ic").value || 0)));
    totalEl.textContent = money(t);
  }
  function addRow(pid, qty, cost) {
    const div = document.createElement("div");
    div.className = "item-row";
    div.innerHTML = `<select class="ip">${products.map((p) => `<option value="${p.id}" data-cost="${p.cost_price}">${esc(p.name)} (${esc(p.sku)})</option>`).join("")}</select>
      <input class="iq" type="number" min="1" value="${qty || 1}" title="Quantity">
      <input class="ic" type="number" min="0" step="0.01" value="${cost ?? ""}" title="Unit cost">
      <button type="button" class="btn sm danger rm">✕</button>`;
    const sel = div.querySelector(".ip");
    if (pid) sel.value = pid;
    if (cost === undefined) div.querySelector(".ic").value = sel.selectedOptions[0].dataset.cost;
    sel.onchange = () => { div.querySelector(".ic").value = sel.selectedOptions[0].dataset.cost; updateTotal(); };
    rowsBox.appendChild(div); updateTotal();
  }
  rowsBox.addEventListener("input", updateTotal);
  rowsBox.addEventListener("click", (e) => { if (e.target.classList.contains("rm")) { e.target.parentElement.remove(); updateTotal(); } });

  document.getElementById("newOrder").onclick = async () => {
    formMsg.textContent = ""; rowsBox.innerHTML = "";
    const [sup, prods] = await Promise.all([api("/api/suppliers"), api("/api/products")]);
    products = prods;
    if (!sup.length || !prods.length) { pageMsg.textContent = "Add at least one supplier and one product first."; return; }
    pageMsg.textContent = "";
    document.getElementById("orderSupplier").innerHTML = sup.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
    addRow(); dlg.showModal();
  };
  document.getElementById("addRow").onclick = () => addRow();
  document.getElementById("orderCancel").onclick = () => dlg.close();

  document.getElementById("fillLow").onclick = async () => {
    const sid = document.getElementById("orderSupplier").value;
    const low = (await api("/api/alerts/low-stock")).filter((p) => String(p.supplier_id) === sid);
    if (!low.length) { formMsg.textContent = "No low-stock products are linked to this supplier."; return; }
    formMsg.textContent = ""; rowsBox.innerHTML = "";
    low.forEach((p) => addRow(p.id, Math.max(p.reorder_level * 2 - p.quantity, 1), p.cost_price));
  };

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const items = [...rowsBox.querySelectorAll(".item-row")].map((r) => ({
      product_id: r.querySelector(".ip").value, quantity: r.querySelector(".iq").value, unit_cost: r.querySelector(".ic").value }));
    try {
      await api("/api/orders", "POST", { supplier_id: form.elements.supplier_id.value, items });
      dlg.close(); loadOrders();
    } catch (err) { formMsg.textContent = err.message; }
  });

  ordersTable.addEventListener("click", async (e) => {
    const d = e.target.dataset;
    try {
      if (d.view) {
        const o = await api("/api/orders/" + d.view);
        document.getElementById("viewBody").innerHTML = `<h3>Order #${o.id} – ${esc(o.supplier)}</h3>
          <p>Status: <span class="badge ${o.status}">${o.status}</span> · ${esc(o.created_at)}</p>
          <div class="table-wrap"><table><thead><tr><th>Product</th><th>Qty</th><th>Unit cost</th><th>Subtotal</th></tr></thead><tbody>
          ${o.items.map((i) => `<tr><td>${esc(i.name)}</td><td>${i.quantity}</td><td>${money(i.unit_cost)}</td><td>${money(i.quantity * i.unit_cost)}</td></tr>`).join("")}
          </tbody></table></div><p><strong>Total: ${money(o.total)}</strong></p>`;
        document.getElementById("viewDialog").showModal();
      }
      if (d.receive && confirm("Mark as received? Stock will be increased.")) { await api(`/api/orders/${d.receive}/receive`, "POST"); pageMsg.textContent = ""; loadOrders(); }
      if (d.cancel && confirm("Cancel this order?")) { await api(`/api/orders/${d.cancel}/cancel`, "POST"); pageMsg.textContent = ""; loadOrders(); }
    } catch (err) { pageMsg.textContent = err.message; }
  });
  document.getElementById("viewClose").onclick = () => document.getElementById("viewDialog").close();
  document.getElementById("statusFilter").onchange = loadOrders;
  loadOrders();
}
