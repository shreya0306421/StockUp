"""Database layer: one MySQL connection per request + small helper functions."""
import mysql.connector
from flask import g
from config import Config


def get_db():
    if "db" not in g:
        g.db = mysql.connector.connect(
            host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
            password=Config.DB_PASSWORD, database=Config.DB_NAME,
        )
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None and db.is_connected():
        db.close()


def query(sql, params=(), one=False):
    """Run a SELECT. Returns list of dicts, or a single dict when one=True."""
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE. Returns the new row id (for inserts)."""
    db = get_db()
    cur = db.cursor()
    cur.execute(sql, params)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


# ---------- Users ----------
def create_user(name, email, password_hash, role="staff"):
    return execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (%s,%s,%s,%s)",
        (name, email, password_hash, role),
    )


def get_user_by_email(email):
    return query("SELECT * FROM users WHERE email=%s", (email,), one=True)


def get_user_by_id(user_id):
    return query("SELECT id, name, email, role FROM users WHERE id=%s", (user_id,), one=True)


def count_users():
    return query("SELECT COUNT(*) AS c FROM users", one=True)["c"]
