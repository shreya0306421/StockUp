"""Sales analytics & reports: summary cards, trends, top products, categories, CSV export."""
import csv
import io
from datetime import date, timedelta
from flask import Blueprint, request, jsonify, Response
from backend import models
from backend.auth import login_required
from backend.inventory import clean

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")


def get_range():
    """Read ?days=7|30|90 (default 30). Returns (start_date, end_date_exclusive, days)."""
    try:
        days = int(request.args.get("days", 30))
    except ValueError:
        days = 30
    days = min(max(days, 1), 365)
    today = date.today()
    return today - timedelta(days=days - 1), today + timedelta(days=1), days


def fill_days(start, days, data, keys):
    """Return one row per calendar day (zeros for days without data) so charts have no gaps."""
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        row = data.get(d, {})
        out.append({"date": d.isoformat(), **{k: float(row.get(k, 0) or 0) for k in keys}})
    return out


def pct_change(current, previous):
    return None if not previous else round((current - previous) / previous * 100, 1)


SUMMARY_SQL = (
    "SELECT COALESCE(SUM(s.quantity*s.unit_price),0) AS revenue, COALESCE(SUM(s.quantity),0) AS units, "
    "COALESCE(SUM(s.quantity*(s.unit_price-p.cost_price)),0) AS profit, COUNT(*) AS transactions "
    "FROM sales s JOIN products p ON p.id=s.product_id WHERE s.sold_at >= %s AND s.sold_at < %s")


@analytics_bp.get("/summary")
@login_required
def summary():
    start, end, days = get_range()
    cur = clean(models.query(SUMMARY_SQL, (start, end), one=True))
    prev = clean(models.query(SUMMARY_SQL, (start - timedelta(days=days), start), one=True))
    return jsonify({
        "days": days, **cur,
        "revenue_change": pct_change(cur["revenue"], prev["revenue"]),
        "profit_change": pct_change(cur["profit"], prev["profit"]),
        "units_change": pct_change(cur["units"], prev["units"]),
    })


@analytics_bp.get("/sales-trend")
@login_required
def sales_trend():
    start, end, days = get_range()
    rows = models.query(
        "SELECT DATE(sold_at) AS d, SUM(quantity*unit_price) AS revenue, SUM(quantity) AS units "
        "FROM sales WHERE sold_at >= %s AND sold_at < %s GROUP BY DATE(sold_at)", (start, end))
    data = {r["d"]: r for r in rows}
    return jsonify(fill_days(start, days, data, ["revenue", "units"]))


@analytics_bp.get("/top-products")
@login_required
def top_products():
    start, end, _ = get_range()
    limit = min(max(request.args.get("limit", 5, type=int), 1), 20)
    rows = models.query(
        "SELECT p.name, SUM(s.quantity) AS units, SUM(s.quantity*s.unit_price) AS revenue "
        "FROM sales s JOIN products p ON p.id=s.product_id WHERE s.sold_at >= %s AND s.sold_at < %s "
        "GROUP BY p.id, p.name ORDER BY revenue DESC LIMIT %s", (start, end, limit))
    return jsonify(clean(rows))


@analytics_bp.get("/by-category")
@login_required
def by_category():
    start, end, _ = get_range()
    rows = models.query(
        "SELECT COALESCE(p.category,'Uncategorized') AS category, SUM(s.quantity*s.unit_price) AS revenue "
        "FROM sales s JOIN products p ON p.id=s.product_id WHERE s.sold_at >= %s AND s.sold_at < %s "
        "GROUP BY category ORDER BY revenue DESC", (start, end))
    return jsonify(clean(rows))


@analytics_bp.get("/movements-trend")
@login_required
def movements_trend():
    start, end, days = get_range()
    rows = models.query(
        "SELECT DATE(created_at) AS d, SUM(CASE WHEN type='in' THEN quantity ELSE 0 END) AS stock_in, "
        "SUM(CASE WHEN type='out' THEN quantity ELSE 0 END) AS stock_out "
        "FROM stock_movements WHERE created_at >= %s AND created_at < %s GROUP BY DATE(created_at)", (start, end))
    data = {r["d"]: r for r in rows}
    return jsonify(fill_days(start, days, data, ["stock_in", "stock_out"]))


@analytics_bp.get("/export.csv")
@login_required
def export_csv():
    start, end, days = get_range()
    rows = models.query(
        "SELECT DATE(s.sold_at) AS day, p.sku, p.name, COALESCE(p.category,'') AS category, "
        "s.quantity, s.unit_price, (s.quantity*s.unit_price) AS revenue "
        "FROM sales s JOIN products p ON p.id=s.product_id WHERE s.sold_at >= %s AND s.sold_at < %s "
        "ORDER BY s.sold_at", (start, end))
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "SKU", "Product", "Category", "Quantity", "Unit price", "Revenue"])
    for r in rows:
        writer.writerow([r["day"], r["sku"], r["name"], r["category"], r["quantity"], r["unit_price"], r["revenue"]])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=sales_report_{days}d.csv"})
