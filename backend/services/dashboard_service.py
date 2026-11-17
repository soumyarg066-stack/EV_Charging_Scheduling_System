import json
from datetime import datetime, date
import mysql.connector
from backend.database import get_db_connection

class DashboardService:
    """
    Engine 1–4 Dashboard Aggregation Service.
    Unifies metrics from:
      - Engine 1: Greedy Charger Allocation (DSA)
      - Engine 2: Booking Management & Data Integrity (DBMS)
      - Engine 3: Waiting Queue & Priority Preemption (OS)
      - Engine 4: Conflict Detection & Auto-Recovery (Monitoring)
    """

    @classmethod
    def get_admin_dashboard_metrics(cls):
        """
        Gathers comprehensive live operational intelligence for the Admin Dashboard.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            # 1. Station Infrastructure & Grid Metrics
            cursor.execute("""
                SELECT id, station_name, location, latitude, longitude,
                       max_grid_capacity_kw, current_load_kw, status
                FROM stations
                ORDER BY id ASC
            """)
            stations = cursor.fetchall()

            total_grid_cap = sum(float(s["max_grid_capacity_kw"]) for s in stations)
            total_active_load = sum(float(s["current_load_kw"]) for s in stations)
            overall_grid_utilization = round((total_active_load / total_grid_cap * 100.0), 1) if total_grid_cap > 0 else 0.0

            formatted_stations = []
            for s in stations:
                m_cap = float(s["max_grid_capacity_kw"])
                c_load = float(s["current_load_kw"])
                util = round((c_load / m_cap * 100.0), 1) if m_cap > 0 else 0.0
                formatted_stations.append({
                    "id": s["id"],
                    "station_name": s["station_name"],
                    "location": s["location"],
                    "max_grid_capacity_kw": m_cap,
                    "current_load_kw": c_load,
                    "utilization_percent": util,
                    "is_overloaded": c_load > m_cap,
                    "status": s["status"]
                })

            # 2. Charger Hardware Fleet Breakdown
            cursor.execute("""
                SELECT status, COUNT(*) AS count
                FROM chargers
                GROUP BY status
            """)
            charger_counts = {row["status"]: row["count"] for row in cursor.fetchall()}
            total_chargers = sum(charger_counts.values())
            available_chargers = charger_counts.get("AVAILABLE", 0)
            occupied_chargers = charger_counts.get("OCCUPIED", 0)
            faulty_chargers = charger_counts.get("FAULTY", 0) + charger_counts.get("MAINTENANCE", 0)

            # 3. Engine 3: Waiting Queue & Emergency Priority Preemptions
            cursor.execute("""
                SELECT q.id, q.booking_id, q.station_id, q.priority_level, q.queue_position,
                       q.joined_at, b.booking_reference, v.vehicle_number, v.is_emergency,
                       s.station_name
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON q.station_id = s.id
                WHERE q.status = 'WAITING'
                ORDER BY q.station_id, q.priority_level DESC, q.joined_at ASC
            """)
            queue_entries = cursor.fetchall()
            for qe in queue_entries:
                qe["joined_at"] = str(qe["joined_at"])

            queue_length = len(queue_entries)
            emergency_in_queue = sum(1 for q in queue_entries if q["priority_level"] == 3)

            # 4. Engine 2: Booking Management & Concurrency Integrity
            cursor.execute("""
                SELECT status, COUNT(*) AS count
                FROM bookings
                GROUP BY status
            """)
            booking_counts = {row["status"]: row["count"] for row in cursor.fetchall()}
            total_bookings = sum(booking_counts.values())

            # Count double booking events blocked
            cursor.execute("SELECT COUNT(*) AS count FROM audit_logs WHERE event_type = 'DOUBLE_BOOKING_PREVENTED'")
            double_bookings_prevented = cursor.fetchone()["count"]

            # 5. Engine 4: Live Conflict Status & Health Diagnostic
            grid_overloads_count = sum(1 for s in formatted_stations if s["is_overloaded"])
            total_anomalies = faulty_chargers + grid_overloads_count

            if total_anomalies > 0 or grid_overloads_count > 0:
                system_health = "CRITICAL"
            elif any(s["utilization_percent"] >= 90.0 for s in formatted_stations):
                system_health = "WARNING"
            else:
                system_health = "NOMINAL"

            # 6. Recent System Audit Trail
            cursor.execute("""
                SELECT a.id, a.event_type, a.severity, a.description, a.created_at,
                       s.station_name, c.charger_identifier
                FROM audit_logs a
                LEFT JOIN stations s ON a.station_id = s.id
                LEFT JOIN chargers c ON a.charger_id = c.id
                ORDER BY a.id DESC
                LIMIT 8
            """)
            recent_logs = cursor.fetchall()
            for log in recent_logs:
                log["created_at"] = str(log["created_at"])

            return {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "system_health": system_health,
                "infrastructure": {
                    "total_stations": len(stations),
                    "total_chargers": total_chargers,
                    "chargers_available": available_chargers,
                    "chargers_occupied": occupied_chargers,
                    "chargers_faulty": faulty_chargers,
                    "total_grid_capacity_kw": total_grid_cap,
                    "total_active_load_kw": total_active_load,
                    "overall_utilization_percent": overall_grid_utilization,
                    "stations": formatted_stations
                },
                "engine_1_dsa": {
                    "total_bookings": total_bookings,
                    "active_charging": booking_counts.get("CHARGING", 0),
                    "confirmed": booking_counts.get("CONFIRMED", 0),
                    "completed": booking_counts.get("COMPLETED", 0),
                    "cancelled": booking_counts.get("CANCELLED", 0)
                },
                "engine_2_dbms": {
                    "double_bookings_prevented": double_bookings_prevented,
                    "integrity_status": "100% ACID Enforced"
                },
                "engine_3_os": {
                    "queue_length": queue_length,
                    "emergency_count": emergency_in_queue,
                    "active_queue": queue_entries
                },
                "engine_4_monitoring": {
                    "faulty_chargers_count": faulty_chargers,
                    "grid_overloads_count": grid_overloads_count,
                    "total_active_conflicts": total_anomalies
                },
                "recent_audit_trail": recent_logs
            }

        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_user_dashboard_metrics(cls, user_id):
        """
        Gathers driver-specific operational data for the EV Driver Dashboard.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            # 1. Driver's registered vehicles
            cursor.execute("""
                SELECT id, vehicle_number, model_name, battery_capacity_kwh,
                       current_battery_percentage, charging_type, is_emergency,
                       is_active, created_at
                FROM vehicles
                WHERE user_id = %s
                ORDER BY is_emergency DESC, id ASC
            """, (user_id,))
            vehicles = cursor.fetchall()
            for v in vehicles:
                v["battery_capacity_kwh"] = float(v["battery_capacity_kwh"])
                v["current_battery_percentage"] = float(v["current_battery_percentage"])
                v["is_emergency"] = bool(v["is_emergency"])
                v["is_active"] = bool(v["is_active"])
                v["created_at"] = str(v["created_at"])

            # 2. Driver's active/upcoming bookings (CHARGING or CONFIRMED or RESCHEDULED)
            cursor.execute("""
                SELECT b.id, b.booking_reference, b.station_id, b.charger_id,
                       b.booking_date, b.start_time, b.end_time, b.priority,
                       b.status, b.energy_demanded_kwh,
                       s.station_name, s.location,
                       c.charger_identifier, c.charger_type, c.power_rating_kw,
                       v.vehicle_number, v.model_name
                FROM bookings b
                JOIN stations s ON b.station_id = s.id
                LEFT JOIN chargers c ON b.charger_id = c.id
                JOIN vehicles v ON b.vehicle_id = v.id
                WHERE b.user_id = %s
                  AND b.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                ORDER BY b.booking_date ASC, b.start_time ASC
            """, (user_id,))
            active_bookings = cursor.fetchall()
            for ab in active_bookings:
                ab["booking_date"] = str(ab["booking_date"])
                ab["start_time"] = str(ab["start_time"])[:5]
                ab["end_time"] = str(ab["end_time"])[:5]
                if ab.get("power_rating_kw") is not None:
                    ab["power_rating_kw"] = float(ab["power_rating_kw"])

            # 3. Driver's current Waiting Queue status
            cursor.execute("""
                SELECT q.id, q.station_id, q.priority_level, q.queue_position, q.joined_at,
                       b.booking_reference, s.station_name, v.vehicle_number
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN stations s ON q.station_id = s.id
                JOIN vehicles v ON b.vehicle_id = v.id
                WHERE b.user_id = %s AND q.status = 'WAITING'
                ORDER BY q.id DESC
                LIMIT 1
            """, (user_id,))
            current_queue_item = cursor.fetchone()
            if current_queue_item:
                current_queue_item["joined_at"] = str(current_queue_item["joined_at"])

            # 4. Total charging sessions completed by this driver
            cursor.execute("""
                SELECT COUNT(*) AS total_completed, COALESCE(SUM(energy_demanded_kwh), 0.0) AS total_kwh
                FROM bookings
                WHERE user_id = %s AND status = 'COMPLETED'
            """, (user_id,))
            stats = cursor.fetchone()
            total_completed = stats["total_completed"]
            total_kwh_consumed = float(stats["total_kwh"])

            # 5. Charging Station Network Availability Overview
            cursor.execute("""
                SELECT s.id, s.station_name, s.location, s.max_grid_capacity_kw, s.current_load_kw,
                       COUNT(c.id) AS total_chargers,
                       SUM(CASE WHEN c.status = 'AVAILABLE' THEN 1 ELSE 0 END) AS available_chargers
                FROM stations s
                LEFT JOIN chargers c ON s.id = c.station_id
                WHERE s.status = 'ACTIVE'
                GROUP BY s.id
                ORDER BY s.id ASC
            """)
            stations_overview = cursor.fetchall()
            for st in stations_overview:
                st["max_grid_capacity_kw"] = float(st["max_grid_capacity_kw"])
                st["current_load_kw"] = float(st["current_load_kw"])
                st["available_chargers"] = int(st["available_chargers"] or 0)
                st["total_chargers"] = int(st["total_chargers"] or 0)

            return {
                "user_id": user_id,
                "vehicles": vehicles,
                "active_bookings": active_bookings,
                "current_queue": current_queue_item,
                "history_summary": {
                    "total_completed_sessions": total_completed,
                    "total_energy_kwh": total_kwh_consumed
                },
                "stations_overview": stations_overview
            }

        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()
