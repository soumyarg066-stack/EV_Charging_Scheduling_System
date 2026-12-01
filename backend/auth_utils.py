from functools import wraps
import mysql.connector
from flask import current_app, g, session, jsonify, request, redirect, url_for
from backend.database import get_db_connection


def _get_account_role(user_id):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT role FROM users WHERE id = %s", (user_id,))
        account = cursor.fetchone()
        return account["role"] if account else None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


def _load_current_user_role():
    if getattr(g, "_account_role_loaded", False):
        return g.current_user_role

    role = _get_account_role(session["user_id"])
    g._account_role_loaded = True
    g.current_user_role = role
    if role is None:
        session.clear()
    else:
        session["user_role"] = role
    return role


def _database_unavailable_response():
    current_app.logger.exception("Unable to verify the authenticated account role.")
    if request.path.startswith("/api/"):
        return jsonify({
            "status": "error",
            "message": "Account authorization is temporarily unavailable."
        }), 503
    return "Account authorization is temporarily unavailable.", 503


def login_required(f):
    """
    Decorator to protect routes requiring an authenticated user session.
    Returns 401 JSON for API requests or redirects to login page for browser navigation.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            # Check if this is an API request
            if request.path.startswith("/api/") or request.path == "/schedule":
                return jsonify({
                    "status": "error",
                    "message": "Authentication required. Please sign in to access this resource."
                }), 401
            # For web pages, redirect to login with return target
            return redirect(url_for("page_bp.login_page", next=request.path))

        try:
            role = _load_current_user_role()
        except (mysql.connector.Error, RuntimeError):
            return _database_unavailable_response()
        if role is None:
            if request.path.startswith("/api/") or request.path == "/schedule":
                return jsonify({
                    "status": "error",
                    "message": "Authentication required."
                }), 401
            return redirect(url_for("page_bp.login_page", next=request.path))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """
    Decorator to protect routes restricted to administrators.
    Requires user to be logged in with role == 'ADMIN'.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({
                    "status": "error",
                    "message": "Authentication required."
                }), 401
            return redirect(url_for("page_bp.admin_login_page", next=request.path))

        try:
            role = _load_current_user_role()
        except (mysql.connector.Error, RuntimeError):
            return _database_unavailable_response()

        if role is None:
            if request.path.startswith("/api/"):
                return jsonify({
                    "status": "error",
                    "message": "Authentication required."
                }), 401
            return redirect(url_for("page_bp.login_page", next=request.path))

        if role != "ADMIN":
            if request.path.startswith("/api/"):
                return jsonify({
                    "status": "error",
                    "message": "Access denied. Administrator privileges required."
                }), 403
            return redirect(url_for("page_bp.user_dashboard"))
        return f(*args, **kwargs)
    return decorated_function
