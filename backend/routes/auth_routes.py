import re
import mysql.connector
from flask import Blueprint, current_app, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from backend.database import get_db_connection
from backend.auth_utils import login_required

auth_bp = Blueprint("auth_bp", __name__)

EMAIL_REGEX = r"^[^@]+@[^@]+\.[^@]+$"

@auth_bp.route("/api/auth/register", methods=["POST"])
def register():
    """
    User Registration API.
    Hashes password securely with Werkzeug and stores new driver record in MySQL users table.
    Guarantees public registrations cannot assign themselves the ADMIN role.
    """
    data = request.get_json() or {}
    
    full_name = data.get("full_name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    confirm_password = data.get("confirm_password", "")
    phone = data.get("phone", "").strip() or None

    # 1. Validation checks
    if not full_name:
        return jsonify({"status": "error", "message": "Full name is required."}), 400
    if not email or not re.match(EMAIL_REGEX, email):
        return jsonify({"status": "error", "message": "A valid email address is required."}), 400
    if not password:
        return jsonify({"status": "error", "message": "Password is required."}), 400
    if len(password) < 6:
        return jsonify({"status": "error", "message": "Password must be at least 6 characters long."}), 400
    if password != confirm_password:
        return jsonify({"status": "error", "message": "Passwords do not match."}), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 2. Check if email already exists
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        existing_user = cursor.fetchone()
        if existing_user:
            return jsonify({
                "status": "error",
                "message": "An account with this email address already exists. Please sign in."
            }), 409

        # 3. Secure password hashing (Werkzeug scrypt/pbkdf2)
        password_hash = generate_password_hash(password)

        # 4. Insert into database (Enforcing role='DRIVER' for public signup)
        insert_sql = """
            INSERT INTO users (full_name, email, password_hash, phone, role)
            VALUES (%s, %s, %s, %s, 'DRIVER')
        """
        cursor.execute(insert_sql, (full_name, email, password_hash, phone))
        new_user_id = cursor.lastrowid

        return jsonify({
            "status": "success",
            "message": "Registration successful! You can now sign in.",
            "user": {
                "id": new_user_id,
                "full_name": full_name,
                "email": email,
                "role": "DRIVER"
            }
        }), 201

    except Exception:
        current_app.logger.exception("Registration failed because the database is unavailable.")
        return jsonify({
            "status": "error",
            "message": "Registration is temporarily unavailable. Please try again later."
        }), 503
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    """
    User Login API.
    Verifies hashed password and initiates secure session cookie.
    """
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"status": "error", "message": "Both email and password are required."}), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT id, full_name, email, password_hash, phone, role FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({
                "status": "error",
                "message": "Invalid email or password. Please try again."
            }), 401

        # Strict portal role isolation: prevent drivers from logging into admin portal and vice versa
        requested_portal = (data.get("portal") or data.get("role") or "").strip().upper()
        if requested_portal == "ADMIN" and user["role"] != "ADMIN":
            return jsonify({
                "status": "error",
                "message": "Access Denied: Only administrators can log in to the Admin Portal. Drivers must use the Driver Portal."
            }), 403

        if requested_portal == "DRIVER" and user["role"] != "DRIVER":
            return jsonify({
                "status": "error",
                "message": "Access Denied: Administrator accounts cannot log in to the Driver Portal. Please use the Admin Portal."
            }), 403

        # Clear any prior session and create new authenticated session
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_email"] = user["email"]
        session["user_role"] = user["role"]
        session.permanent = True

        # Determine redirect target based on role
        redirect_url = "/admin/dashboard" if user["role"] == "ADMIN" else "/user/dashboard"

        return jsonify({
            "status": "success",
            "message": f"Welcome back, {user['full_name']}!",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "role": user["role"]
            },
            "redirect_url": redirect_url
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error during login: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@auth_bp.route("/api/auth/logout", methods=["POST"])
def api_logout():
    """Clears the session cookie and logs out the active user."""
    session.clear()
    return jsonify({
        "status": "success",
        "message": "Logged out successfully."
    }), 200


@auth_bp.route("/logout", methods=["GET"])
def web_logout():
    """Web route to log out from navigation bar and redirect to login page."""
    session.clear()
    return redirect(url_for("page_bp.login_page"))


@auth_bp.route("/api/auth/me", methods=["GET"])
@login_required
def get_current_user():
    """
    Returns profile information of the currently authenticated user.
    Never exposes password_hash.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT id, full_name, email, phone, role, created_at FROM users WHERE id = %s",
            (session["user_id"],)
        )
        user = cursor.fetchone()

        if not user:
            session.clear()
            return jsonify({"status": "error", "message": "User session expired or not found."}), 401

        # Format ISO timestamp
        if user.get("created_at"):
            user["created_at"] = user["created_at"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({
            "status": "success",
            "user": user
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error fetching user profile: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@auth_bp.route("/api/auth/profile", methods=["PUT"])
@login_required
def update_profile():
    """
    Update profile details (full_name and phone) for the authenticated user.
    Ensures drivers can maintain their mobile contact number for SMS notifications.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "A JSON object is required."}), 400

    user_id = session.get("user_id")
    full_name = data.get("full_name")
    phone = data.get("phone")

    new_phone_to_set = None
    update_phone_field = False
    if "phone" in data:
        update_phone_field = True
        if phone is None or (isinstance(phone, str) and not phone.strip()):
            new_phone_to_set = None
        elif isinstance(phone, str):
            cleaned_digits = "".join(filter(str.isdigit, phone))
            if len(cleaned_digits) < 7 or len(cleaned_digits) > 15:
                return jsonify({
                    "status": "error",
                    "message": "Phone number must contain between 7 and 15 digits."
                }), 400
            new_phone_to_set = phone.strip()
        else:
            return jsonify({
                "status": "error",
                "message": "Phone number must be a string."
            }), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, full_name, phone FROM users WHERE id = %s FOR UPDATE", (user_id,))
        user = cursor.fetchone()
        if not user:
            return jsonify({"status": "error", "message": "User not found."}), 404

        new_full_name = full_name.strip() if isinstance(full_name, str) and full_name.strip() else user["full_name"]
        final_phone = new_phone_to_set if update_phone_field else user["phone"]

        cursor.execute(
            "UPDATE users SET full_name = %s, phone = %s WHERE id = %s",
            (new_full_name, final_phone, user_id),
        )
        conn.commit()

        session["user_name"] = new_full_name

        return jsonify({
            "status": "success",
            "message": "Profile updated successfully.",
            "user": {
                "id": user_id,
                "full_name": new_full_name,
                "phone": final_phone
            }
        }), 200

    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"status": "error", "message": f"Error updating profile: {str(e)}"}), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@auth_bp.route("/api/auth/change-password", methods=["POST"])
@login_required
def change_password():
    """Change the authenticated user's password after verifying the current one."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "A JSON object is required."}), 400

    current_password = data.get("current_password")
    new_password = data.get("new_password")
    confirm_password = data.get("confirm_password")
    if not all(isinstance(value, str) and value for value in (
        current_password, new_password, confirm_password
    )):
        return jsonify({
            "status": "error",
            "message": "Current password, new password, and confirmation are required."
        }), 400
    if len(new_password) < 12:
        return jsonify({
            "status": "error",
            "message": "The new password must be at least 12 characters long."
        }), 400
    if new_password != confirm_password:
        return jsonify({"status": "error", "message": "New passwords do not match."}), 400
    if new_password == current_password:
        return jsonify({
            "status": "error",
            "message": "The new password must differ from the current password."
        }), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT password_hash FROM users WHERE id = %s FOR UPDATE",
            (session["user_id"],),
        )
        user = cursor.fetchone()
        if not user or not check_password_hash(user["password_hash"], current_password):
            conn.rollback()
            return jsonify({
                "status": "error",
                "message": "Current password is incorrect."
            }), 400

        cursor.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (generate_password_hash(new_password), session["user_id"]),
        )
        conn.commit()
        session.clear()
        return jsonify({
            "status": "success",
            "message": "Password changed. Sign in again with your new password."
        }), 200
    except (mysql.connector.Error, RuntimeError):
        if conn:
            conn.rollback()
        current_app.logger.exception("Database failure while changing a password.")
        return jsonify({
            "status": "error",
            "message": "Password could not be changed because the database is unavailable."
        }), 503
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
