from flask import Blueprint, request, jsonify, session
from backend.services.queue_service import QueueService
from backend.services.notification_service import NotificationService
from backend.auth_utils import login_required, admin_required

queue_bp = Blueprint("queue_bp", __name__)

@queue_bp.route("/api/queue", methods=["POST"])
@login_required
def enqueue():
    """
    POST /api/queue
    Enqueues an EV charging request into the FIFO Priority queue.
    """
    data = request.get_json() or {}
    user_id = session["user_id"]

    station_id_raw = data.get("station_id")
    vehicle_id_raw = data.get("vehicle_id")
    energy_raw = data.get("energy_demanded_kwh")

    if not station_id_raw:
        return jsonify({"status": "error", "message": "Station ID is required."}), 400
    if not vehicle_id_raw:
        return jsonify({"status": "error", "message": "Vehicle ID is required."}), 400

    try:
        station_id = int(station_id_raw)
        vehicle_id = int(vehicle_id_raw)
        energy_demanded = float(energy_raw) if energy_raw not in (None, "") else None
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid numeric station ID, vehicle ID, or energy value."}), 400

    try:
        result = QueueService.enqueue_request(
            user_id=user_id,
            vehicle_id=vehicle_id,
            station_id=station_id,
            energy_demanded_kwh=energy_demanded
        )
        return jsonify({
            "status": "success",
            "message": f"Vehicle {result['vehicle_number']} queued at position #{result['queue_position']} ({result['priority_label']})!",
            "queue_entry": result
        }), 201

    except ValueError as e:
        # Business validation error or duplicate active request
        msg = str(e)
        status_code = 409 if "already has an active queue entry" in msg else 400
        return jsonify({"status": "error", "message": msg}), status_code
    except PermissionError as error:
        return jsonify({"status": "error", "message": str(error)}), 403
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error enqueuing request: {str(e)}"}), 500


@queue_bp.route("/api/queue", methods=["GET"])
@login_required
def get_queue():
    """
    GET /api/queue
    Retrieves the waiting queue ordered by Emergency Priority (Level 3 > Level 1) and FIFO arrival time.
    Supports optional ?station_id= query param.
    """
    station_id = request.args.get("station_id")
    status = request.args.get("status", "WAITING")

    try:
        is_admin = session.get("user_role") == "ADMIN"
        items = QueueService.get_ordered_queue(
            station_id=station_id,
            status=status,
            user_id=session["user_id"],
            is_admin=is_admin,
        )
        return jsonify({
            "status": "success",
            "count": len(items),
            "queue": items
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error retrieving queue: {str(e)}"}), 500


@queue_bp.route("/api/queue/<int:queue_id>", methods=["GET"])
@login_required
def get_queue_entry(queue_id):
    """
    GET /api/queue/<id>
    Retrieves a single queue entry by its ID.
    """
    try:
        entry = QueueService.get_queue_entry_by_id(
            queue_id,
            user_id=session["user_id"],
            is_admin=session.get("user_role") == "ADMIN",
        )
        if not entry:
            return jsonify({"status": "error", "message": f"Queue request #{queue_id} not found."}), 404
        return jsonify({
            "status": "success",
            "queue_entry": entry
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error fetching queue entry: {str(e)}"}), 500


@queue_bp.route("/api/queue/<int:queue_id>", methods=["DELETE"])
@login_required
def cancel_queue_entry(queue_id):
    """
    DELETE /api/queue/<id>
    Cancels a waiting charging request. Only the request owner or an Administrator may cancel.
    """
    user_id = session["user_id"]
    is_admin = session.get("user_role") == "ADMIN"

    try:
        result = QueueService.cancel_request(queue_id, user_id=user_id, is_admin=is_admin)
        return jsonify({
            "status": "success",
            "message": result["message"],
            "queue_id": queue_id
        }), 200
    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error cancelling request: {str(e)}"}), 500


@queue_bp.route("/api/queue/position/<int:queue_id>", methods=["GET"])
@login_required
def get_position(queue_id):
    """
    GET /api/queue/position/<id>
    Calculates live position, total queue length, and estimated wait minutes.
    """
    try:
        metrics = QueueService.get_position_metrics(
            queue_id,
            user_id=session["user_id"],
            is_admin=session.get("user_role") == "ADMIN",
        )
        if not metrics:
            return jsonify({"status": "error", "message": f"Queue request #{queue_id} not found."}), 404
        return jsonify({
            "status": "success",
            "metrics": metrics
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error calculating position: {str(e)}"}), 500


@queue_bp.route("/api/queue/process-next", methods=["POST"])
@admin_required
def process_next():
    """
    POST /api/queue/process-next
    Processes the next EV request according to Emergency Priority and FIFO.
    Admin / automated scheduler access only.
    """
    data = request.get_json() or {}
    station_id = data.get("station_id") or request.args.get("station_id")

    try:
        processed = QueueService.process_next(station_id=station_id)
        if not processed:
            return jsonify({
                "status": "success",
                "message": "No pending requests in the waiting queue.",
                "processed": None
            }), 200

        return jsonify({
            "status": "success",
            "message": processed["message"],
            "processed": processed,
            "notifications": NotificationService.dispatch_booking_notifications(
                processed["booking_id"]
            ),
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error processing next queue request: {str(e)}"}), 500
