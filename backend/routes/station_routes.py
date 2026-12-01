from flask import Blueprint, request, jsonify, session
from backend.database import get_db_connection
from backend.auth_utils import admin_required

station_bp = Blueprint("station_bp", __name__)

VALID_STATION_STATUSES = {"ACTIVE", "OVERLOADED", "OFFLINE", "MAINTENANCE"}

@station_bp.route("/api/stations", methods=["GET"])
def get_stations():
    """
    Public / Authenticated API to list all charging stations.
    Calculates live counts of total, available, occupied, faulty, and maintenance chargers
    joined from ev_charging_db.chargers.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT s.id, s.station_name, s.location, s.latitude, s.longitude,
                   s.max_grid_capacity_kw, s.current_load_kw, s.status, s.created_at,
                   COUNT(c.id) AS total_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'AVAILABLE' THEN 1 ELSE 0 END), 0) AS available_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'OCCUPIED' THEN 1 ELSE 0 END), 0) AS occupied_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'FAULTY' THEN 1 ELSE 0 END), 0) AS faulty_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'MAINTENANCE' THEN 1 ELSE 0 END), 0) AS maintenance_chargers
            FROM stations s
            LEFT JOIN chargers c ON s.id = c.station_id
            GROUP BY s.id
            ORDER BY s.id ASC
        """
        cursor.execute(query)
        stations = cursor.fetchall()

        # Format numerical decimals and timestamps
        for s in stations:
            s["max_grid_capacity_kw"] = float(s["max_grid_capacity_kw"])
            s["current_load_kw"] = float(s["current_load_kw"])
            s["latitude"] = float(s["latitude"]) if s["latitude"] is not None else None
            s["longitude"] = float(s["longitude"]) if s["longitude"] is not None else None
            s["total_chargers"] = int(s["total_chargers"])
            s["available_chargers"] = int(s["available_chargers"])
            s["occupied_chargers"] = int(s["occupied_chargers"])
            s["faulty_chargers"] = int(s["faulty_chargers"])
            s["maintenance_chargers"] = int(s["maintenance_chargers"])
            if s.get("created_at"):
                s["created_at"] = s["created_at"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({
            "status": "success",
            "count": len(stations),
            "stations": stations
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error fetching stations: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@station_bp.route("/api/stations/nearby", methods=["GET", "POST"])
def get_nearby_stations():
    """
    Finds and ranks charging stations near the driver's location
    using Dijkstra's Shortest Path Algorithm (Engine 1 - DSA).
    """
    if request.method == "POST":
        data = request.get_json() or {}
        lat = data.get("latitude") or data.get("lat")
        lng = data.get("longitude") or data.get("lng")
    else:
        lat = request.args.get("lat") or request.args.get("latitude")
        lng = request.args.get("lng") or request.args.get("longitude")

    if lat is None or lng is None:
        return jsonify({
            "status": "error",
            "message": "Both latitude ('lat') and longitude ('lng') are required to compute nearby stations."
        }), 400

    try:
        driver_lat = float(lat)
        driver_lng = float(lng)
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Invalid latitude or longitude values."
        }), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT s.id, s.station_name, s.location, s.latitude, s.longitude,
                   s.max_grid_capacity_kw, s.current_load_kw, s.status,
                   COUNT(c.id) AS total_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'AVAILABLE' THEN 1 ELSE 0 END), 0) AS available_chargers,
                   COALESCE(SUM(CASE WHEN c.status = 'OCCUPIED' THEN 1 ELSE 0 END), 0) AS occupied_chargers
            FROM stations s
            LEFT JOIN chargers c ON s.id = c.station_id
            WHERE s.status != 'OFFLINE'
            GROUP BY s.id
        """
        cursor.execute(query)
        stations = cursor.fetchall()

        for s in stations:
            s["max_grid_capacity_kw"] = float(s["max_grid_capacity_kw"])
            s["current_load_kw"] = float(s["current_load_kw"])
            s["latitude"] = float(s["latitude"]) if s["latitude"] is not None else None
            s["longitude"] = float(s["longitude"]) if s["longitude"] is not None else None
            s["total_chargers"] = int(s["total_chargers"])
            s["available_chargers"] = int(s["available_chargers"])
            s["occupied_chargers"] = int(s["occupied_chargers"])

        from engines.engine1_dsa import DSAEngine
        ranked_stations = DSAEngine.find_nearby_stations(driver_lat, driver_lng, stations)

        return jsonify({
            "status": "success",
            "algorithm": "Dijkstra's Shortest Path Algorithm (Engine 1 DSA)",
            "driver_location": {"latitude": driver_lat, "longitude": driver_lng},
            "count": len(ranked_stations),
            "stations": ranked_stations
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error running Dijkstra routing: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@station_bp.route("/api/stations/<int:station_id>", methods=["GET"])
def get_station_by_id(station_id):
    """Retrieves specific charging station details and its attached chargers."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM stations WHERE id = %s", (station_id,))
        station = cursor.fetchone()
        if not station:
            return jsonify({"status": "error", "message": f"Station #{station_id} not found."}), 404

        station["max_grid_capacity_kw"] = float(station["max_grid_capacity_kw"])
        station["current_load_kw"] = float(station["current_load_kw"])
        station["latitude"] = float(station["latitude"]) if station["latitude"] is not None else None
        station["longitude"] = float(station["longitude"]) if station["longitude"] is not None else None
        if station.get("created_at"):
            station["created_at"] = station["created_at"].strftime("%Y-%m-%d %H:%M:%S")

        # Fetch associated chargers
        cursor.execute("SELECT * FROM chargers WHERE station_id = %s ORDER BY id ASC", (station_id,))
        chargers = cursor.fetchall()
        for c in chargers:
            c["power_rating_kw"] = float(c["power_rating_kw"])
            if c.get("created_at"):
                c["created_at"] = c["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            if c.get("last_heartbeat"):
                c["last_heartbeat"] = c["last_heartbeat"].strftime("%Y-%m-%d %H:%M:%S")

        station["chargers"] = chargers

        return jsonify({
            "status": "success",
            "station": station
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error fetching station: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@station_bp.route("/api/stations", methods=["POST"])
@admin_required
def create_station():
    """
    Creates a new charging station hub.
    Restricted to ADMINISTRATORS only.
    """
    data = request.get_json() or {}

    station_name = data.get("station_name", "").strip()
    location = data.get("location", "").strip()
    latitude_raw = data.get("latitude")
    longitude_raw = data.get("longitude")
    max_grid_raw = data.get("max_grid_capacity_kw", 150.0)
    status = data.get("status", "ACTIVE").strip().upper()

    # Validations
    if not station_name:
        return jsonify({"status": "error", "message": "Station name is required."}), 400
    if not location:
        return jsonify({"status": "error", "message": "Location address is required."}), 400
    if status not in VALID_STATION_STATUSES:
        return jsonify({"status": "error", "message": f"Invalid status. Choose from: {', '.join(VALID_STATION_STATUSES)}"}), 400

    try:
        max_grid_capacity_kw = float(max_grid_raw)
        if max_grid_capacity_kw <= 0 or max_grid_capacity_kw > 10000:
            return jsonify({"status": "error", "message": "Max grid capacity must be a positive number up to 10,000 kW."}), 400
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid max grid capacity value."}), 400

    latitude = float(latitude_raw) if latitude_raw not in (None, "") else None
    longitude = float(longitude_raw) if longitude_raw not in (None, "") else None

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        insert_sql = """
            INSERT INTO stations (station_name, location, latitude, longitude, max_grid_capacity_kw, status)
            VALUES (%s, %s, %s, %s, %s, %s)
        """
        cursor.execute(insert_sql, (station_name, location, latitude, longitude, max_grid_capacity_kw, status))
        new_station_id = cursor.lastrowid

        return jsonify({
            "status": "success",
            "message": f"Station '{station_name}' created successfully!",
            "station": {
                "id": new_station_id,
                "station_name": station_name,
                "location": location,
                "max_grid_capacity_kw": max_grid_capacity_kw,
                "current_load_kw": 0.0,
                "status": status
            }
        }), 201

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error creating station: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@station_bp.route("/api/stations/<int:station_id>", methods=["PUT"])
@admin_required
def update_station(station_id):
    """
    Updates station details, grid capacity, or activation status.
    Restricted to ADMINISTRATORS only.
    """
    data = request.get_json() or {}

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM stations WHERE id = %s", (station_id,))
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"status": "error", "message": f"Station #{station_id} not found."}), 404

        station_name = data.get("station_name", existing["station_name"]).strip()
        location = data.get("location", existing["location"]).strip()
        status = data.get("status", existing["status"]).strip().upper()

        if status not in VALID_STATION_STATUSES:
            return jsonify({"status": "error", "message": f"Invalid status: {status}"}), 400

        max_grid_raw = data.get("max_grid_capacity_kw", existing["max_grid_capacity_kw"])
        try:
            max_grid_capacity_kw = float(max_grid_raw)
            if max_grid_capacity_kw <= 0:
                return jsonify({"status": "error", "message": "Max grid capacity must be greater than zero."}), 400
        except (ValueError, TypeError):
            return jsonify({"status": "error", "message": "Invalid max grid capacity value."}), 400

        lat_raw = data.get("latitude", existing["latitude"])
        lng_raw = data.get("longitude", existing["longitude"])
        latitude = float(lat_raw) if lat_raw not in (None, "") else None
        longitude = float(lng_raw) if lng_raw not in (None, "") else None

        update_sql = """
            UPDATE stations
            SET station_name = %s, location = %s, latitude = %s, longitude = %s,
                max_grid_capacity_kw = %s, status = %s
            WHERE id = %s
        """
        cursor.execute(update_sql, (station_name, location, latitude, longitude, max_grid_capacity_kw, status, station_id))

        return jsonify({
            "status": "success",
            "message": f"Station #{station_id} updated successfully!",
            "station": {
                "id": station_id,
                "station_name": station_name,
                "location": location,
                "max_grid_capacity_kw": max_grid_capacity_kw,
                "status": status
            }
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database error updating station: {str(e)}"
        }), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
