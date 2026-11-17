from flask import Blueprint, jsonify, session
from engines.engine4_se_web import MonitoringEngine
from backend.auth_utils import login_required, admin_required

dashboard_bp = Blueprint("dashboard_bp", __name__)

@dashboard_bp.route("/api/dashboard/admin", methods=["GET"])
@login_required
@admin_required
def admin_dashboard_api():
    """
    GET /api/dashboard/admin
    Unified operational intelligence for administrators across all 4 engineering engines.
    """
    try:
        metrics = MonitoringEngine.get_admin_dashboard_metrics()
        return jsonify({
            "status": "success",
            "data": metrics
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error gathering admin dashboard metrics: {str(e)}"
        }), 500


@dashboard_bp.route("/api/dashboard/user", methods=["GET"])
@login_required
def user_dashboard_api():
    """
    GET /api/dashboard/user
    Personalized portal telemetry for the logged-in EV driver.
    """
    user_id = session.get("user_id")
    try:
        metrics = MonitoringEngine.get_driver_dashboard_metrics(user_id)
        return jsonify({
            "status": "success",
            "data": metrics
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error gathering user dashboard metrics: {str(e)}"
        }), 500
