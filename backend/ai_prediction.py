"""AI demand forecasting & stock predictions.

How it works (simple on purpose):
1. Build a daily sales series for each product, starting at its first sale (max 90 days).
2. Not enough history (< 7 days)   -> no forecast, we say so honestly.
   7-13 days of history            -> average of the last 7 days.
   14+ days of history             -> scikit-learn LinearRegression on
                                      [day number (trend) + day-of-week (seasonality)].
3. From the forecast we calculate days until stock-out and a suggested reorder
   quantity that covers the next COVER_DAYS days.
"""
import math
from datetime import date, timedelta
import numpy as np
from sklearn.linear_model import LinearRegression
from flask import Blueprint, request, jsonify
from backend import models
from backend.auth import login_required

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

HISTORY_DAYS = 90      # how much sales history the model looks at
MIN_DAYS = 7           # below this: not enough data
MODEL_DAYS = 14        # from this many days: use regression
COVER_DAYS = 30        # reorder suggestion covers this many days of demand
RISK_ORDER = {"critical": 0, "warning": 1, "ok": 2, "no-data": 3}


# ---------- data ----------
def load_sales(product_id=None):
    """Return {product_id: {date: units_sold}} for the history window."""
    start = date.today() - timedelta(days=HISTORY_DAYS - 1)
    sql = "SELECT product_id, DATE(sold_at) AS d, SUM(quantity) AS q FROM sales WHERE sold_at >= %s"
    params = [start]
    if product_id:
        sql += " AND product_id=%s"
        params.append(product_id)
    result = {}
    for r in models.query(sql + " GROUP BY product_id, DATE(sold_at)", tuple(params)):
        result.setdefault(r["product_id"], {})[r["d"]] = float(r["q"])
    return result


def build_series(by_day):
    """Daily units sold from the first sale until yesterday (zeros on quiet days).
    Today is left out because the day is not finished and would pull the average down."""
    yesterday = date.today() - timedelta(days=1)
    by_day = {d: q for d, q in by_day.items() if d <= yesterday}
    if not by_day:
        return None, []
    first = max(min(by_day), date.today() - timedelta(days=HISTORY_DAYS - 1))
    n = (yesterday - first).days + 1
    return first, [by_day.get(first + timedelta(days=i), 0.0) for i in range(n)]


# ---------- model ----------
def features(first, t):
    weekday = (first + timedelta(days=t)).weekday()
    return [t] + [1 if weekday == k else 0 for k in range(6)]   # 6 dummies, Sunday is the baseline


def forecast_series(y, first, horizon):
    """Returns (method, predictions, mean_abs_error)."""
    n = len(y)
    if n < MIN_DAYS:
        return "insufficient", [], None
    if n < MODEL_DAYS:
        avg = float(np.mean(y[-7:]))
        return "moving-average", [avg] * horizon, None
    X = np.array([features(first, t) for t in range(n)])
    model = LinearRegression().fit(X, np.array(y))
    mae = float(np.mean(np.abs(model.predict(X) - np.array(y))))
    future = np.array([features(first, t) for t in range(n, n + horizon)])
    cap = 2 * max(y)   # guard against runaway trends
    preds = np.clip(model.predict(future), 0, cap)
    return "linear-regression", [float(v) for v in preds], mae


def predict_product(prod, by_day, horizon):
    first, y = build_series(by_day)
    method, preds, mae = forecast_series(y, first, horizon) if y else ("insufficient", [], None)
    result = {"method": method, "history_days": len(y), "mae": None if mae is None else round(mae, 2),
              "forecast": [round(p, 2) for p in preds]}
    if not preds:
        result.update(avg_daily=None, total_demand=None, days_left=None, suggested_reorder=None, risk="no-data")
        return result
    avg = sum(preds) / horizon
    qty = prod["quantity"]
    days_left = None if avg < 0.01 else qty / avg
    if qty == 0 and avg >= 0.01:
        risk = "critical"
    elif days_left is None:
        risk = "ok"
    elif days_left <= 7:
        risk = "critical"
    elif days_left <= 14:
        risk = "warning"
    else:
        risk = "ok"
    result.update(avg_daily=round(avg, 2), total_demand=round(sum(preds)),
                  days_left=None if days_left is None else round(days_left, 1),
                  suggested_reorder=max(0, math.ceil(avg * COVER_DAYS) - qty), risk=risk)
    return result


def get_horizon():
    return min(max(request.args.get("days", 14, type=int), 7), 60)


# ---------- API ----------
@ai_bp.get("/forecast/<int:pid>")
@login_required
def forecast(pid):
    prod = models.query("SELECT id, sku, name, quantity, reorder_level FROM products WHERE id=%s", (pid,), one=True)
    if not prod:
        return jsonify({"error": "Product not found"}), 404
    horizon = get_horizon()
    by_day = load_sales(pid).get(pid, {})
    pred = predict_product(prod, by_day, horizon)
    today = date.today()
    hist_dates = [today - timedelta(days=i) for i in range(29, -1, -1)]
    return jsonify({
        "product": prod, "horizon": horizon, **pred,
        "history": {"dates": [d.isoformat() for d in hist_dates], "values": [by_day.get(d, 0.0) for d in hist_dates]},
        "forecast_dates": [(today + timedelta(days=i + 1)).isoformat() for i in range(len(pred["forecast"]))],
        "message": "Not enough sales history yet - at least 7 days of sales are needed." if pred["method"] == "insufficient" else None,
    })


@ai_bp.get("/predictions")
@login_required
def predictions():
    horizon = get_horizon()
    sales = load_sales()
    only_risky = request.args.get("only_risky") == "1"
    limit = request.args.get("limit", type=int)
    rows = []
    for prod in models.query("SELECT id, sku, name, quantity, reorder_level FROM products"):
        p = predict_product(prod, sales.get(prod["id"], {}), horizon)
        if only_risky and p["risk"] not in ("critical", "warning"):
            continue
        rows.append({**prod, "method": p["method"], "avg_daily": p["avg_daily"], "days_left": p["days_left"],
                     "suggested_reorder": p["suggested_reorder"], "risk": p["risk"]})
    rows.sort(key=lambda r: (RISK_ORDER[r["risk"]], r["days_left"] if r["days_left"] is not None else 9999))
    return jsonify(rows[:limit] if limit else rows)
