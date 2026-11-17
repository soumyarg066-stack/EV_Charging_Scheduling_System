import json
from datetime import datetime, date
import mysql.connector
from backend.database import get_db_connection

class ConflictService:
    """
    Engine 4 – Conflict Detection & Live Grid Monitoring Engine.
    Continuously monitors:
      1. Hardware faults & unresponsive charger ports.
      2. Station grid overload & transformer safety margins.
      3. Overlapping scheduling collisions.
    Provides diagnostic scanning and fault injection simulation for testing and demonstrations.
    """

    @classmethod
    def detect_all_conflicts(cls):
        """
        Executes a comprehensive system-wide scan across all stations, chargers, and schedules.
        Returns active conflicts grouped by severity and category, along with summary KPIs.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            conflicts = []
            today_str = str(date.today())

            # -------------------------------------------------------------
            # Category 1: Charger Hardware Faults & Maintenance Discard
            # -------------------------------------------------------------
            cursor.execute("""
                SELECT c.id, c.station_id, c.charger_identifier, c.charger_type,
                       c.power_rating_kw, c.status, c.updated_at,
                       s.station_name, s.location
                FROM chargers c
                JOIN stations s ON c.station_id = s.id
                WHERE c.status IN ('FAULTY', 'MAINTENANCE')
                ORDER BY c.station_id, c.id
            """)
            faulty_chargers = cursor.fetchall()

            for fc in faulty_chargers:
                # Find any active or future confirmed/charging bookings on this faulty charger
                cursor.execute("""
                    SELECT b.id, b.booking_reference, b.user_id, b.booking_date,
                           b.start_time, b.end_time, b.status, b.priority,
                           u.full_name AS driver_name, v.vehicle_number, v.is_emergency
                    FROM bookings b
                    JOIN users u ON b.user_id = u.id
                    JOIN vehicles v ON b.vehicle_id = v.id
                    WHERE b.charger_id = %s
                      AND b.status IN ('CONFIRMED', 'CHARGING', 'FAILED')
                      AND b.booking_date >= CURDATE()
                    ORDER BY b.booking_date ASC, b.start_time ASC
                """, (fc["id"],))
                impacted_bookings = cursor.fetchall()

                for ib in impacted_bookings:
                    ib["booking_date"] = str(ib["booking_date"])
                    ib["start_time"] = str(ib["start_time"])[:5]
                    ib["end_time"] = str(ib["end_time"])[:5]

                is_critical = len(impacted_bookings) > 0 or fc["status"] == "FAULTY"
                severity = "CRITICAL" if is_critical else "WARNING"

                conflicts.append({
                    "conflict_id": f"CONF-FLT-{fc['id']}",
                    "category": "CHARGER_FAILURE",
                    "conflict_type": "Hardware Fault" if fc["status"] == "FAULTY" else "Port Under Maintenance",
                    "severity": severity,
                    "station_id": fc["station_id"],
                    "station_name": fc["station_name"],
                    "charger_id": fc["id"],
                    "charger_identifier": fc["charger_identifier"],
                    "power_rating_kw": float(fc["power_rating_kw"]),
                    "impact_summary": (
                        f"Charger {fc['charger_identifier']} ({fc['charger_type']}) reported offline/faulty. "
                        f"{len(impacted_bookings)} driver appointment(s) disrupted."
                        if impacted_bookings else
                        f"Charger {fc['charger_identifier']} ({fc['charger_type']}) is {fc['status']} and unavailable for scheduling."
                    ),
                    "impacted_bookings_count": len(impacted_bookings),
                    "impacted_bookings": impacted_bookings,
                    "action_required": "TRIGGER_AUTO_RECOVERY" if impacted_bookings else "MAINTENANCE_INSPECTION",
                    "detected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })

            # -------------------------------------------------------------
            # Category 2: Station Grid Capacity Overloads & High Utilization
            # -------------------------------------------------------------
            cursor.execute("""
                SELECT id, station_name, location, max_grid_capacity_kw, current_load_kw, status
                FROM stations
                WHERE status = 'ACTIVE'
            """)
            stations = cursor.fetchall()

            grid_overload_count = 0
            for st in stations:
                max_grid = float(st["max_grid_capacity_kw"])
                curr_load = float(st["current_load_kw"])
                utilization = round((curr_load / max_grid * 100.0), 1) if max_grid > 0 else 0.0

                if curr_load > max_grid:
                    # Critical Overload Condition!
                    grid_overload_count += 1
                    overload_margin = round(curr_load - max_grid, 1)

                    # Retrieve active charging sessions contributing to the load
                    cursor.execute("""
                        SELECT b.id AS booking_id, b.booking_reference, b.user_id, b.vehicle_id,
                               b.booking_date, b.start_time, b.end_time, b.status,
                               c.id AS charger_id, c.charger_identifier, c.power_rating_kw,
                               v.vehicle_number, u.full_name AS driver_name
                        FROM bookings b
                        JOIN chargers c ON b.charger_id = c.id
                        JOIN vehicles v ON b.vehicle_id = v.id
                        JOIN users u ON b.user_id = u.id
                        WHERE b.station_id = %s AND b.status = 'CHARGING'
                    """, (st["id"],))
                    active_sessions = cursor.fetchall()
                    for booking in active_sessions:
                        booking["booking_date"] = str(booking["booking_date"])
                        booking["start_time"] = str(booking["start_time"])[:5]
                        booking["end_time"] = str(booking["end_time"])[:5]
                        booking["power_rating_kw"] = float(booking["power_rating_kw"])

                    conflicts.append({
                        "conflict_id": f"CONF-GRD-{st['id']}",
                        "category": "GRID_OVERLOAD",
                        "conflict_type": "Grid Capacity Overload",
                        "severity": "CRITICAL",
                        "station_id": st["id"],
                        "station_name": st["station_name"],
                        "charger_id": None,
                        "charger_identifier": None,
                        "current_load_kw": curr_load,
                        "max_grid_capacity_kw": max_grid,
                        "utilization_percent": utilization,
                        "overload_margin_kw": overload_margin,
                        "impact_summary": f"Station grid overload! Current load ({curr_load} kW) exceeds maximum capacity ({max_grid} kW) by {overload_margin} kW.",
                        "active_charging_sessions": active_sessions,
                        "affected_bookings": active_sessions,
                        "action_required": "SHED_LOAD_OR_THROTTLE",
                        "detected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
                elif utilization >= 90.0:
                    # Warning: Nearing max capacity threshold
                    conflicts.append({
                        "conflict_id": f"CONF-WRN-GRD-{st['id']}",
                        "category": "GRID_OVERLOAD",
                        "conflict_type": "High Grid Utilization Warning",
                        "severity": "WARNING",
                        "station_id": st["id"],
                        "station_name": st["station_name"],
                        "charger_id": None,
                        "charger_identifier": None,
                        "current_load_kw": curr_load,
                        "max_grid_capacity_kw": max_grid,
                        "utilization_percent": utilization,
                        "impact_summary": f"Station grid load at {utilization}% capacity ({curr_load}/{max_grid} kW). Additional allocations restricted.",
                        "action_required": "MONITOR_GRID_LOAD",
                        "detected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })

            # -------------------------------------------------------------
            # Category 3: Schedule Overlap & Double Booking Audit
            # -------------------------------------------------------------
            cursor.execute("""
                SELECT b1.id AS b1_id, b1.booking_reference AS b1_ref,
                       b1.vehicle_id AS b1_vehicle_id, b1.user_id AS b1_user_id,
                       b1.status AS b1_status, v1.vehicle_number AS b1_vehicle_number,
                       u1.full_name AS b1_driver_name,
                       b2.id AS b2_id, b2.booking_reference AS b2_ref,
                       b2.vehicle_id AS b2_vehicle_id, b2.user_id AS b2_user_id,
                       b2.status AS b2_status, v2.vehicle_number AS b2_vehicle_number,
                       u2.full_name AS b2_driver_name,
                       b1.charger_id, c.charger_identifier, s.id AS station_id, s.station_name,
                       b1.booking_date, b1.start_time AS b1_start, b1.end_time AS b1_end,
                       b2.start_time AS b2_start, b2.end_time AS b2_end
                FROM bookings b1
                JOIN bookings b2 ON b1.charger_id = b2.charger_id
                                AND b1.booking_date = b2.booking_date
                                AND b1.id < b2.id
                JOIN chargers c ON b1.charger_id = c.id
                JOIN stations s ON b1.station_id = s.id
                JOIN vehicles v1 ON b1.vehicle_id = v1.id
                JOIN users u1 ON b1.user_id = u1.id
                JOIN vehicles v2 ON b2.vehicle_id = v2.id
                JOIN users u2 ON b2.user_id = u2.id
                WHERE b1.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                  AND b2.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                  AND (b1.start_time < b2.end_time AND b1.end_time > b2.start_time)
            """)
            double_bookings = cursor.fetchall()

            for db in double_bookings:
                conflicts.append({
                    "conflict_id": f"CONF-DBL-{db['b1_id']}-{db['b2_id']}",
                    "category": "SCHEDULE_CONFLICT",
                    "conflict_type": "Double Booking Overlap",
                    "severity": "CRITICAL",
                    "station_id": db["station_id"],
                    "station_name": db["station_name"],
                    "charger_id": db["charger_id"],
                    "charger_identifier": db["charger_identifier"],
                    "impact_summary": f"Overlapping confirmed slots on port {db['charger_identifier']}: {db['b1_ref']} ({str(db['b1_start'])[:5]}-{str(db['b1_end'])[:5]}) collides with {db['b2_ref']} ({str(db['b2_start'])[:5]}-{str(db['b2_end'])[:5]}).",
                    "affected_bookings": [
                        {
                            "booking_id": db["b1_id"],
                            "booking_reference": db["b1_ref"],
                            "vehicle_id": db["b1_vehicle_id"],
                            "vehicle_number": db["b1_vehicle_number"],
                            "driver_name": db["b1_driver_name"],
                            "status": db["b1_status"],
                            "booking_date": str(db["booking_date"]),
                            "start_time": str(db["b1_start"])[:5],
                            "end_time": str(db["b1_end"])[:5]
                        },
                        {
                            "booking_id": db["b2_id"],
                            "booking_reference": db["b2_ref"],
                            "vehicle_id": db["b2_vehicle_id"],
                            "vehicle_number": db["b2_vehicle_number"],
                            "driver_name": db["b2_driver_name"],
                            "status": db["b2_status"],
                            "booking_date": str(db["booking_date"]),
                            "start_time": str(db["b2_start"])[:5],
                            "end_time": str(db["b2_end"])[:5]
                        }
                    ],
                    "action_required": "RESCHEDULE_CONFLICTING_BOOKING",
                    "detected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })

            # -------------------------------------------------------------
            # Aggregate Summary Metrics
            # -------------------------------------------------------------
            critical_count = sum(1 for c in conflicts if c["severity"] == "CRITICAL")
            warning_count = sum(1 for c in conflicts if c["severity"] == "WARNING")
            system_status = "CRITICAL" if critical_count > 0 else ("WARNING" if warning_count > 0 else "NOMINAL")

            total_impacted_bookings = sum(c.get("impacted_bookings_count", 0) for c in conflicts if c["category"] == "CHARGER_FAILURE")

            return {
                "scan_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "system_status": system_status,
                "summary": {
                    "total_conflicts": len(conflicts),
                    "critical_conflicts": critical_count,
                    "warning_conflicts": warning_count,
                    "faulty_chargers_count": len(faulty_chargers),
                    "grid_overloads_count": grid_overload_count,
                    "impacted_bookings_count": total_impacted_bookings,
                    "double_bookings_count": len(double_bookings)
                },
                "conflicts": conflicts
            }

        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def simulate_charger_fault(cls, charger_id, fault_code="ERR_COMM_TIMEOUT", notes=None):
        """
        Simulates physical hardware failure or communication loss on a charger.
        Marks charger as FAULTY, identifies disrupted bookings, adjusts load if actively charging,
        and records an immutable CHARGER_FAILURE audit log event.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            conn.autocommit = False
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT c.id, c.station_id, c.charger_identifier, c.charger_type,
                       c.power_rating_kw, c.status, s.station_name, s.current_load_kw
                FROM chargers c
                JOIN stations s ON c.station_id = s.id
                WHERE c.id = %s
                FOR UPDATE
            """, (charger_id,))
            charger = cursor.fetchone()

            if not charger:
                raise ValueError(f"Charger #{charger_id} not found.")

            station_id = charger["station_id"]
            charger_power = float(charger["power_rating_kw"])
            curr_load = float(charger["current_load_kw"])

            # 1. Update charger status to FAULTY
            cursor.execute("UPDATE chargers SET status = 'FAULTY', updated_at = NOW() WHERE id = %s", (charger_id,))

            # 2. Find and flag all active/confirmed bookings on this charger
            cursor.execute("""
                SELECT b.id, b.booking_reference, b.user_id, b.status, b.priority, v.vehicle_number
                FROM bookings b
                JOIN vehicles v ON b.vehicle_id = v.id
                WHERE b.charger_id = %s
                  AND b.status IN ('CONFIRMED', 'CHARGING')
                  AND b.booking_date >= CURDATE()
                FOR UPDATE
            """, (charger_id,))
            impacted = cursor.fetchall()

            # If the charger was actively CHARGING, mark booking as FAILED and deduct power from station load
            has_charging = any(b["status"] == "CHARGING" for b in impacted)
            if has_charging:
                new_load = max(0.0, round(curr_load - charger_power, 2))
                cursor.execute("UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s", (new_load, station_id))

            # Mark impacted bookings as FAILED so Auto-Recovery Engine (Phase 11) can reschedule them
            impacted_refs = []
            for b in impacted:
                impacted_refs.append(b["booking_reference"])
                cursor.execute("""
                    UPDATE bookings
                    SET status = 'FAILED', updated_at = NOW()
                    WHERE id = %s
                """, (b["id"],))

            # 3. Insert audit log
            meta = json.dumps({
                "charger_id": charger_id,
                "charger_identifier": charger["charger_identifier"],
                "fault_code": fault_code,
                "impacted_bookings": impacted_refs,
                "notes": notes or "Automated fault detection or administrator simulated fault."
            })
            cursor.execute("""
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, charger_id, description, metadata_json
                ) VALUES ('CHARGER_FAILURE', 'CRITICAL', NULL, %s, %s, %s, %s)
            """, (
                station_id, charger_id,
                f"Hardware fault detected on charger {charger['charger_identifier']} ({charger['charger_type']}). Marked FAULTY. {len(impacted_refs)} booking(s) disrupted.",
                meta
            ))

            conn.commit()

            return {
                "status": "success",
                "charger_id": charger_id,
                "charger_identifier": charger["charger_identifier"],
                "new_status": "FAULTY",
                "fault_code": fault_code,
                "impacted_bookings_count": len(impacted),
                "impacted_bookings": impacted_refs,
                "message": f"Charger {charger['charger_identifier']} marked FAULTY. {len(impacted)} booking(s) flagged for auto-recovery."
            }

        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def resolve_charger_fault(cls, charger_id):
        """
        Restores a faulty charger to AVAILABLE status.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            conn.autocommit = False
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT id, station_id, charger_identifier, status FROM chargers WHERE id = %s FOR UPDATE", (charger_id,))
            charger = cursor.fetchone()
            if not charger:
                raise ValueError(f"Charger #{charger_id} not found.")

            cursor.execute("UPDATE chargers SET status = 'AVAILABLE', updated_at = NOW() WHERE id = %s", (charger_id,))

            meta = json.dumps({
                "charger_id": charger_id,
                "charger_identifier": charger["charger_identifier"],
                "previous_status": charger["status"],
                "resolved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            cursor.execute("""
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, charger_id, description, metadata_json
                ) VALUES ('STATUS_CHANGE', 'INFO', NULL, %s, %s, %s, %s)
            """, (
                charger["station_id"], charger_id,
                f"Charger {charger['charger_identifier']} fault resolved. Status restored to AVAILABLE.",
                meta
            ))

            conn.commit()
            return {
                "status": "success",
                "charger_id": charger_id,
                "charger_identifier": charger["charger_identifier"],
                "new_status": "AVAILABLE",
                "message": f"Charger {charger['charger_identifier']} restored to AVAILABLE."
            }

        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def simulate_grid_overload(cls, station_id, overload_kw=25.0):
        """
        Simulates a transformer grid capacity overload at a station for testing conflict monitoring.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            conn.autocommit = False
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT id, station_name, max_grid_capacity_kw, current_load_kw FROM stations WHERE id = %s FOR UPDATE", (station_id,))
            st = cursor.fetchone()
            if not st:
                raise ValueError(f"Station #{station_id} not found.")

            max_grid = float(st["max_grid_capacity_kw"])
            new_load = max_grid + float(overload_kw)

            cursor.execute("UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s", (new_load, station_id))

            meta = json.dumps({
                "station_id": station_id,
                "station_name": st["station_name"],
                "max_grid_capacity_kw": max_grid,
                "current_load_kw": new_load,
                "overload_margin_kw": float(overload_kw)
            })
            cursor.execute("""
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, description, metadata_json
                ) VALUES ('GRID_OVERLOAD', 'CRITICAL', NULL, %s, %s, %s)
            """, (
                station_id,
                f"GRID OVERLOAD at {st['station_name']}! Load ({new_load} kW) exceeds capacity ({max_grid} kW) by {overload_kw} kW.",
                meta
            ))

            conn.commit()
            return {
                "status": "success",
                "station_id": station_id,
                "station_name": st["station_name"],
                "max_grid_capacity_kw": max_grid,
                "current_load_kw": new_load,
                "overload_margin_kw": float(overload_kw),
                "message": f"Station {st['station_name']} simulated overload to {new_load} kW (Capacity: {max_grid} kW)."
            }

        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def resolve_grid_overload(cls, station_id, target_load_kw=0.0):
        """
        Restores station grid load to safe normal capacity.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            conn.autocommit = False
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT id, station_name, max_grid_capacity_kw FROM stations WHERE id = %s FOR UPDATE", (station_id,))
            st = cursor.fetchone()
            if not st:
                raise ValueError(f"Station #{station_id} not found.")

            cursor.execute("UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s", (target_load_kw, station_id))

            meta = json.dumps({
                "station_id": station_id,
                "target_load_kw": float(target_load_kw)
            })
            cursor.execute("""
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, description, metadata_json
                ) VALUES ('STATUS_CHANGE', 'INFO', NULL, %s, %s, %s)
            """, (
                station_id,
                f"Station {st['station_name']} grid load restored to safe level ({target_load_kw} kW).",
                meta
            ))

            conn.commit()
            return {
                "status": "success",
                "station_id": station_id,
                "station_name": st["station_name"],
                "current_load_kw": float(target_load_kw),
                "message": f"Grid load at {st['station_name']} restored to safe level."
            }

        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_conflict_audit_logs(cls, limit=20):
        """
        Fetches the latest conflict and fault events from audit_logs.
        """
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT a.id, a.event_type, a.severity, a.user_id, a.station_id,
                       a.charger_id, a.booking_id, a.description, a.metadata_json, a.created_at,
                       s.station_name, c.charger_identifier
                FROM audit_logs a
                LEFT JOIN stations s ON a.station_id = s.id
                LEFT JOIN chargers c ON a.charger_id = c.id
                WHERE a.event_type IN ('CHARGER_FAILURE', 'GRID_OVERLOAD', 'DOUBLE_BOOKING_PREVENTED', 'AUTO_RECOVERY', 'SYSTEM_ALERT')
                ORDER BY a.id DESC
                LIMIT %s
            """, (limit,))
            rows = cursor.fetchall()
            for r in rows:
                if r.get("created_at"):
                    r["created_at"] = str(r["created_at"])
            return rows

        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()
