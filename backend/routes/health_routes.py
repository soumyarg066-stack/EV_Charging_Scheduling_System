from flask import Blueprint, jsonify
from backend.database import check_db_health
from backend.auth_utils import admin_required

# Create blueprint for health and diagnostic routes
health_bp = Blueprint("health_bp", __name__)

@health_bp.route("/api/health", methods=["GET"])
def health_check():
    """
    Basic application health check.
    Returns status 200 if Flask server is responsive.
    """
    return jsonify({
        "status": "success",
        "service": "EV Charging Scheduling System API",
        "message": "Flask backend is running successfully!"
    }), 200

@health_bp.route("/api/db-check", methods=["GET"])
@admin_required
def db_check():
    """
    Database connection verification endpoint.
    Tests communication with XAMPP MySQL and inspects database tables.
    """
    result = check_db_health()
    if result.get("status") == "connected":
        return jsonify({
            "status": "success",
            "message": "Connected to MySQL database successfully!",
            "database": result["database"],
            "mysql_version": result["version"],
            "tables_count": result["tables_count"],
            "tables": result["tables"]
        }), 200
    else:
        return jsonify({
            "status": "error",
            "message": "Failed to connect to MySQL database.",
            "error": result.get("message")
        }), 500
