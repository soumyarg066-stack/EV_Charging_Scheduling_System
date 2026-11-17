from flask import Blueprint, request, jsonify
from backend.services.recovery_service import RecoveryService
from backend.auth_utils import admin_required

recovery_bp = Blueprint("recovery_bp", __name__)

@recovery_bp.route("/api/recovery/candidates", methods=["GET"])
@admin_required
def get_recovery_candidates_endpoint():
    """
    GET /api/recovery/candidates
    Lists all disrupted bookings currently in 'FAILED' status or on 'FAULTY' chargers.
    """
    station_id = request.args.get("station_id")
    charger_id = request.args.get("charger_id")

    try:
        candidates = RecoveryService.get_recovery_candidates(station_id=station_id, charger_id=charger_id)
        return jsonify({
            "status": "success",
            "count": len(candidates),
            "candidates": candidates
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Error fetching recovery candidates: {str(e)}"}), 500


@recovery_bp.route("/api/recovery/run", methods=["POST"])
@admin_required
def run_recovery_endpoint():
    """
    POST /api/recovery/run
    Engine 4 – Automatic Recovery & Rescheduling Pipeline.
    Evaluates disrupted bookings and reallocates to alternative ports or queues with priority.
    """
    data = request.get_json() or {}
    station_id = data.get("station_id")
    charger_id = data.get("charger_id")
    booking_id = data.get("booking_id")

    try:
        report = RecoveryService.recover_disrupted_bookings(
            station_id=station_id,
            charger_id=charger_id,
            booking_id=booking_id
        )
        return jsonify(report), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Auto-recovery execution failed: {str(e)}"}), 500


@recovery_bp.route("/api/recovery/reschedule/<int:booking_id>", methods=["POST"])
@admin_required
def reschedule_single_booking(booking_id):
    """
    POST /api/recovery/reschedule/<id>
    Targeted recovery for a single disrupted booking.
    """
    try:
        result = RecoveryService.recover_single_booking(booking_id)
        return jsonify({
            "status": "success",
            "recovery": result
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Targeted recovery failed: {str(e)}"}), 500


@recovery_bp.route("/api/recovery/history", methods=["GET"])
@admin_required
def get_recovery_history_endpoint():
    """
    GET /api/recovery/history
    Fetches historical auto-recovery decisions from audit_logs.
    """
    limit = request.args.get("limit", 20)
    try:
        limit_val = int(limit) if str(limit).isdigit() else 20
        history = RecoveryService.get_recovery_history(limit=limit_val)
        return jsonify({
            "status": "success",
            "count": len(history),
            "history": history
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Error fetching recovery history: {str(e)}"}), 500
