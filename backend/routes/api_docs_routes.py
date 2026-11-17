import json
import os
from flask import Blueprint, jsonify, render_template, request, send_file
from backend.database import get_db_connection
from backend.auth_utils import admin_required

api_docs_bp = Blueprint("api_docs_bp", __name__)

OPENAPI_SPEC_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "docs", "openapi.yaml")
)
with open(OPENAPI_SPEC_PATH, encoding="utf-8") as spec_file:
    OPENAPI_SPEC = json.load(spec_file)


@api_docs_bp.route("/api/openapi.json", methods=["GET"])
def openapi_json():
    """Returns the complete OpenAPI 3.0 specification as JSON."""
    return jsonify(OPENAPI_SPEC)


@api_docs_bp.route("/api/openapi.yaml", methods=["GET"])
def openapi_yaml():
    """Returns the OpenAPI specification as a YAML-compatible document."""
    return send_file(OPENAPI_SPEC_PATH, mimetype="application/yaml")


@api_docs_bp.route("/docs", methods=["GET"])
@api_docs_bp.route("/api/docs", methods=["GET"])
def docs_page():
    """Renders the API documentation page."""
    return render_template("api_docs.html", spec=OPENAPI_SPEC)


@api_docs_bp.route("/api/audit-logs", methods=["GET"])
@admin_required
def get_audit_logs_api():
    """Returns audit records filtered by event type, severity, station, and limit."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        event_type = request.args.get("event_type")
        severity = request.args.get("severity")
        station_id = request.args.get("station_id")
        limit = request.args.get("limit", 50)

        query = """
            SELECT a.id, a.event_type, a.severity, a.user_id, a.station_id,
                   a.charger_id, a.booking_id, a.description, a.metadata_json, a.created_at,
                   u.full_name AS user_name, s.station_name, c.charger_identifier,
                   b.booking_reference
            FROM audit_logs a
            LEFT JOIN users u ON a.user_id = u.id
            LEFT JOIN stations s ON a.station_id = s.id
            LEFT JOIN chargers c ON a.charger_id = c.id
            LEFT JOIN bookings b ON a.booking_id = b.id
            WHERE 1=1
        """
        params = []
        if event_type:
            query += " AND a.event_type = %s"
            params.append(event_type.upper())
        if severity:
            query += " AND a.severity = %s"
            params.append(severity.upper())
        if station_id and str(station_id).isdigit():
            query += " AND a.station_id = %s"
            params.append(int(station_id))

        query += " ORDER BY a.id DESC LIMIT %s"
        params.append(int(limit) if str(limit).isdigit() else 50)

        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        for row in rows:
            if row.get("created_at"):
                row["created_at"] = str(row["created_at"])

        return jsonify({"status": "success", "count": len(rows), "logs": rows}), 200
    except Exception as error:
        return jsonify({
            "status": "error",
            "message": f"Error fetching audit logs: {error}"
        }), 500
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
