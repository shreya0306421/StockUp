"""Registration, login, logout (session based) + login_required decorator."""
import re
from functools import wraps
from flask import Blueprint, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from backend import models

auth_bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def login_required(view):
    """Protect pages (redirect to login) and APIs (401 JSON)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("pages.login"))
        return view(*args, **kwargs)
    return wrapped


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(name) < 2:
        return jsonify({"error": "Name must be at least 2 characters"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Enter a valid email address"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if models.get_user_by_email(email):
        return jsonify({"error": "Email is already registered"}), 409

    # First registered user becomes the admin.
    role = "admin" if models.count_users() == 0 else "staff"
    user_id = models.create_user(name, email, generate_password_hash(password), role)
    session["user_id"] = user_id
    return jsonify({"message": "Account created", "redirect": "/dashboard"}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = models.get_user_by_email(email)
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    session.clear()
    session["user_id"] = user["id"]
    return jsonify({"message": "Logged in", "redirect": "/dashboard"})


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out", "redirect": "/login"})


@auth_bp.get("/me")
@login_required
def me():
    return jsonify(models.get_user_by_id(session["user_id"]))


def admin_required(view):
    """Only admins may call this endpoint (use together with login_required)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = models.get_user_by_id(session.get("user_id"))
        if not user or user["role"] != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return view(*args, **kwargs)
    return wrapped
