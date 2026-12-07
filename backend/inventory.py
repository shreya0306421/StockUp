"""Products CRUD, stock-in / stock-out, low-stock alerts and dashboard stats."""
from decimal import Decimal
from datetime import datetime
import mysql.connector
from flask import Blueprint, request, jsonify, session
from backend import models
from backend.auth import login_required, admin_required

inventory_bp = Blueprint("inventory", __name__, url_prefix="/api")


# ---------- helpers ----------
def clean(rows):
    """Make DB rows JSON friendly (Decimal -> float, datetime -> text)."""
    single = isinstance(rows, dict)
    out = []
    for row in ([rows] if single else rows):
        item = {}
        for k, v in row.items():
            if isinstance(v, Decimal):
                v = float(v)
            elif isinstance(v, datetime):
                v = v.strftime("%Y-%m-%d %H:%M")
            item[k] = v
        out.append(item)
    return out[0] if single else out


def number(value, kind, label, default=0):
    if value in (None, ""):
        value = default
    try:
        n = kind(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a valid number")
    if n < 0:
        raise ValueError(f"{label} cannot be negative")
    return n


def parse_product(data, creating):
    sku = (data.get("sku") or "").strip()
    name = (data.get("name") or "").strip()
    if not sku or not name:
        raise ValueError("SKU and product name are required")
    product = {
        "sku": sku[:50],
        "name": name[:150],
        "category": (data.get("category") or "").strip()[:80] or None,
        "price": number(data.get("price"), float, "Price"),
        "cost_price": number(data.get("cost_price"), float, "Cost price"),
        "reorder_level": number(data.get("reorder_level"), int, "Reorder level", 10),
    }
    sid = data.get("supplier_id")
    product["supplier_id"] = number(sid, int, "Supplier") if sid not in (None, "") else None
    if product["supplier_id"] and not models.query(
            "SELECT id FROM suppliers WHERE id=%s", (product["supplier_id"],), one=True):
        raise ValueError("Selected supplier does not exist")
    if creating:
        product["quantity"] = number(data.get("quantity"), int, "Quantity")
    return product


# ---------- products CRUD ----------
@inventory_bp.get("/products")
@login_required
def list_products():
    search = (request.args.get("search") or "").strip()
    sql = ("SELECT p.*, s.name AS supplier_name FROM products p "
           "LEFT JOIN suppliers s ON s.id = p.supplier_id")
    params = ()
    if search:
        sql += " WHERE p.name LIKE %s OR p.sku LIKE %s OR p.category LIKE %s"
        like = f"%{search}%"
        params = (like, like, like)
    sql += " ORDER BY p.name"
    return jsonify(clean(models.query(sql, params)))


@inventory_bp.post("/products")
@login_required
def create_product():
    try:
        p = parse_product(request.get_json(silent=True) or {}, creating=True)
        new_id = models.execute(
            "INSERT INTO products (sku,name,category,price,cost_price,quantity,reorder_level,supplier_id) "
            "VALUES (%(sku)s,%(name)s,%(category)s,%(price)s,%(cost_price)s,%(quantity)s,%(reorder_level)s,%(supplier_id)s)", p)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except mysql.connector.IntegrityError:
        return jsonify({"error": "A product with this SKU already exists"}), 409
    if p["quantity"] > 0:  # opening stock shows up in the history
        models.execute("INSERT INTO stock_movements (product_id,type,quantity,note,user_id) "
                       "VALUES (%s,'in',%s,'Opening stock',%s)", (new_id, p["quantity"], session["user_id"]))
    return jsonify({"message": "Product created", "id": new_id}), 201


@inventory_bp.get("/products/<int:pid>")
@login_required
def get_product(pid):
    row = models.query("SELECT * FROM products WHERE id=%s", (pid,), one=True)
    if not row:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(clean(row))


@inventory_bp.put("/products/<int:pid>")
@login_required
def update_product(pid):
    try:
        p = parse_product(request.get_json(silent=True) or {}, creating=False)
        p["id"] = pid
        models.execute(
            "UPDATE products SET sku=%(sku)s,name=%(name)s,category=%(category)s,price=%(price)s,"
            "cost_price=%(cost_price)s,reorder_level=%(reorder_level)s,supplier_id=%(supplier_id)s WHERE id=%(id)s", p)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except mysql.connector.IntegrityError:
        return jsonify({"error": "A product with this SKU already exists"}), 409
    return jsonify({"message": "Product updated"})


@inventory_bp.delete("/products/<int:pid>")
@login_required
@admin_required
def delete_product(pid):
    try:
        models.execute("DELETE FROM products WHERE id=%s", (pid,))
    except mysql.connector.Error:
        return jsonify({"error": "Product cannot be deleted because it is used in orders"}), 409
    return jsonify({"message": "Product deleted"})


# ---------- stock in / out ----------
def record_movement(kind):
    data = request.get_json(silent=True) or {}
    try:
        pid = number(data.get("product_id"), int, "Product")
        qty = number(data.get("quantity"), int, "Quantity")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if qty <= 0:
        return jsonify({"error": "Quantity must be greater than zero"}), 400
    note = (data.get("note") or "").strip()[:255] or None
    is_sale = kind == "out" and bool(data.get("is_sale", True))

    db = models.get_db()
    cur = db.cursor(dictionary=True)
    try:
        # FOR UPDATE locks the row so two users cannot oversell the same stock
        cur.execute("SELECT id, quantity, price, reorder_level FROM products WHERE id=%s FOR UPDATE", (pid,))
        prod = cur.fetchone()
        if not prod:
            db.rollback()
            return jsonify({"error": "Product not found"}), 404
        if kind == "out" and qty > prod["quantity"]:
            db.rollback()
            return jsonify({"error": f"Only {prod['quantity']} units in stock"}), 400
        new_qty = prod["quantity"] + qty if kind == "in" else prod["quantity"] - qty
        cur.execute("UPDATE products SET quantity=%s WHERE id=%s", (new_qty, pid))
        cur.execute("INSERT INTO stock_movements (product_id,type,quantity,note,user_id) VALUES (%s,%s,%s,%s,%s)",
                    (pid, kind, qty, note, session["user_id"]))
        if is_sale:
            cur.execute("INSERT INTO sales (product_id,quantity,unit_price) VALUES (%s,%s,%s)",
                        (pid, qty, prod["price"]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
    return jsonify({"message": f"Stock {kind} recorded", "new_quantity": new_qty,
                    "low_stock": new_qty <= prod["reorder_level"]})


@inventory_bp.post("/stock/in")
@login_required
def stock_in():
    return record_movement("in")


@inventory_bp.post("/stock/out")
@login_required
def stock_out():
    return record_movement("out")


@inventory_bp.get("/stock/movements")
@login_required
def movements():
    limit = min(number(request.args.get("limit"), int, "Limit", 50), 200)
    rows = models.query(
        "SELECT m.id, m.type, m.quantity, m.note, m.created_at, p.name AS product, p.sku, u.name AS user "
        "FROM stock_movements m JOIN products p ON p.id=m.product_id "
        "LEFT JOIN users u ON u.id=m.user_id ORDER BY m.id DESC LIMIT %s", (limit,))
    return jsonify(clean(rows))


# ---------- alerts & dashboard ----------
LOW_STOCK_SQL = ("SELECT id, sku, name, category, quantity, reorder_level, cost_price, supplier_id FROM products "
                 "WHERE quantity <= reorder_level ORDER BY quantity ASC")


@inventory_bp.get("/alerts/low-stock")
@login_required
def low_stock():
    return jsonify(clean(models.query(LOW_STOCK_SQL)))


@inventory_bp.get("/dashboard/stats")
@login_required
def dashboard_stats():
    totals = models.query(
        "SELECT COUNT(*) AS total_products, COALESCE(SUM(quantity),0) AS total_units, "
        "COALESCE(SUM(quantity*cost_price),0) AS inventory_value, "
        "COALESCE(SUM(quantity<=reorder_level),0) AS low_stock_count, "
        "COALESCE(SUM(quantity=0),0) AS out_of_stock_count FROM products", one=True)
    today = models.query(
        "SELECT COALESCE(SUM(type='in'),0) AS moves_in, COALESCE(SUM(type='out'),0) AS moves_out "
        "FROM stock_movements WHERE DATE(created_at)=CURDATE()", one=True)
    by_category = models.query(
        "SELECT COALESCE(category,'Uncategorized') AS category, SUM(quantity) AS units "
        "FROM products GROUP BY category ORDER BY units DESC")
    totals["pending_orders"] = models.query(
        "SELECT COUNT(*) AS c FROM orders WHERE status='pending'", one=True)["c"]
    return jsonify({
        "totals": clean(totals), "today": clean(today),
        "by_category": clean(by_category), "low_stock": clean(models.query(LOW_STOCK_SQL + " LIMIT 5")),
    })
