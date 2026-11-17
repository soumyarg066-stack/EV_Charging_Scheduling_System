from flask import Blueprint, request, jsonify
from backend.database import get_db_connection
from backend.auth_utils import admin_required

charger_bp = Blueprint("charger_bp", __name__)

VALID_CHARGER_TYPES = {"Type2_AC", "CCS2_DC", "CHAdeMO_DC", "GB_T"}
VALID_CHARGER_STATUSES = {"AVAILABLE", "OCCUPIED", "FAULTY", "MAINTENANCE"}

@charger_bp.route("/api/chargers", methods=["GET"])
def get_chargers():
    """
    Retrieves all hardware chargers across all stations.
    Supports optional query filters: ?station_id=, ?status=, ?type=
    """
    station_id = request.args.get("station_id")
    status = request.args.get("status")
    charger_type = request.args.get("type")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT c.id, c.station_id, s.station_name, s.location AS station_location,
                   c.charger_identifier, c.charger_type, c.power_rating_kw, c.status,
                   c.last_heartbeat, c.created_at
            FROM chargers c
            JOIN stations s ON c.station_id = s.id
            WHERE 1=1
        """
        params = []

        if station_id and station_id.isdigit():
            query += " AND c.station_id = %s"
            params.append(int(station_id))
        if status and status.upper() in VALID_CHARGER_STATUSES:
            query += " AND c.status = %s"
            params.append(status.upper())
        if charger_type and charger_type in VALID_CHARGER_TYPES:
            query += " AND c.charger_type = %s"
            params.append(charger_type)

        query += " ORDER BY c.station_id ASC, c.id ASC"

        cursor.execute(query, tuple(params))
        chargers = cursor.fetchall()

        for c in chargers:
            c["power_rating_kw"] = float(c["power_rating_kw"])
            if c.get("created_at"):
                c["created_at"] = c["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            if c.get("last_heartbeat"):
                c["last_heartbeat"] = c["last_heartbeat"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({
            "status": "success",
            "count": len(chargers),
            "chargers": chargers
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error fetching chargers: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@charger_bp.route("/api/chargers/<int:charger_id>", methods=["GET"])
def get_charger_by_id(charger_id):
    """Retrieves specific charger details."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT c.id, c.station_id, s.station_name, s.location AS station_location,
                   c.charger_identifier, c.charger_type, c.power_rating_kw, c.status,
                   c.last_heartbeat, c.created_at
            FROM chargers c
            JOIN stations s ON c.station_id = s.id
            WHERE c.id = %s
        """
        cursor.execute(query, (charger_id,))
        charger = cursor.fetchone()

        if not charger:
            return jsonify({"status": "error", "message": f"Charger #{charger_id} not found."}), 404

        charger["power_rating_kw"] = float(charger["power_rating_kw"])
        if charger.get("created_at"):
            charger["created_at"] = charger["created_at"].strftime("%Y-%m-%d %H:%M:%S")
        if charger.get("last_heartbeat"):
            charger["last_heartbeat"] = charger["last_heartbeat"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({
            "status": "success",
            "charger": charger
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error fetching charger: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@charger_bp.route("/api/stations/<int:station_id>/chargers", methods=["GET"])
def get_chargers_for_station(station_id):
    """Retrieves all chargers installed at a specific station."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id FROM stations WHERE id = %s", (station_id,))
        if not cursor.fetchone():
            return jsonify({"status": "error", "message": f"Station #{station_id} does not exist."}), 404

        query = """
            SELECT id, station_id, charger_identifier, charger_type, power_rating_kw,
                   status, last_heartbeat, created_at
            FROM chargers
            WHERE station_id = %s
            ORDER BY id ASC
        """
        cursor.execute(query, (station_id,))
        chargers = cursor.fetchall()

        for c in chargers:
            c["power_rating_kw"] = float(c["power_rating_kw"])
            if c.get("created_at"):
                c["created_at"] = c["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            if c.get("last_heartbeat"):
                c["last_heartbeat"] = c["last_heartbeat"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({
            "status": "success",
            "station_id": station_id,
            "count": len(chargers),
            "chargers": chargers
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error fetching station chargers: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@charger_bp.route("/api/chargers", methods=["POST"])
@admin_required
def create_charger():
    """
    Registers a new charger at a designated station.
    Restricted to ADMINISTRATORS only.
    """
    data = request.get_json() or {}

    station_id_raw = data.get("station_id")
    charger_identifier = data.get("charger_identifier", "").strip().upper()
    charger_type = data.get("charger_type", "").strip()
    power_rating_raw = data.get("power_rating_kw", 50.0)
    status = data.get("status", "AVAILABLE").strip().upper()

    # Validations
    if not station_id_raw:
        return jsonify({"status": "error", "message": "Station ID is required."}), 400
    if not charger_identifier:
        return jsonify({"status": "error", "message": "Charger identifier (code) is required."}), 400
    if charger_type not in VALID_CHARGER_TYPES:
        return jsonify({"status": "error", "message": f"Invalid charger type. Choose from: {', '.join(VALID_CHARGER_TYPES)}"}), 400
    if status not in VALID_CHARGER_STATUSES:
        return jsonify({"status": "error", "message": f"Invalid status. Choose from: {', '.join(VALID_CHARGER_STATUSES)}"}), 400

    try:
        station_id = int(station_id_raw)
        power_rating_kw = float(power_rating_raw)
        if power_rating_kw <= 0 or power_rating_kw > 500:
            return jsonify({"status": "error", "message": "Power rating must be between 1 and 500 kW."}), 400
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid numeric values for station ID or power rating."}), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Verify station existence
        cursor.execute("SELECT id, station_name FROM stations WHERE id = %s", (station_id,))
        station = cursor.fetchone()
        if not station:
            return jsonify({"status": "error", "message": f"Station with ID #{station_id} does not exist."}), 404

        # Check for unique (station_id, charger_identifier)
        cursor.execute(
            "SELECT id FROM chargers WHERE station_id = %s AND charger_identifier = %s",
            (station_id, charger_identifier)
        )
        if cursor.fetchone():
            return jsonify({
                "status": "error",
                "message": f"Charger '{charger_identifier}' already exists at {station['station_name']}."
            }), 409

        insert_sql = """
            INSERT INTO chargers (station_id, charger_identifier, charger_type, power_rating_kw, status)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(insert_sql, (station_id, charger_identifier, charger_type, power_rating_kw, status))
        new_charger_id = cursor.lastrowid

        return jsonify({
            "status": "success",
            "message": f"Charger '{charger_identifier}' created successfully at {station['station_name']}!",
            "charger": {
                "id": new_charger_id,
                "station_id": station_id,
                "station_name": station["station_name"],
                "charger_identifier": charger_identifier,
                "charger_type": charger_type,
                "power_rating_kw": power_rating_kw,
                "status": status
            }
        }), 201

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error creating charger: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@charger_bp.route("/api/chargers/<int:charger_id>", methods=["PUT"])
@admin_required
def update_charger(charger_id):
    """
    Updates charger configuration or status (AVAILABLE, OCCUPIED, FAULTY, MAINTENANCE).
    Restricted to ADMINISTRATORS only.
    """
    data = request.get_json() or {}

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM chargers WHERE id = %s", (charger_id,))
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"status": "error", "message": f"Charger #{charger_id} not found."}), 404

        charger_identifier = data.get("charger_identifier", existing["charger_identifier"]).strip().upper()
        charger_type = data.get("charger_type", existing["charger_type"]).strip()
        status = data.get("status", existing["status"]).strip().upper()

        if charger_type not in VALID_CHARGER_TYPES:
            return jsonify({"status": "error", "message": f"Invalid charger type: {charger_type}"}), 400
        if status not in VALID_CHARGER_STATUSES:
            return jsonify({"status": "error", "message": f"Invalid status: {status}"}), 400

        power_raw = data.get("power_rating_kw", existing["power_rating_kw"])
        try:
            power_rating_kw = float(power_raw)
            if power_rating_kw <= 0:
                return jsonify({"status": "error", "message": "Power rating must be greater than zero."}), 400
        except (ValueError, TypeError):
            return jsonify({"status": "error", "message": "Invalid power rating value."}), 400

        # Check unique constraint if identifier changed
        if charger_identifier != existing["charger_identifier"]:
            cursor.execute(
                "SELECT id FROM chargers WHERE station_id = %s AND charger_identifier = %s AND id != %s",
                (existing["station_id"], charger_identifier, charger_id)
            )
            if cursor.fetchone():
                return jsonify({
                    "status": "error",
                    "message": f"Charger '{charger_identifier}' already exists at this station."
                }), 409

        update_sql = """
            UPDATE chargers
            SET charger_identifier = %s, charger_type = %s, power_rating_kw = %s, status = %s
            WHERE id = %s
        """
        cursor.execute(update_sql, (charger_identifier, charger_type, power_rating_kw, status, charger_id))

        return jsonify({
            "status": "success",
            "message": f"Charger #{charger_id} updated successfully!",
            "charger": {
                "id": charger_id,
                "station_id": existing["station_id"],
                "charger_identifier": charger_identifier,
                "charger_type": charger_type,
                "power_rating_kw": power_rating_kw,
                "status": status
            }
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error updating charger: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
