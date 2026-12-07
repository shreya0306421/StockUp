"""Page routes (HTML). Data comes from the /api/* blueprints."""
from flask import Blueprint, render_template, session, redirect, url_for
from backend.auth import login_required

pages = Blueprint("pages", __name__)


@pages.get("/")
def index():
    return render_template("index.html")


@pages.get("/login")
def login():
    if "user_id" in session:
        return redirect(url_for("pages.dashboard"))
    return render_template("login.html")


@pages.get("/register")
def register():
    if "user_id" in session:
        return redirect(url_for("pages.dashboard"))
    return render_template("register.html")


@pages.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@pages.get("/products")
@login_required
def products():
    return render_template("products.html")


@pages.get("/inventory")
@login_required
def inventory():
    return render_template("inventory.html")


@pages.get("/suppliers")
@login_required
def suppliers():
    return render_template("suppliers.html")


@pages.get("/orders")
@login_required
def orders():
    return render_template("orders.html")


@pages.get("/reports")
@login_required
def reports():
    return render_template("reports.html")


# =====================  REST API: suppliers & purchase orders  =====================
from flask import request, jsonify
import mysql.connector
from backend import models
from backend.auth import admin_required, EMAIL_RE
from backend.inventory import clean, number

api_bp = Blueprint("api", __name__, url_prefix="/api")


def parse_supplier(data):
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    if not name:
        raise ValueError("Supplier name is required")
    if email and not EMAIL_RE.match(email):
        raise ValueError("Enter a valid supplier email")
    return {"name": name[:120], "email": email[:150] or None,
            "phone": (data.get("phone") or "").strip()[:30] or None,
            "address": (data.get("address") or "").strip()[:255] or None}


@api_bp.get("/suppliers")
@login_required
def list_suppliers():
    rows = models.query(
        "SELECT s.*, (SELECT COUNT(*) FROM products p WHERE p.supplier_id=s.id) AS product_count "
        "FROM suppliers s ORDER BY s.name")
    return jsonify(clean(rows))


@api_bp.post("/suppliers")
@login_required
def create_supplier():
    try:
        s = parse_supplier(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    new_id = models.execute("INSERT INTO suppliers (name,email,phone,address) "
                            "VALUES (%(name)s,%(email)s,%(phone)s,%(address)s)", s)
    return jsonify({"message": "Supplier created", "id": new_id}), 201


@api_bp.put("/suppliers/<int:sid>")
@login_required
def update_supplier(sid):
    try:
        s = parse_supplier(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    s["id"] = sid
    models.execute("UPDATE suppliers SET name=%(name)s,email=%(email)s,phone=%(phone)s,"
                   "address=%(address)s WHERE id=%(id)s", s)
    return jsonify({"message": "Supplier updated"})


@api_bp.delete("/suppliers/<int:sid>")
@login_required
@admin_required
def delete_supplier(sid):
    try:
        models.execute("DELETE FROM suppliers WHERE id=%s", (sid,))
    except mysql.connector.Error:
        return jsonify({"error": "Supplier has orders and cannot be deleted"}), 409
    return jsonify({"message": "Supplier deleted"})


# ---------- purchase orders ----------
@api_bp.get("/orders")
@login_required
def list_orders():
    status = request.args.get("status")
    sql = ("SELECT o.id, o.status, o.total, o.created_at, s.name AS supplier, "
           "(SELECT COUNT(*) FROM order_items i WHERE i.order_id=o.id) AS item_count "
           "FROM orders o JOIN suppliers s ON s.id=o.supplier_id")
    params = ()
    if status in ("pending", "received", "cancelled"):
        sql += " WHERE o.status=%s"
        params = (status,)
    return jsonify(clean(models.query(sql + " ORDER BY o.id DESC", params)))


@api_bp.get("/orders/<int:oid>")
@login_required
def get_order(oid):
    order = models.query("SELECT o.*, s.name AS supplier FROM orders o "
                         "JOIN suppliers s ON s.id=o.supplier_id WHERE o.id=%s", (oid,), one=True)
    if not order:
        return jsonify({"error": "Order not found"}), 404
    items = models.query("SELECT i.product_id, i.quantity, i.unit_cost, p.name, p.sku "
                         "FROM order_items i JOIN products p ON p.id=i.product_id WHERE i.order_id=%s", (oid,))
    result = clean(order)
    result["items"] = clean(items)
    return jsonify(result)


@api_bp.post("/orders")
@login_required
def create_order():
    data = request.get_json(silent=True) or {}
    try:
        supplier_id = number(data.get("supplier_id"), int, "Supplier")
        if not models.query("SELECT id FROM suppliers WHERE id=%s", (supplier_id,), one=True):
            raise ValueError("Please choose a valid supplier")
        raw_items = data.get("items") or []
        if not raw_items:
            raise ValueError("Add at least one product to the order")
        merged = {}  # same product twice -> add quantities
        for it in raw_items:
            pid = number(it.get("product_id"), int, "Product")
            qty = number(it.get("quantity"), int, "Quantity")
            cost = number(it.get("unit_cost"), float, "Unit cost")
            if qty <= 0:
                raise ValueError("Quantities must be greater than zero")
            if not models.query("SELECT id FROM products WHERE id=%s", (pid,), one=True):
                raise ValueError("One of the products no longer exists")
            if pid in merged:
                merged[pid][0] += qty
            else:
                merged[pid] = [qty, cost]
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    total = sum(q * c for q, c in merged.values())
    db = models.get_db()
    cur = db.cursor()
    try:
        cur.execute("INSERT INTO orders (supplier_id,total,user_id) VALUES (%s,%s,%s)",
                    (supplier_id, total, session["user_id"]))
        order_id = cur.lastrowid
        for pid, (qty, cost) in merged.items():
            cur.execute("INSERT INTO order_items (order_id,product_id,quantity,unit_cost) VALUES (%s,%s,%s,%s)",
                        (order_id, pid, qty, cost))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
    return jsonify({"message": "Order created", "id": order_id}), 201


@api_bp.post("/orders/<int:oid>/receive")
@login_required
def receive_order(oid):
    """Mark order received: adds every item to stock and logs stock-in movements."""
    db = models.get_db()
    cur = db.cursor(dictionary=True)
    try:
        cur.execute("SELECT id, status FROM orders WHERE id=%s FOR UPDATE", (oid,))
        order = cur.fetchone()
        if not order:
            db.rollback()
            return jsonify({"error": "Order not found"}), 404
        if order["status"] != "pending":
            db.rollback()
            return jsonify({"error": f"Order is already {order['status']}"}), 400
        cur.execute("SELECT product_id, quantity FROM order_items WHERE order_id=%s", (oid,))
        for item in cur.fetchall():
            cur.execute("UPDATE products SET quantity=quantity+%s WHERE id=%s",
                        (item["quantity"], item["product_id"]))
            cur.execute("INSERT INTO stock_movements (product_id,type,quantity,note,user_id) "
                        "VALUES (%s,'in',%s,%s,%s)",
                        (item["product_id"], item["quantity"], f"Received order #{oid}", session["user_id"]))
        cur.execute("UPDATE orders SET status='received' WHERE id=%s", (oid,))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
    return jsonify({"message": "Order received and stock updated"})


@api_bp.post("/orders/<int:oid>/cancel")
@login_required
def cancel_order(oid):
    order = models.query("SELECT status FROM orders WHERE id=%s", (oid,), one=True)
    if not order:
        return jsonify({"error": "Order not found"}), 404
    if order["status"] != "pending":
        return jsonify({"error": f"Order is already {order['status']}"}), 400
    models.execute("UPDATE orders SET status='cancelled' WHERE id=%s", (oid,))
    return jsonify({"message": "Order cancelled"})
