from flask import Blueprint, request, jsonify, render_template
from backend.services.conflict_service import ConflictService
from engines.engine4_se_web import MonitoringEngine
from backend.auth_utils import login_required, admin_required

conflict_bp = Blueprint("conflict_bp", __name__)

@conflict_bp.route("/api/conflicts", methods=["GET"])
@conflict_bp.route("/conflicts", methods=["GET"])
@admin_required
def get_conflicts_endpoint():
    """
    GET /api/conflicts & GET /conflicts
    Engine 4 – Conflict Detection & Live Grid Monitoring Engine.
    Returns live anomalies: charger hardware faults, grid overloads, and double bookings.
    If requested from a browser accepting HTML (and without ?format=json), renders the UI template.
    """
    # Check if request is asking for HTML page view
    wants_html = request.accept_mimetypes["text/html"] > request.accept_mimetypes["application/json"]
    if wants_html and request.args.get("format") != "json":
        return render_template("conflicts.html")

    try:
        data = MonitoringEngine.detect_all_conflicts()
        return jsonify({
            "status": "success",
            "data": data
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error running conflict detection scan: {str(e)}"
        }), 500


@conflict_bp.route("/api/conflicts/summary", methods=["GET"])
@admin_required
def get_conflicts_summary():
    """
    GET /api/conflicts/summary
    Returns quick KPI metrics for headers, badges, and dashboard widgets.
    """
    try:
        report = MonitoringEngine.detect_all_conflicts()
        return jsonify({
            "status": "success",
            "system_status": report["system_status"],
            "summary": report["summary"]
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@conflict_bp.route("/api/conflicts/audit-logs", methods=["GET"])
@admin_required
def get_conflict_audit_logs():
    """
    GET /api/conflicts/audit-logs
    Returns latest conflict and fault events from audit_logs.
    """
    limit = request.args.get("limit", 20)
    try:
        limit_val = int(limit) if str(limit).isdigit() else 20
        logs = ConflictService.get_conflict_audit_logs(limit=limit_val)
        return jsonify({
            "status": "success",
            "count": len(logs),
            "logs": logs
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@conflict_bp.route("/api/conflicts/simulate-fault", methods=["POST"])
@login_required
@admin_required
def simulate_fault_endpoint():
    """
    POST /api/conflicts/simulate-fault (Admin Only)
    Simulates physical hardware failure or communication loss on a charger.
    """
    data = request.get_json() or {}
    charger_id = data.get("charger_id")
    fault_code = data.get("fault_code", "ERR_CONN_TIMEOUT")
    notes = data.get("notes")

    if not charger_id:
        return jsonify({"status": "error", "message": "charger_id is required."}), 400

    try:
        result = ConflictService.simulate_charger_fault(
            charger_id=int(charger_id),
            fault_code=fault_code,
            notes=notes
        )
        return jsonify(result), 200

    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": f"Fault simulation failed: {str(e)}"}), 500


@conflict_bp.route("/api/conflicts/resolve-fault", methods=["POST"])
@login_required
@admin_required
def resolve_fault_endpoint():
    """
    POST /api/conflicts/resolve-fault (Admin Only)
    Restores a faulty charger to AVAILABLE status.
    """
    data = request.get_json() or {}
    charger_id = data.get("charger_id")

    if not charger_id:
        return jsonify({"status": "error", "message": "charger_id is required."}), 400

    try:
        result = ConflictService.resolve_charger_fault(int(charger_id))
        return jsonify(result), 200

    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error resolving fault: {str(e)}"}), 500


@conflict_bp.route("/api/conflicts/simulate-overload", methods=["POST"])
@login_required
@admin_required
def simulate_overload_endpoint():
    """
    POST /api/conflicts/simulate-overload (Admin Only)
    Simulates station grid overload exceeding max capacity.
    """
    data = request.get_json() or {}
    station_id = data.get("station_id")
    overload_kw = data.get("overload_kw", 25.0)

    if not station_id:
        return jsonify({"status": "error", "message": "station_id is required."}), 400

    try:
        result = ConflictService.simulate_grid_overload(
            station_id=int(station_id),
            overload_kw=float(overload_kw)
        )
        return jsonify(result), 200

    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": f"Overload simulation failed: {str(e)}"}), 500


@conflict_bp.route("/api/conflicts/resolve-overload", methods=["POST"])
@login_required
@admin_required
def resolve_overload_endpoint():
    """
    POST /api/conflicts/resolve-overload (Admin Only)
    Restores station grid load to safe normal level.
    """
    data = request.get_json() or {}
    station_id = data.get("station_id")
    target_load_kw = data.get("target_load_kw", 0.0)

    if not station_id:
        return jsonify({"status": "error", "message": "station_id is required."}), 400

    try:
        result = ConflictService.resolve_grid_overload(
            station_id=int(station_id),
            target_load_kw=float(target_load_kw)
        )
        return jsonify(result), 200

    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error resolving overload: {str(e)}"}), 500
