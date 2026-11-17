from flask import Blueprint, request, jsonify, session
import math
import mysql.connector
from mysql.connector import errorcode
from backend.database import get_db_connection
from backend.auth_utils import login_required

vehicle_bp = Blueprint("vehicle_bp", __name__)

VALID_CHARGING_TYPES = {"Type2_AC", "CCS2_DC", "CHAdeMO_DC", "GB_T"}

@vehicle_bp.route("/api/vehicles", methods=["POST"])
@login_required
def register_vehicle():
    """
    EV Registration API.
    Associates the vehicle with the currently logged-in user.
    Validates connector type, battery capacity, battery percentage, and unique registration plate.
    """
    data = request.get_json() or {}
    user_id = session["user_id"]

    vehicle_number = data.get("vehicle_number", "").strip().upper()
    model_name = data.get("model_name", "").strip()
    battery_capacity_raw = data.get("battery_capacity_kwh", 40.0)
    battery_pct_raw = data.get("current_battery_percentage", 50.0)
    charging_type = data.get("charging_type", "CCS2_DC")
    is_emergency = bool(data.get("is_emergency", False))

    # 1. Field validation
    if not vehicle_number:
        return jsonify({"status": "error", "message": "Vehicle registration number is required."}), 400
    if not model_name:
        return jsonify({"status": "error", "message": "Vehicle make/model is required."}), 400

    try:
        battery_capacity_kwh = float(battery_capacity_raw)
        if not math.isfinite(battery_capacity_kwh) or battery_capacity_kwh <= 0 or battery_capacity_kwh > 300:
            return jsonify({"status": "error", "message": "Battery capacity must be between 1 and 300 kWh."}), 400
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid battery capacity value."}), 400

    try:
        current_battery_percentage = float(battery_pct_raw)
        if not math.isfinite(current_battery_percentage) or current_battery_percentage < 0 or current_battery_percentage > 100:
            return jsonify({"status": "error", "message": "Battery percentage must be between 0 and 100%."}), 400
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid battery percentage value."}), 400

    if charging_type not in VALID_CHARGING_TYPES:
        return jsonify({
            "status": "error",
            "message": f"Invalid charging connector type. Supported: {', '.join(VALID_CHARGING_TYPES)}"
        }), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 2. Check for duplicate vehicle registration number
        cursor.execute("SELECT id FROM vehicles WHERE vehicle_number = %s", (vehicle_number,))
        existing = cursor.fetchone()
        if existing:
            return jsonify({
                "status": "error",
                "message": f"A vehicle with plate number '{vehicle_number}' is already registered."
            }), 409

        # 3. Insert vehicle record linked to session user
        insert_sql = """
            INSERT INTO vehicles (
                user_id, vehicle_number, model_name, battery_capacity_kwh,
                current_battery_percentage, charging_type, is_emergency, is_active
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, 1)
        """
        try:
            cursor.execute(insert_sql, (
                user_id,
                vehicle_number,
                model_name,
                battery_capacity_kwh,
                current_battery_percentage,
                charging_type,
                1 if is_emergency else 0
            ))
        except mysql.connector.IntegrityError as e:
            if e.errno == errorcode.ER_DUP_ENTRY:
                return jsonify({
                    "status": "error",
                    "message": f"A vehicle with plate number '{vehicle_number}' is already registered."
                }), 409
            raise
        new_vehicle_id = cursor.lastrowid

        return jsonify({
            "status": "success",
            "message": f"Vehicle {vehicle_number} registered successfully!",
            "vehicle": {
                "id": new_vehicle_id,
                "user_id": user_id,
                "vehicle_number": vehicle_number,
                "model_name": model_name,
                "battery_capacity_kwh": battery_capacity_kwh,
                "current_battery_percentage": current_battery_percentage,
                "charging_type": charging_type,
                "is_emergency": is_emergency,
                "is_active": True
            }
        }), 201

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error during vehicle registration: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@vehicle_bp.route("/api/vehicles/<int:vehicle_id>/status", methods=["PATCH"])
@login_required
def update_vehicle_status(vehicle_id):
    """Activate or deactivate a vehicle without removing its booking history."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("is_active"), bool):
        return jsonify({
            "status": "error",
            "message": "is_active must be a boolean."
        }), 400

    requested_active = data["is_active"]
    user_id = session["user_id"]
    is_admin = session.get("user_role") == "ADMIN"
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT id, user_id, is_active FROM vehicles WHERE id = %s FOR UPDATE",
            (vehicle_id,)
        )
        vehicle = cursor.fetchone()
        if not vehicle:
            conn.rollback()
            return jsonify({"status": "error", "message": "Vehicle not found."}), 404
        if not is_admin and vehicle["user_id"] != user_id:
            conn.rollback()
            return jsonify({
                "status": "error",
                "message": "Access denied. You can only manage your own vehicles."
            }), 403

        if not requested_active and vehicle["is_active"]:
            cursor.execute("""
                SELECT b.id
                FROM bookings b
                LEFT JOIN waiting_queue q
                    ON q.booking_id = b.id AND q.status = 'WAITING'
                WHERE b.vehicle_id = %s
                  AND (
                      b.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                      OR q.id IS NOT NULL
                  )
                LIMIT 1
            """, (vehicle_id,))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({
                    "status": "error",
                    "message": (
                        "This vehicle has an active confirmed or waiting booking. "
                        "Complete or cancel it before deactivating the vehicle."
                    )
                }), 409

        cursor.execute(
            "UPDATE vehicles SET is_active = %s WHERE id = %s",
            (1 if requested_active else 0, vehicle_id)
        )
        conn.commit()
        return jsonify({
            "status": "success",
            "message": (
                "Vehicle activated successfully."
                if requested_active else "Vehicle deactivated successfully."
            ),
            "vehicle": {
                "id": vehicle_id,
                "is_active": requested_active
            }
        }), 200
    except Exception as e:
        if conn is not None:
            conn.rollback()
        return jsonify({
            "status": "error",
            "message": f"Database error updating vehicle status: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@vehicle_bp.route("/api/vehicles", methods=["GET"])
@login_required
def get_vehicles():
    """
    Returns electric vehicles registered by the logged-in user.
    If administrator requests with ?all=true, returns network-wide registered vehicles.
    """
    user_id = session["user_id"]
    is_admin = session.get("user_role") == "ADMIN"
    fetch_all = request.args.get("all", "false").lower() == "true" and is_admin

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if fetch_all:
            query = """
                SELECT v.id, v.user_id, u.full_name AS owner_name, u.email AS owner_email,
                       v.vehicle_number, v.model_name, v.battery_capacity_kwh,
                       v.current_battery_percentage, v.charging_type, v.is_emergency,
                       v.is_active, v.created_at
                FROM vehicles v
                JOIN users u ON v.user_id = u.id
                ORDER BY v.id DESC
            """
            cursor.execute(query)
        else:
            query = """
                SELECT id, user_id, vehicle_number, model_name, battery_capacity_kwh,
                       current_battery_percentage, charging_type, is_emergency,
                       is_active, created_at
                FROM vehicles
                WHERE user_id = %s AND is_active = 1
                ORDER BY id DESC
            """
            cursor.execute(query, (user_id,))

        vehicles = cursor.fetchall()
        for v in vehicles:
            if v.get("created_at"):
                v["created_at"] = v["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            v["battery_capacity_kwh"] = float(v["battery_capacity_kwh"])
            v["current_battery_percentage"] = float(v["current_battery_percentage"])
            v["is_emergency"] = bool(v["is_emergency"])
            v["is_active"] = bool(v["is_active"])

        return jsonify({
            "status": "success",
            "count": len(vehicles),
            "vehicles": vehicles
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error fetching vehicles: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
