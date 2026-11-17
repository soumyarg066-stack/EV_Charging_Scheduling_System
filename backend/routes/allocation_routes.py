from flask import Blueprint, request, jsonify
from backend.services.allocation_service import AllocationService
from backend.services.notification_service import NotificationService
from backend.auth_utils import admin_required

allocation_bp = Blueprint("allocation_bp", __name__)

@allocation_bp.route("/api/schedule", methods=["POST"])
@admin_required
def schedule_allocation():
    """
    POST /api/schedule
    Engine 1: Greedy Charger Allocation Dispatcher.
    Schedules the next eligible waiting queue request onto an optimal feasible charger.
    """
    data = request.get_json() or {}
    station_id = data.get("station_id") or request.args.get("station_id")
    queue_id = data.get("queue_id")

    try:
        result = AllocationService.allocate_next_eligible(station_id=station_id, queue_id=queue_id)
        if result.get("allocated"):
            result["notifications"] = NotificationService.dispatch_booking_notifications(
                result["booking_id"]
            )
            return jsonify({
                "status": "success",
                "message": result["message"],
                "allocation": result
            }), 200
        else:
            return jsonify({
                "status": "unallocated",
                "message": result.get("reason", "Allocation could not be completed."),
                "details": result
            }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Server error during greedy allocation: {str(e)}"
        }), 500


@allocation_bp.route("/api/allocation/available-chargers", methods=["GET"])
def get_available_chargers():
    """
    GET /api/allocation/available-chargers
    Returns feasible charger candidates with calculated greedy scores.
    """
    station_id_raw = request.args.get("station_id")
    vehicle_id_raw = request.args.get("vehicle_id")
    charging_type = request.args.get("charging_type")

    if not station_id_raw or not station_id_raw.isdigit():
        return jsonify({"status": "error", "message": "Valid station_id is required."}), 400

    station_id = int(station_id_raw)
    vehicle_id = int(vehicle_id_raw) if vehicle_id_raw and vehicle_id_raw.isdigit() else None

    try:
        candidates = AllocationService.find_feasible_chargers(
            station_id=station_id,
            vehicle_id=vehicle_id,
            charging_type=charging_type
        )
        return jsonify({
            "status": "success",
            "station_id": station_id,
            "count": len(candidates),
            "feasible_chargers": candidates
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error finding feasible chargers: {str(e)}"
        }), 500
