import math
import mysql.connector
from flask import Blueprint, current_app, request, jsonify, session
from backend.services.booking_service import (
    BookingNotFoundError,
    BookingService,
    DoubleBookingConflictError,
    SchedulingConflictError,
)
from backend.services.notification_service import NotificationService
from backend.auth_utils import login_required, admin_required

booking_bp = Blueprint("booking_bp", __name__)


@booking_bp.route("/schedule", methods=["POST"])
@login_required
def create_schedule_endpoint():
    """Create a booking using the existing priority and greedy allocation rules."""
    if not request.is_json:
        return jsonify({"status": "error", "message": "Content-Type must be application/json."}), 415

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Request body must be a valid JSON object."}), 400

    required_fields = ("vehicle_id", "station_id", "booking_date", "start_time", "end_time")
    missing_fields = [
        field for field in required_fields
        if data.get(field) is None or data.get(field) == ""
    ]
    if missing_fields:
        return jsonify({
            "status": "error",
            "message": "Required fields are missing.",
            "missing_fields": missing_fields
        }), 400

    def parse_positive_id(field, required=True):
        value = data.get(field)
        if value in (None, "") and not required:
            return None
        if isinstance(value, bool):
            raise ValueError(f"{field} must be a positive integer.")
        try:
            parsed = int(value)
        except (ValueError, TypeError):
            raise ValueError(f"{field} must be a positive integer.")
        if parsed <= 0 or str(value).strip() not in (str(parsed), f"+{parsed}"):
            raise ValueError(f"{field} must be a positive integer.")
        return parsed

    try:
        vehicle_id = parse_positive_id("vehicle_id")
        station_id = parse_positive_id("station_id")
        charger_id = parse_positive_id("charger_id", required=False)

        battery_percentage = data.get("battery_percentage")
        if battery_percentage is not None:
            if isinstance(battery_percentage, bool):
                raise ValueError("battery_percentage must be a number from 0 to 100.")
            try:
                battery_percentage = float(battery_percentage)
            except (TypeError, ValueError):
                raise ValueError("battery_percentage must be a number from 0 to 100.")
            if not math.isfinite(battery_percentage) or not 0 <= battery_percentage <= 100:
                raise ValueError("battery_percentage must be a number from 0 to 100.")

        charging_type = data.get("charging_type")
        valid_charging_types = {"Type2_AC", "CCS2_DC", "CHAdeMO_DC", "GB_T"}
        if charging_type is not None and (
            not isinstance(charging_type, str) or charging_type not in valid_charging_types
        ):
            raise ValueError(
                f"charging_type must be one of: {', '.join(sorted(valid_charging_types))}."
            )

        energy_demanded_kwh = data.get("energy_demanded_kwh")
        if energy_demanded_kwh is not None:
            if isinstance(energy_demanded_kwh, bool):
                raise ValueError("energy_demanded_kwh must be a non-negative number.")
            try:
                energy_demanded_kwh = float(energy_demanded_kwh)
            except (TypeError, ValueError):
                raise ValueError("energy_demanded_kwh must be a non-negative number.")
            if not math.isfinite(energy_demanded_kwh) or energy_demanded_kwh < 0:
                raise ValueError("energy_demanded_kwh must be a non-negative number.")

        booking = BookingService.create_booking(
            user_id=session["user_id"],
            vehicle_id=vehicle_id,
            station_id=station_id,
            booking_date=data["booking_date"],
            start_time_val=data["start_time"],
            end_time_val=data["end_time"],
            charger_id=charger_id,
            energy_demanded_kwh=energy_demanded_kwh,
            is_admin=session.get("user_role") == "ADMIN",
            battery_percentage=battery_percentage,
            charging_type=charging_type,
        )
        notifications = NotificationService.dispatch_booking_notifications(booking["id"])
        return jsonify({
            "status": "success",
            "message": "Charging schedule created successfully.",
            "booking": booking,
            "notifications": notifications,
        }), 201
    except BookingNotFoundError as error:
        return jsonify({"status": "error", "message": str(error)}), 404
    except DoubleBookingConflictError as error:
        return jsonify({
            "status": "conflict",
            "message": str(error),
            "conflict_details": error.conflict_details
        }), 409
    except SchedulingConflictError as error:
        return jsonify({"status": "conflict", "message": str(error)}), 409
    except PermissionError as error:
        return jsonify({"status": "error", "message": str(error)}), 403
    except ValueError as error:
        return jsonify({"status": "error", "message": str(error)}), 400
    except (mysql.connector.Error, RuntimeError):
        current_app.logger.exception("Database failure while creating a charging schedule.")
        return jsonify({
            "status": "error",
            "message": "Database is unavailable while creating the schedule."
        }), 503
    except Exception:
        current_app.logger.exception("Unexpected failure while creating a charging schedule.")
        return jsonify({
            "status": "error",
            "message": "Internal server error while creating the schedule."
        }), 500


@booking_bp.route("/api/bookings", methods=["POST"])
@login_required
def create_booking_endpoint():
    """
    POST /api/bookings
    Engine 2 – DBMS: Creates an EV charging appointment with strict double-booking prevention.
    """
    data = request.get_json() or {}
    user_id = session.get("user_id")
    is_admin = session.get("user_role") == "ADMIN"

    vehicle_id = data.get("vehicle_id")
    station_id = data.get("station_id")
    booking_date = data.get("booking_date")
    start_time = data.get("start_time")
    end_time = data.get("end_time")
    charger_id = data.get("charger_id")
    energy_demanded_kwh = data.get("energy_demanded_kwh")

    # Basic validations
    if not vehicle_id:
        return jsonify({"status": "error", "message": "vehicle_id is required."}), 400
    if not station_id:
        return jsonify({"status": "error", "message": "station_id is required."}), 400
    if not booking_date:
        return jsonify({"status": "error", "message": "booking_date is required (YYYY-MM-DD)."}), 400
    if not start_time or not end_time:
        return jsonify({"status": "error", "message": "Both start_time and end_time are required (HH:MM)."}), 400

    try:
        booking = BookingService.create_booking(
            user_id=user_id,
            vehicle_id=int(vehicle_id),
            station_id=int(station_id),
            booking_date=booking_date,
            start_time_val=start_time,
            end_time_val=end_time,
            charger_id=int(charger_id) if charger_id else None,
            energy_demanded_kwh=energy_demanded_kwh,
            is_admin=is_admin
        )
        notifications = NotificationService.dispatch_booking_notifications(booking["id"])
        return jsonify({
            "status": "success",
            "message": f"Charging slot successfully booked and confirmed on charger {booking['charger_identifier']}!",
            "booking": booking,
            "notifications": notifications,
        }), 201

    except DoubleBookingConflictError as dbe:
        # HTTP 409 Conflict for double-booking attempts
        return jsonify({
            "status": "conflict",
            "message": str(dbe),
            "conflict_details": dbe.conflict_details
        }), 409

    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403

    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 400

    except Exception as e:
        return jsonify({"status": "error", "message": f"Internal server error: {str(e)}"}), 500


@booking_bp.route("/api/bookings", methods=["GET"])
@login_required
def list_bookings_endpoint():
    """
    GET /api/bookings
    Lists booking records for the logged-in user or all bookings for administrators.
    Supports query filters: station_id, charger_id, booking_date, status.
    """
    user_id = session.get("user_id")
    is_admin = session.get("user_role") == "ADMIN"

    station_id = request.args.get("station_id")
    charger_id = request.args.get("charger_id")
    booking_date = request.args.get("booking_date")
    status = request.args.get("status")

    try:
        bookings = BookingService.get_bookings(
            user_id=user_id,
            is_admin=is_admin,
            station_id=station_id,
            charger_id=charger_id,
            booking_date=booking_date,
            status=status
        )
        return jsonify({
            "status": "success",
            "count": len(bookings),
            "bookings": bookings
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Error fetching bookings: {str(e)}"}), 500


@booking_bp.route("/api/bookings/<int:booking_id>", methods=["GET"])
@login_required
def get_booking_endpoint(booking_id):
    """
    GET /api/bookings/<id>
    Retrieves full details of a specific booking.
    """
    user_id = session.get("user_id")
    is_admin = session.get("user_role") == "ADMIN"

    try:
        booking = BookingService.get_booking_by_id(booking_id, user_id=user_id, is_admin=is_admin)
        if not booking:
            return jsonify({"status": "error", "message": f"Booking #{booking_id} not found."}), 404

        return jsonify({
            "status": "success",
            "booking": booking
        }), 200

    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error retrieving booking: {str(e)}"}), 500


@booking_bp.route("/api/bookings/<int:booking_id>/status", methods=["PUT", "PATCH"])
@login_required
def update_booking_status_endpoint(booking_id):
    """
    PUT/PATCH /api/bookings/<id>/status
    Transitions booking lifecycle state: CHARGING, COMPLETED, or CANCELLED.
    """
    user_id = session.get("user_id")
    is_admin = session.get("user_role") == "ADMIN"
    data = request.get_json() or {}
    new_status = data.get("status")
    notes = data.get("notes")

    if not new_status:
        return jsonify({"status": "error", "message": "Target status is required."}), 400

    try:
        result = BookingService.update_booking_status(
            booking_id=booking_id,
            new_status=new_status.upper(),
            user_id=user_id,
            is_admin=is_admin,
            notes=notes
        )
        return jsonify({
            "status": "success",
            "message": result["message"],
            "booking": result
        }), 200

    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error updating booking status: {str(e)}"}), 500


@booking_bp.route("/api/bookings/<int:booking_id>/confirm", methods=["POST"])
@login_required
@admin_required
def confirm_booking_endpoint(booking_id):
    """
    POST /api/bookings/<id>/confirm
    Admin-only endpoint to manually confirm a PENDING booking in MySQL.
    Preserves booking reference, vehicle details, and audit history.
    """
    admin_id = session.get("user_id")
    data = request.get_json(silent=True) or {}
    notes = data.get("notes", "Manually confirmed by admin.")
    try:
        result = BookingService.confirm_pending_booking(
            booking_id=booking_id,
            admin_user_id=admin_id,
            notes=notes
        )
        notifications = NotificationService.dispatch_booking_notifications(booking_id)
        return jsonify({
            "status": "success",
            "message": result["message"],
            "booking": result,
            "notifications": notifications
        }), 200
    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error confirming booking: {str(e)}"}), 500


@booking_bp.route("/api/bookings/<int:booking_id>", methods=["DELETE"])
@booking_bp.route("/api/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking_endpoint(booking_id):
    """
    DELETE /api/bookings/<id> or POST /api/bookings/<id>/cancel
    Cancels an active or pending booking with resource freeing.
    """
    user_id = session.get("user_id")
    is_admin = session.get("user_role") == "ADMIN"
    data = request.get_json() or {}
    reason = data.get("reason", "Cancelled by user.")

    try:
        result = BookingService.cancel_booking(booking_id, user_id=user_id, is_admin=is_admin, reason=reason)
        return jsonify({
            "status": "success",
            "message": "Booking successfully cancelled.",
            "booking": result
        }), 200

    except PermissionError as pe:
        return jsonify({"status": "error", "message": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"status": "error", "message": str(ve)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error cancelling booking: {str(e)}"}), 500


@booking_bp.route("/api/bookings/check-overlap", methods=["POST"])
@login_required
def check_overlap_endpoint():
    """
    POST /api/bookings/check-overlap
    Proactive conflict-checking endpoint for interactive UI time-slot selectors.
    """
    data = request.get_json() or {}
    charger_id = data.get("charger_id")
    booking_date = data.get("booking_date")
    start_time = data.get("start_time")
    end_time = data.get("end_time")

    if not charger_id or not booking_date or not start_time or not end_time:
        return jsonify({"status": "error", "message": "charger_id, booking_date, start_time, and end_time are required."}), 400

    try:
        conflict = BookingService.check_time_overlap(
            charger_id=int(charger_id),
            booking_date=booking_date,
            start_time_val=start_time,
            end_time_val=end_time
        )
        if conflict:
            return jsonify({
                "status": "conflict",
                "has_conflict": True,
                "message": f"Overlap detected with booking {conflict['booking_reference']} ({conflict['start_time_str']}-{conflict['end_time_str']}).",
                "conflict": {
                    "booking_reference": conflict["booking_reference"],
                    "start_time": conflict["start_time_str"],
                    "end_time": conflict["end_time_str"],
                    "driver_name": conflict["driver_name"]
                }
            }), 200
        else:
            return jsonify({
                "status": "free",
                "has_conflict": False,
                "message": "Time slot is completely available on this charger."
            }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400
