
# StockUp – AI-Powered Stock & Inventory Management

Flask + MySQL + HTML/CSS/JS.

## Setup
1. `python -m venv venv` then activate it (`venv\Scripts\activate` on Windows, `source venv/bin/activate` on Mac/Linux)
2. `pip install -r requirements.txt`
3. Create the database: `mysql -u root -p < schema.sql`
4. Copy `.env.example` to `.env` and fill in your MySQL password and a random SECRET_KEY
5. `python app.py` and open http://127.0.0.1:5000

The first account you register becomes the admin.

## Build progress
- [x] Step 1: Project structure, config, full DB schema, registration/login/logout
- [x] Step 2: Products CRUD, stock-in/out, low-stock alerts, dashboard stats
- [x] Step 3: Suppliers and purchase orders (receiving an order adds stock)
- [x] Step 4: Analytics, reports, charts, AI demand forecasting

## Reports & AI forecasting
Open **Reports** for sales charts, CSV export, per-product demand forecasts and stock-out predictions.
Forecasts need real sales history: every **Stock out** with "Count as a sale" ticked is recorded in the `sales` table.
- 7-13 days of history: 7-day average
- 14+ days: scikit-learn linear regression (trend + day-of-week pattern)
- Under 7 days: the app tells you there is not enough data

### Optional: try the forecast right away with demo data
This creates 60 days of fake sales for the product with id 1 (it does not change stock). Remove it later with
`DELETE FROM sales WHERE product_id = 1;`
```sql
USE stockup;
INSERT INTO sales (product_id, quantity, unit_price, sold_at)
SELECT 1, 2 + FLOOR(RAND()*5) + IF(DAYOFWEEK(d) IN (1,7), 3, 0),
       (SELECT price FROM products WHERE id = 1), d
FROM (WITH RECURSIVE days AS (
        SELECT CURDATE() - INTERVAL 59 DAY AS d
        UNION ALL SELECT d + INTERVAL 1 DAY FROM days WHERE d < CURDATE() - INTERVAL 1 DAY)
      SELECT d FROM days) t;
```

