from flask import Blueprint, render_template, session, redirect, url_for, request
from backend.auth_utils import login_required, admin_required

page_bp = Blueprint("page_bp", __name__)

@page_bp.route("/", methods=["GET"])
def index():
    """System overview and architecture landing page."""
    return render_template("index.html")

@page_bp.route("/admin/login", methods=["GET"])
def admin_login_page():
    """Dedicated Admin Portal authentication page."""
    if "user_id" in session:
        if session.get("user_role") == "ADMIN":
            return redirect(url_for("page_bp.admin_dashboard"))
        return redirect(url_for("page_bp.user_dashboard"))
    return render_template("login.html", portal="admin")

@page_bp.route("/login", methods=["GET"])
def login_page():
    """User authentication page with role portal selection."""
    portal = request.args.get("portal", request.args.get("role", "driver")).lower()
    # Redirect already logged-in users to their respective dashboard
    if "user_id" in session:
        if session.get("user_role") == "ADMIN":
            return redirect(url_for("page_bp.admin_dashboard"))
        return redirect(url_for("page_bp.user_dashboard"))
    return render_template("login.html", portal=portal)

@page_bp.route("/register", methods=["GET"])
def register_page():
    """User signup page."""
    if "user_id" in session:
        return redirect(url_for("page_bp.user_dashboard"))
    return render_template("register.html")

@page_bp.route("/admin/dashboard", methods=["GET"])
@admin_required
def admin_dashboard():
    """Administrative monitoring & stats dashboard (Protected: Admin only)."""
    return render_template("admin_dashboard.html")

@page_bp.route("/dashboard", methods=["GET"])
@page_bp.route("/user/dashboard", methods=["GET"])
@login_required
def user_dashboard():
    """Driver portal and vehicle status dashboard (Protected: Drivers only)."""
    if session.get("user_role") == "ADMIN":
        return redirect(url_for("page_bp.admin_dashboard"))
    return render_template("user_dashboard.html")

@page_bp.route("/vehicles/register", methods=["GET"])
@login_required
def register_vehicle():
    """EV specifications and emergency flag registration (Protected: Logged in users)."""
    return render_template("register_vehicle.html")

@page_bp.route("/stations", methods=["GET"])
def stations_page():
    """Charging station hubs directory with grid power limits."""
    return render_template("stations.html")

@page_bp.route("/chargers", methods=["GET"])
def chargers_page():
    """Hardware charger availability matrix."""
    return render_template("chargers.html")

@page_bp.route("/book", methods=["GET"])
@login_required
def book_slot_page():
    """Intelligent slot scheduling form (Protected)."""
    return render_template("book_slot.html")

@page_bp.route("/queue", methods=["GET"])
@login_required
def queue_page():
    """Live FIFO waiting queue & emergency priority dispatcher."""
    return render_template("waiting_queue.html")

@page_bp.route("/bookings/history", methods=["GET"])
@login_required
def booking_history():
    """Driver charging session records & status (Protected)."""
    return render_template("booking_history.html")

@page_bp.route("/recovery", methods=["GET"])
@admin_required
def recovery_page():
    """Automatic recovery and rescheduling pipeline."""
    return render_template("recovery.html")

@page_bp.route("/audit-logs", methods=["GET"])
@admin_required
def audit_logs_page():
    """System immutable audit trail view."""
    return render_template("audit_logs.html")
