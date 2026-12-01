"""
Engine 1 – DSA: Data Structures, Priority Scheduling & Greedy Optimization
=============================================================================
Encapsulates:
  - Multi-level priority scheduling (Emergency Level 3 preemption over Level 1 Regular)
  - Dynamic FIFO queue position management and live wait-time estimation
  - Multi-constraint greedy charger allocation algorithm (best-fit slack minimization)
  - Station grid capacity lookahead and constraint evaluation
  - Automatic recovery algorithms:
      * Strategy 1: Greedy in-station alternative charger reallocation
      * Strategy 2: Prioritized waiting queue fallback with elevated priority
"""

import json
import uuid
from datetime import date, datetime, time, timedelta

from engines.engine2.engine import AuditEngine, DatabaseEngine


# ---------------------------------------------------------------------------
# Engine 1 Component A: FIFO & Priority Queue Management
# ---------------------------------------------------------------------------

class QueueEngine:
    """
    Manages waiting queues with strict Emergency Preemption and FIFO ordering.
    Emergency vehicles (Level 3) preempt Normal vehicles (Level 1), maintaining
    strict FIFO arrival ordering within the same priority level.
    """

    @staticmethod
    def get_priority_level(is_emergency):
        """Return priority level: 3 for emergency vehicles, 1 for regular vehicles."""
        return 3 if bool(is_emergency) else 1

    @staticmethod
    def recalculate_positions(station_id, cursor):
        """
        Internal transaction helper to update queue_position integers
        ordered by priority_level DESC, joined_at ASC, id ASC.
        """
        cursor.execute(
            """
            SELECT id FROM waiting_queue
            WHERE station_id = %s AND status = 'WAITING'
            ORDER BY priority_level DESC, joined_at ASC, id ASC
            """,
            (station_id,),
        )
        rows = cursor.fetchall()
        for idx, row in enumerate(rows, start=1):
            cursor.execute(
                """
                UPDATE waiting_queue
                SET queue_position = %s
                WHERE id = %s
                """,
                (idx, row["id"]),
            )

    @classmethod
    def enqueue_request(cls, user_id, vehicle_id, station_id, energy_demanded_kwh=None):
        """
        Enqueues a new EV charging request.
        Validates vehicle ownership, enforces authorization rules on emergency status,
        and places the vehicle into the FIFO priority queue.
        """
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            # 1. Verify station exists and is operational
            cursor.execute(
                "SELECT id, station_name, status FROM stations WHERE id = %s",
                (station_id,),
            )
            station = cursor.fetchone()
            if not station:
                raise ValueError(f"Station #{station_id} does not exist.")
            if station["status"] == "OFFLINE":
                raise ValueError(
                    f"Station '{station['station_name']}' is currently offline. Queue unavailable."
                )

            # 2. Verify vehicle exists and belongs to the user
            cursor.execute(
                """
                SELECT id, user_id, vehicle_number, model_name, charging_type, is_emergency,
                       is_active
                FROM vehicles WHERE id = %s FOR UPDATE
                """,
                (vehicle_id,),
            )
            vehicle = cursor.fetchone()
            if not vehicle:
                raise ValueError(f"Vehicle #{vehicle_id} does not exist.")
            if vehicle["user_id"] != user_id:
                raise PermissionError("Access denied. You can only queue your own vehicles.")
            if not vehicle["is_active"]:
                raise ValueError(
                    f"Vehicle '{vehicle['vehicle_number']}' is inactive and cannot join the queue."
                )

            # 3. Check for existing active WAITING request for this vehicle
            cursor.execute(
                """
                SELECT q.id, q.station_id, q.queue_position
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                WHERE b.vehicle_id = %s AND q.status = 'WAITING'
                """,
                (vehicle_id,),
            )
            existing_queue = cursor.fetchone()
            if existing_queue:
                raise ValueError(
                    f"Vehicle '{vehicle['vehicle_number']}' already has an active queue entry "
                    f"at Station #{existing_queue['station_id']} (Position #{existing_queue['queue_position']})."
                )

            # 4. Determine Priority Level based on Vehicle Authorization
            is_emergency = bool(vehicle["is_emergency"])
            priority_level = cls.get_priority_level(is_emergency)
            booking_priority = "EMERGENCY" if is_emergency else "REGULAR"

            # 5. Create Booking Record (PENDING)
            today_date = datetime.now().date()
            current_time = datetime.now().time()
            end_time = time((current_time.hour + 1) % 24, current_time.minute)
            ref_code = f"BK-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            insert_booking_sql = """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id,
                    booking_date, start_time, end_time, priority, status, energy_demanded_kwh
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PENDING', %s)
            """
            cursor.execute(
                insert_booking_sql,
                (
                    ref_code,
                    user_id,
                    vehicle_id,
                    station_id,
                    today_date,
                    current_time,
                    end_time,
                    booking_priority,
                    energy_demanded_kwh,
                ),
            )
            booking_id = cursor.lastrowid

            # 6. Insert into Waiting Queue
            insert_queue_sql = """
                INSERT INTO waiting_queue (
                    booking_id, station_id, priority_level, queue_position, status
                ) VALUES (%s, %s, %s, 1, 'WAITING')
            """
            cursor.execute(insert_queue_sql, (booking_id, station_id, priority_level))
            queue_id = cursor.lastrowid

            # 7. Recalculate dynamic positions for this station
            cls.recalculate_positions(station_id, cursor)

            cursor.execute(
                "SELECT queue_position, joined_at FROM waiting_queue WHERE id = %s",
                (queue_id,),
            )
            updated_info = cursor.fetchone()

            conn.commit()

            return {
                "queue_id": queue_id,
                "booking_id": booking_id,
                "booking_reference": ref_code,
                "station_id": station_id,
                "station_name": station["station_name"],
                "vehicle_id": vehicle_id,
                "vehicle_number": vehicle["vehicle_number"],
                "priority_level": priority_level,
                "priority_label": booking_priority,
                "is_emergency": is_emergency,
                "queue_position": updated_info["queue_position"],
                "joined_at": (
                    updated_info["joined_at"].strftime("%Y-%m-%d %H:%M:%S")
                    if updated_info["joined_at"]
                    else None
                ),
                "status": "WAITING",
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
    def get_ordered_queue(
        cls,
        station_id=None,
        status="WAITING",
        user_id=None,
        is_admin=True,
    ):
        """
        Retrieves the waiting queue ordered strictly by:
          1. priority_level DESC (Emergency Level 3 first, then Regular Level 1)
          2. joined_at ASC (Strict FIFO arrival timestamp)
          3. id ASC (Deterministic tie-breaker)
        """
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            query = """
                SELECT q.id AS queue_id, q.booking_id, q.station_id, q.priority_level,
                       q.queue_position, q.status, q.joined_at,
                       b.booking_reference, b.user_id, b.energy_demanded_kwh,
                       u.full_name AS driver_name, u.email AS driver_email,
                       v.id AS vehicle_id, v.vehicle_number, v.model_name,
                       v.charging_type, v.current_battery_percentage, v.is_emergency,
                       s.station_name, s.location AS station_location
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN users u ON b.user_id = u.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON q.station_id = s.id
                WHERE 1=1
            """
            params = []
            if station_id and str(station_id).isdigit():
                query += " AND q.station_id = %s"
                params.append(int(station_id))
            if not is_admin:
                query += " AND b.user_id = %s"
                params.append(user_id)
            if status:
                query += " AND q.status = %s"
                params.append(status.upper())

            query += " ORDER BY q.priority_level DESC, q.joined_at ASC, q.id ASC"
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()

            for idx, r in enumerate(rows, start=1):
                r["calculated_position"] = idx
                r["priority_label"] = "EMERGENCY" if r["priority_level"] == 3 else "NORMAL"
                r["is_emergency"] = bool(r["is_emergency"])
                r["energy_demanded_kwh"] = (
                    float(r["energy_demanded_kwh"])
                    if r["energy_demanded_kwh"] is not None
                    else None
                )
                r["current_battery_percentage"] = float(r["current_battery_percentage"])
                if r.get("joined_at"):
                    r["joined_at"] = r["joined_at"].strftime("%Y-%m-%d %H:%M:%S")

            return rows
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_queue_entry_by_id(cls, queue_id, user_id=None, is_admin=True):
        """Retrieves a single queue entry with dynamic calculated position."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            query = """
                SELECT q.id AS queue_id, q.booking_id, q.station_id, q.priority_level,
                       q.queue_position, q.status, q.joined_at,
                       b.booking_reference, b.user_id, b.energy_demanded_kwh,
                       u.full_name AS driver_name, u.email AS driver_email,
                       v.id AS vehicle_id, v.vehicle_number, v.model_name,
                       v.charging_type, v.current_battery_percentage, v.is_emergency,
                       s.station_name, s.location AS station_location
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN users u ON b.user_id = u.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON q.station_id = s.id
                WHERE q.id = %s
            """
            params = [queue_id]
            if not is_admin:
                query += " AND b.user_id = %s"
                params.append(user_id)
            cursor.execute(query, tuple(params))
            entry = cursor.fetchone()
            if not entry:
                return None

            entry["priority_label"] = "EMERGENCY" if entry["priority_level"] == 3 else "NORMAL"
            entry["is_emergency"] = bool(entry["is_emergency"])
            if entry.get("joined_at"):
                entry["joined_at"] = entry["joined_at"].strftime("%Y-%m-%d %H:%M:%S")

            if entry["status"] == "WAITING":
                cursor.execute(
                    """
                    SELECT COUNT(*) AS ahead_count
                    FROM waiting_queue
                    WHERE station_id = %s AND status = 'WAITING'
                      AND (
                          priority_level > %s OR
                          (priority_level = %s AND joined_at < %s) OR
                          (priority_level = %s AND joined_at = %s AND id < %s)
                      )
                    """,
                    (
                        entry["station_id"],
                        entry["priority_level"],
                        entry["priority_level"],
                        entry["joined_at"],
                        entry["priority_level"],
                        entry["joined_at"],
                        entry["queue_id"],
                    ),
                )
                ahead = cursor.fetchone()["ahead_count"]
                entry["calculated_position"] = ahead + 1
            else:
                entry["calculated_position"] = 0

            return entry
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_position_metrics(cls, queue_id, user_id=None, is_admin=True):
        """Calculates precise position in queue and estimated wait time."""
        entry = cls.get_queue_entry_by_id(queue_id, user_id=user_id, is_admin=is_admin)
        if not entry:
            return None

        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT COUNT(*) AS total_waiting
                FROM waiting_queue
                WHERE station_id = %s AND status = 'WAITING'
                """,
                (entry["station_id"],),
            )
            total = cursor.fetchone()["total_waiting"]

            pos = entry["calculated_position"]
            wait_estimate = (pos - 1) * 30 if pos > 1 else 0

            return {
                "queue_id": queue_id,
                "station_id": entry["station_id"],
                "station_name": entry["station_name"],
                "vehicle_number": entry["vehicle_number"],
                "status": entry["status"],
                "queue_position": pos,
                "total_waiting": total,
                "priority_level": entry["priority_level"],
                "priority_label": entry["priority_label"],
                "estimated_wait_minutes": wait_estimate,
            }
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def cancel_request(cls, queue_id, user_id, is_admin=False):
        """Safely cancels a queue request and recalculates positions."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT q.id, q.booking_id, q.station_id, q.status, b.user_id, v.vehicle_number
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN vehicles v ON b.vehicle_id = v.id
                WHERE q.id = %s
                """,
                (queue_id,),
            )
            entry = cursor.fetchone()
            if not entry:
                raise ValueError(f"Queue request #{queue_id} not found.")

            if not is_admin and entry["user_id"] != user_id:
                raise PermissionError(
                    "Access denied. You can only cancel your own charging requests."
                )
            if entry["status"] != "WAITING":
                raise ValueError(
                    f"Cannot cancel request in status '{entry['status']}'. Only WAITING requests can be cancelled."
                )

            cursor.execute(
                "UPDATE waiting_queue SET status = 'CANCELLED' WHERE id = %s",
                (queue_id,),
            )
            cursor.execute(
                "UPDATE bookings SET status = 'CANCELLED' WHERE id = %s",
                (entry["booking_id"],),
            )

            cls.recalculate_positions(entry["station_id"], cursor)
            conn.commit()

            return {
                "queue_id": queue_id,
                "vehicle_number": entry["vehicle_number"],
                "message": "Charging request cancelled successfully.",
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
    def process_next(cls, station_id=None):
        """
        Concurrency-safe next request processing using OS principles.
        Selects candidate with highest priority (Level 3 > Level 1), then FIFO.
        Locks candidate record with FOR UPDATE to prevent race conditions.
        """
        from backend.services.notification_service import NotificationService

        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            query = """
                SELECT q.id AS queue_id, q.booking_id, q.station_id, q.priority_level,
                       b.booking_reference, b.user_id, v.vehicle_number, v.model_name,
                       v.charging_type, v.is_emergency, s.station_name
                FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON q.station_id = s.id
                WHERE q.status = 'WAITING'
            """
            params = []
            if station_id and str(station_id).isdigit():
                query += " AND q.station_id = %s"
                params.append(int(station_id))

            query += " ORDER BY q.priority_level DESC, q.joined_at ASC, q.id ASC LIMIT 1 FOR UPDATE"
            cursor.execute(query, tuple(params))
            candidate = cursor.fetchone()

            if not candidate:
                conn.rollback()
                return None

            cursor.execute(
                """
                UPDATE waiting_queue
                SET status = 'ALLOCATED', updated_at = NOW()
                WHERE id = %s
                """,
                (candidate["queue_id"],),
            )
            cursor.execute(
                """
                UPDATE bookings
                SET status = 'CONFIRMED', allocated_at = NOW()
                WHERE id = %s
                """,
                (candidate["booking_id"],),
            )

            NotificationService.enqueue_for_booking(cursor, candidate["booking_id"])
            cls.recalculate_positions(candidate["station_id"], cursor)
            conn.commit()

            candidate["priority_label"] = (
                "EMERGENCY" if candidate["priority_level"] == 3 else "NORMAL"
            )
            candidate["is_emergency"] = bool(candidate["is_emergency"])
            candidate["message"] = (
                f"Processed vehicle {candidate['vehicle_number']} "
                f"({candidate['priority_label']}) according to priority and FIFO."
            )
            return candidate
        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()


# ---------------------------------------------------------------------------
# Engine 1 Component B: Greedy Charger Allocation Algorithm
# ---------------------------------------------------------------------------

class GreedyAllocationEngine:
    """
    Implements greedy charger allocation with hard constraints:
      1. Station match
      2. Status AVAILABLE
      3. Connector compatibility
      4. Suitable power rating
      5. Grid capacity within bounds
      6. No time-slot overlap
      7. Priority & FIFO compliance
    """

    @staticmethod
    def calculate_greedy_score(charger_power, target_power):
        """
        Greedy scoring function:
        Minimizes unused compatible charging capacity (slack).
        If charger_power >= target_power, slack = charger_power - target_power.
        If charger_power < target_power, penalty = (target_power - charger_power) * 2.
        Lower score = better match.
        """
        if charger_power >= target_power:
            return charger_power - target_power
        else:
            return (target_power - charger_power) * 2.0

    @staticmethod
    def time_value(value):
        """Standardizes a time representation to datetime.time."""
        if isinstance(value, time):
            return value
        if isinstance(value, timedelta):
            seconds = int(value.total_seconds()) % (24 * 60 * 60)
            return time(seconds // 3600, (seconds % 3600) // 60, seconds % 60)
        if isinstance(value, str):
            parts = value.strip().split(":")
            return time(
                int(parts[0]),
                int(parts[1]),
                int(parts[2]) if len(parts) > 2 else 0,
            )
        raise ValueError(f"Cannot parse time value: {value}")

    @classmethod
    def grid_capacity_allows(
        cls,
        station_id,
        charger_power_kw,
        booking_date,
        start_time_val,
        end_time_val,
        station=None,
        cursor=None,
        exclude_booking_id=None,
    ):
        """Check station grid load across the requested slot's existing reservations."""
        close_connection = False
        conn = None
        if cursor is None:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)
            close_connection = True

        try:
            if station is None:
                cursor.execute(
                    """
                    SELECT max_grid_capacity_kw, current_load_kw
                    FROM stations
                    WHERE id = %s
                    """,
                    (station_id,),
                )
                station = cursor.fetchone()
            if not station:
                return False

            slot_start = cls.time_value(start_time_val)
            slot_end = cls.time_value(end_time_val)
            max_grid = float(station["max_grid_capacity_kw"])
            current_load = float(station["current_load_kw"])

            query = """
                SELECT b.id, b.start_time, b.end_time, c.power_rating_kw
                FROM bookings b
                JOIN chargers c ON b.charger_id = c.id
                WHERE b.station_id = %s
                  AND b.booking_date = %s
                  AND b.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                  AND b.start_time < %s
                  AND b.end_time > %s
            """
            params = [station_id, booking_date, slot_end, slot_start]
            if exclude_booking_id is not None:
                query += " AND b.id != %s"
                params.append(exclude_booking_id)
            query += " FOR UPDATE"
            cursor.execute(query, tuple(params))
            reservations = [
                (
                    cls.time_value(row["start_time"]),
                    cls.time_value(row["end_time"]),
                    float(row["power_rating_kw"]),
                )
                for row in cursor.fetchall()
            ]

            checkpoints = {slot_start}
            for reservation_start, reservation_end, _ in reservations:
                if slot_start < reservation_start < slot_end:
                    checkpoints.add(reservation_start)
                if slot_start < reservation_end < slot_end:
                    checkpoints.add(reservation_end)

            now = datetime.now()
            is_current_slot = (
                str(booking_date) == now.date().isoformat()
                and slot_start <= now.time() < slot_end
            )
            booked_load_now = (
                sum(
                    power
                    for reservation_start, reservation_end, power in reservations
                    if reservation_start <= now.time() < reservation_end
                )
                if is_current_slot
                else 0.0
            )
            untracked_current_load = (
                max(0.0, current_load - booked_load_now) if is_current_slot else 0.0
            )

            for checkpoint in checkpoints:
                reserved_load = sum(
                    power
                    for reservation_start, reservation_end, power in reservations
                    if reservation_start <= checkpoint < reservation_end
                )
                if (
                    reserved_load + untracked_current_load + float(charger_power_kw)
                    > max_grid
                ):
                    return False

            return True
        finally:
            if close_connection:
                cursor.close()
                if conn and conn.is_connected():
                    conn.close()

    @classmethod
    def find_feasible_chargers(
        cls,
        station_id,
        vehicle_id=None,
        charging_type=None,
        booking_date=None,
        start_time_val=None,
        end_time_val=None,
        cursor=None,
        allow_inactive=False,
    ):
        """
        Finds all feasible chargers at a station for a given vehicle/connector type,
        filtering out incompatible connectors, faulty units, and overlapping time bookings.
        """
        close_conn = False
        conn = None
        if cursor is None:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)
            close_conn = True

        try:
            target_power = 50.0
            if vehicle_id:
                cursor.execute(
                    "SELECT charging_type, battery_capacity_kwh, is_active "
                    "FROM vehicles WHERE id = %s",
                    (vehicle_id,),
                )
                v_row = cursor.fetchone()
                if not v_row or (not allow_inactive and not v_row["is_active"]):
                    return []
                charging_type = v_row["charging_type"]
                target_power = 22.0 if charging_type == "Type2_AC" else 60.0

            if not charging_type:
                charging_type = "CCS2_DC"

            cursor.execute(
                "SELECT id, max_grid_capacity_kw, current_load_kw, status FROM stations WHERE id = %s",
                (station_id,),
            )
            station = cursor.fetchone()
            if not station or station["status"] == "OFFLINE":
                return []

            max_grid = float(station["max_grid_capacity_kw"])
            curr_load = float(station["current_load_kw"])

            query = """
                SELECT id, station_id, charger_identifier, charger_type, power_rating_kw, status
                FROM chargers
                WHERE station_id = %s
                  AND status = 'AVAILABLE'
                  AND charger_type = %s
                ORDER BY power_rating_kw ASC
            """
            cursor.execute(query, (station_id, charging_type))
            candidates = cursor.fetchall()

            feasible = []
            today_date = booking_date or datetime.now().date()
            s_time = start_time_val or datetime.now().time()
            e_time = end_time_val or time((s_time.hour + 1) % 24, s_time.minute)

            for c in candidates:
                power = float(c["power_rating_kw"])

                if not cls.grid_capacity_allows(
                    station_id=station_id,
                    charger_power_kw=power,
                    booking_date=booking_date or datetime.now().date(),
                    start_time_val=s_time,
                    end_time_val=e_time,
                    station=station,
                    cursor=cursor,
                ):
                    continue

                overlap_query = """
                    SELECT id FROM bookings
                    WHERE charger_id = %s
                      AND booking_date = %s
                      AND status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                      AND (start_time < %s AND end_time > %s)
                    LIMIT 1
                """
                cursor.execute(overlap_query, (c["id"], today_date, e_time, s_time))
                if cursor.fetchone():
                    continue

                score = cls.calculate_greedy_score(power, target_power)
                feasible.append({
                    "id": c["id"],
                    "station_id": c["station_id"],
                    "charger_identifier": c["charger_identifier"],
                    "charger_type": c["charger_type"],
                    "power_rating_kw": power,
                    "greedy_score": round(score, 2),
                    "unused_capacity_kw": round(max(0, power - target_power), 2),
                    "grid_load_after_kw": round(curr_load + power, 2),
                    "max_grid_capacity_kw": max_grid,
                })

            feasible.sort(key=lambda x: (x["greedy_score"], x["grid_load_after_kw"], x["id"]))
            return feasible
        finally:
            if close_conn and conn:
                cursor.close()
                conn.close()

    @classmethod
    def allocate_next_eligible(cls, station_id=None, queue_id=None):
        """
        Greedy Allocation execution:
          1. Selects next eligible queue request by Priority & FIFO order.
          2. Evaluates feasible chargers against hard constraints.
          3. Greedily selects optimal charger.
          4. Atomically updates booking, charger, station load, and audit log.
        """
        from backend.services.notification_service import NotificationService

        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            if queue_id:
                queue_query = """
                    SELECT q.id AS queue_id, q.booking_id, q.station_id, q.priority_level,
                           b.user_id, b.vehicle_id, b.booking_reference, b.booking_date,
                           b.start_time, b.end_time, b.energy_demanded_kwh,
                           v.vehicle_number, v.model_name, v.charging_type, v.is_emergency,
                           s.station_name, s.max_grid_capacity_kw, s.current_load_kw
                    FROM waiting_queue q
                    JOIN bookings b ON q.booking_id = b.id
                    JOIN vehicles v ON b.vehicle_id = v.id
                    JOIN stations s ON q.station_id = s.id
                    WHERE q.id = %s AND q.status = 'WAITING'
                    FOR UPDATE
                """
                cursor.execute(queue_query, (queue_id,))
            else:
                queue_query = """
                    SELECT q.id AS queue_id, q.booking_id, q.station_id, q.priority_level,
                           b.user_id, b.vehicle_id, b.booking_reference, b.booking_date,
                           b.start_time, b.end_time, b.energy_demanded_kwh,
                           v.vehicle_number, v.model_name, v.charging_type, v.is_emergency,
                           s.station_name, s.max_grid_capacity_kw, s.current_load_kw
                    FROM waiting_queue q
                    JOIN bookings b ON q.booking_id = b.id
                    JOIN vehicles v ON b.vehicle_id = v.id
                    JOIN stations s ON q.station_id = s.id
                    WHERE q.status = 'WAITING'
                """
                params = []
                if station_id and str(station_id).isdigit():
                    queue_query += " AND q.station_id = %s"
                    params.append(int(station_id))

                queue_query += " ORDER BY q.priority_level DESC, q.joined_at ASC, q.id ASC LIMIT 1 FOR UPDATE"
                cursor.execute(queue_query, tuple(params))

            req = cursor.fetchone()
            if not req:
                conn.rollback()
                return {
                    "allocated": False,
                    "reason": "No pending requests found in the waiting queue.",
                }

            st_id = req["station_id"]

            cursor.execute(
                "SELECT id, station_name, max_grid_capacity_kw, current_load_kw FROM stations WHERE id = %s FOR UPDATE",
                (st_id,),
            )
            station_locked = cursor.fetchone()

            feasible_chargers = cls.find_feasible_chargers(
                station_id=st_id,
                vehicle_id=req["vehicle_id"],
                charging_type=req["charging_type"],
                booking_date=req["booking_date"],
                start_time_val=req["start_time"],
                end_time_val=req["end_time"],
                cursor=cursor,
                allow_inactive=True,
            )

            if not feasible_chargers:
                conn.rollback()
                priority_text = "EMERGENCY" if req["priority_level"] == 3 else "NORMAL"
                return {
                    "allocated": False,
                    "queue_id": req["queue_id"],
                    "vehicle_number": req["vehicle_number"],
                    "priority": priority_text,
                    "station_name": req["station_name"],
                    "reason": (
                        f"No compatible available charger with sufficient grid capacity "
                        f"at {req['station_name']} for connector {req['charging_type']}."
                    ),
                }

            best_charger = feasible_chargers[0]
            selected_charger_id = best_charger["id"]
            charger_power = best_charger["power_rating_kw"]

            cursor.execute(
                "SELECT id, status FROM chargers WHERE id = %s FOR UPDATE",
                (selected_charger_id,),
            )
            ch_check = cursor.fetchone()
            if not ch_check or ch_check["status"] != "AVAILABLE":
                conn.rollback()
                return {
                    "allocated": False,
                    "reason": "Selected charger was concurrently booked. Re-queued for next cycle.",
                }

            # Atomic updates inside transaction
            cursor.execute(
                """
                UPDATE bookings
                SET charger_id = %s, status = 'CONFIRMED', allocated_at = NOW()
                WHERE id = %s
                """,
                (selected_charger_id, req["booking_id"]),
            )

            cursor.execute(
                """
                UPDATE chargers
                SET status = 'OCCUPIED', updated_at = NOW()
                WHERE id = %s
                """,
                (selected_charger_id,),
            )

            new_load = float(station_locked["current_load_kw"]) + charger_power
            cursor.execute(
                """
                UPDATE stations
                SET current_load_kw = %s, updated_at = NOW()
                WHERE id = %s
                """,
                (new_load, st_id),
            )

            cursor.execute(
                """
                UPDATE waiting_queue
                SET status = 'ALLOCATED', updated_at = NOW()
                WHERE id = %s
                """,
                (req["queue_id"],),
            )

            QueueEngine.recalculate_positions(st_id, cursor)

            meta_json = {
                "queue_id": req["queue_id"],
                "vehicle_number": req["vehicle_number"],
                "charger_identifier": best_charger["charger_identifier"],
                "power_rating_kw": charger_power,
                "greedy_score": best_charger["greedy_score"],
                "station_load_before_kw": float(station_locked["current_load_kw"]),
                "station_load_after_kw": new_load,
                "max_grid_capacity_kw": float(station_locked["max_grid_capacity_kw"]),
            }

            AuditEngine.log_event(
                event_type="CHARGER_ALLOCATED",
                severity="INFO",
                description=(
                    f"Greedy Allocation: Charger {best_charger['charger_identifier']} ({charger_power}kW) "
                    f"allocated to EV {req['vehicle_number']} (Priority: {req['priority_level']})."
                ),
                user_id=req["user_id"],
                station_id=st_id,
                charger_id=selected_charger_id,
                booking_id=req["booking_id"],
                metadata_dict=meta_json,
                cursor=cursor,
            )

            NotificationService.enqueue_for_booking(cursor, req["booking_id"])
            conn.commit()

            return {
                "allocated": True,
                "booking_id": req["booking_id"],
                "booking_reference": req["booking_reference"],
                "queue_id": req["queue_id"],
                "vehicle_number": req["vehicle_number"],
                "priority_level": req["priority_level"],
                "priority_label": (
                    "EMERGENCY" if req["priority_level"] == 3 else "NORMAL"
                ),
                "station_id": st_id,
                "station_name": req["station_name"],
                "charger_id": selected_charger_id,
                "charger_identifier": best_charger["charger_identifier"],
                "charger_type": best_charger["charger_type"],
                "power_rating_kw": charger_power,
                "greedy_score": best_charger["greedy_score"],
                "new_grid_load_kw": new_load,
                "max_grid_capacity_kw": float(station_locked["max_grid_capacity_kw"]),
                "message": (
                    f"Successfully allocated {best_charger['charger_identifier']} "
                    f"({charger_power} kW) to {req['vehicle_number']}."
                ),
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


# ---------------------------------------------------------------------------
# Engine 1 Component C: Automatic Recovery & Rescheduling Engine
# ---------------------------------------------------------------------------

class RecoveryEngine:
    """
    Automatic Recovery & Rescheduling:
      Strategy 1: In-Station Alternative Charger Greedy Reallocation
      Strategy 2: Prioritized Waiting Queue Fallback Preemption
    """

    @classmethod
    def get_recovery_candidates(cls, station_id=None, charger_id=None):
        """Scans for bookings that are currently disrupted."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            query = """
                SELECT b.id, b.booking_reference, b.user_id, b.vehicle_id, b.station_id,
                       b.charger_id, b.booking_date, b.start_time, b.end_time, b.priority,
                       b.status, b.energy_demanded_kwh,
                       u.full_name AS driver_name, u.email AS driver_email,
                       v.vehicle_number, v.model_name, v.charging_type, v.is_emergency,
                       s.station_name, s.max_grid_capacity_kw, s.current_load_kw,
                       c.charger_identifier, c.power_rating_kw, c.status AS charger_status
                FROM bookings b
                JOIN users u ON b.user_id = u.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON b.station_id = s.id
                LEFT JOIN chargers c ON b.charger_id = c.id
                WHERE (
                    b.status = 'FAILED'
                    OR (b.status IN ('CONFIRMED', 'CHARGING') AND (c.status IS NULL OR c.status IN ('FAULTY', 'MAINTENANCE')))
                )
                AND b.booking_date >= CURDATE()
            """
            params = []
            if station_id and str(station_id).isdigit():
                query += " AND b.station_id = %s"
                params.append(int(station_id))
            if charger_id and str(charger_id).isdigit():
                query += " AND b.charger_id = %s"
                params.append(int(charger_id))

            query += " ORDER BY v.is_emergency DESC, b.priority DESC, b.booking_date ASC, b.start_time ASC"
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()

            for r in rows:
                r["booking_date"] = str(r["booking_date"])
                r["start_time"] = str(r["start_time"])[:5]
                r["end_time"] = str(r["end_time"])[:5]
                if r.get("power_rating_kw") is not None:
                    r["power_rating_kw"] = float(r["power_rating_kw"])

            return rows
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def recover_single_booking(cls, booking_id):
        """Executes automatic recovery on a specific disrupted booking."""
        results = cls.recover_disrupted_bookings(booking_id=booking_id)
        if results.get("details"):
            return results["details"][0]
        return {
            "booking_id": booking_id,
            "status": "NO_ACTION",
            "message": f"Booking #{booking_id} does not require recovery.",
        }

    @classmethod
    def recover_disrupted_bookings(cls, station_id=None, charger_id=None, booking_id=None):
        """
        Main recovery pipeline executing Strategy 1 (In-Station Reallocation)
        or Strategy 2 (Prioritized Queue Fallback).
        """
        candidates = cls.get_recovery_candidates(station_id=station_id, charger_id=charger_id)
        if booking_id:
            candidates = [c for c in candidates if c["id"] == int(booking_id)]

        if not candidates:
            return {
                "status": "success",
                "total_candidates": 0,
                "reallocated_count": 0,
                "requeued_count": 0,
                "details": [],
                "message": "No disrupted bookings found requiring recovery.",
            }

        reallocated_count = 0
        requeued_count = 0
        recovery_details = []

        for cand in candidates:
            conn = None
            cursor = None
            try:
                conn = DatabaseEngine.get_connection(autocommit=False)
                cursor = conn.cursor(dictionary=True)

                b_id = cand["id"]
                st_id = cand["station_id"]
                old_ch_id = cand["charger_id"]
                old_ch_code = cand["charger_identifier"] or "N/A"
                c_type = cand["charging_type"]
                b_date = cand["booking_date"]
                s_time = cand["start_time"]
                e_time = cand["end_time"]
                is_emerg = bool(cand["is_emergency"]) or cand["priority"] == "EMERGENCY"

                cursor.execute(
                    "SELECT id, station_name, max_grid_capacity_kw, current_load_kw FROM stations WHERE id = %s FOR UPDATE",
                    (st_id,),
                )
                station = cursor.fetchone()
                curr_load = float(station["current_load_kw"])

                # Strategy 1: In-Station Alternative Charger Greedy Reallocation
                cursor.execute(
                    """
                    SELECT id, charger_identifier, charger_type, power_rating_kw, status
                    FROM chargers
                    WHERE station_id = %s
                      AND id != %s
                      AND status = 'AVAILABLE'
                      AND charger_type = %s
                    ORDER BY power_rating_kw ASC
                    FOR UPDATE
                    """,
                    (st_id, old_ch_id if old_ch_id else 0, c_type),
                )
                feasible_chargers = cursor.fetchall()

                best_alternative = None
                for ch in feasible_chargers:
                    ch_power = float(ch["power_rating_kw"])

                    cursor.execute(
                        """
                        SELECT id FROM bookings
                        WHERE charger_id = %s
                          AND booking_date = %s
                          AND id != %s
                          AND status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                          AND (start_time < %s AND end_time > %s)
                        LIMIT 1
                        """,
                        (ch["id"], b_date, b_id, e_time, s_time),
                    )
                    if cursor.fetchone():
                        continue

                    if not GreedyAllocationEngine.grid_capacity_allows(
                        station_id=st_id,
                        charger_power_kw=ch_power,
                        booking_date=b_date,
                        start_time_val=s_time,
                        end_time_val=e_time,
                        station=station,
                        cursor=cursor,
                        exclude_booking_id=b_id,
                    ):
                        continue

                    best_alternative = ch
                    break

                if best_alternative:
                    new_ch_id = best_alternative["id"]
                    new_ch_code = best_alternative["charger_identifier"]
                    new_ch_power = float(best_alternative["power_rating_kw"])

                    cursor.execute(
                        """
                        UPDATE bookings
                        SET charger_id = %s,
                            status = 'RESCHEDULED',
                            allocated_at = NOW(),
                            updated_at = NOW()
                        WHERE id = %s
                        """,
                        (new_ch_id, b_id),
                    )

                    today_str = str(date.today())
                    now_time = datetime.now().time().strftime("%H:%M")
                    if b_date == today_str and s_time <= now_time <= e_time:
                        cursor.execute(
                            "UPDATE chargers SET status = 'OCCUPIED', updated_at = NOW() WHERE id = %s",
                            (new_ch_id,),
                        )
                        new_load = curr_load + new_ch_power
                        cursor.execute(
                            "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                            (new_load, st_id),
                        )

                    meta = {
                        "booking_id": b_id,
                        "booking_reference": cand["booking_reference"],
                        "strategy": "IN_STATION_ALTERNATIVE_REALLOCATION",
                        "original_charger": old_ch_code,
                        "new_charger": new_ch_code,
                        "power_rating_kw": new_ch_power,
                        "vehicle_number": cand["vehicle_number"],
                        "priority": cand["priority"],
                    }
                    AuditEngine.log_event(
                        event_type="AUTO_RECOVERY",
                        severity="INFO",
                        description=(
                            f"Auto-Recovery: Reallocated booking {cand['booking_reference']} "
                            f"from faulty port {old_ch_code} to {new_ch_code} ({new_ch_power} kW)."
                        ),
                        user_id=cand["user_id"],
                        station_id=st_id,
                        charger_id=new_ch_id,
                        booking_id=b_id,
                        metadata_dict=meta,
                        cursor=cursor,
                    )

                    conn.commit()
                    reallocated_count += 1
                    recovery_details.append({
                        "booking_id": b_id,
                        "booking_reference": cand["booking_reference"],
                        "vehicle_number": cand["vehicle_number"],
                        "strategy": "REALLOCATED",
                        "status": "RESCHEDULED",
                        "original_charger": old_ch_code,
                        "new_charger": new_ch_code,
                        "power_rating_kw": new_ch_power,
                        "message": f"Successfully reallocated to alternative port {new_ch_code} ({new_ch_power} kW).",
                    })

                else:
                    # Strategy 2: Prioritized Waiting Queue Fallback
                    p_level = 3 if is_emerg else 2

                    cursor.execute(
                        "SELECT id, queue_position FROM waiting_queue WHERE booking_id = %s",
                        (b_id,),
                    )
                    existing_q = cursor.fetchone()

                    if existing_q:
                        cursor.execute(
                            """
                            UPDATE waiting_queue
                            SET priority_level = %s, status = 'WAITING', updated_at = NOW()
                            WHERE id = %s
                            """,
                            (p_level, existing_q["id"]),
                        )
                    else:
                        cursor.execute(
                            """
                            INSERT INTO waiting_queue (booking_id, station_id, priority_level, queue_position, status, joined_at)
                            VALUES (%s, %s, %s, 1, 'WAITING', NOW())
                            """,
                            (b_id, st_id, p_level),
                        )

                    QueueEngine.recalculate_positions(st_id, cursor)

                    cursor.execute(
                        """
                        UPDATE bookings
                        SET charger_id = NULL,
                            status = 'RESCHEDULED',
                            updated_at = NOW()
                        WHERE id = %s
                        """,
                        (b_id,),
                    )

                    meta = {
                        "booking_id": b_id,
                        "booking_reference": cand["booking_reference"],
                        "strategy": "QUEUE_PREEMPTION_FALLBACK",
                        "original_charger": old_ch_code,
                        "priority_level": p_level,
                        "vehicle_number": cand["vehicle_number"],
                    }
                    AuditEngine.log_event(
                        event_type="AUTO_RECOVERY",
                        severity="WARNING",
                        description=(
                            f"Auto-Recovery: No immediate port free at {station['station_name']}. "
                            f"Booking {cand['booking_reference']} enqueued at priority Level {p_level}."
                        ),
                        user_id=cand["user_id"],
                        station_id=st_id,
                        charger_id=old_ch_id,
                        booking_id=b_id,
                        metadata_dict=meta,
                        cursor=cursor,
                    )

                    conn.commit()
                    requeued_count += 1
                    recovery_details.append({
                        "booking_id": b_id,
                        "booking_reference": cand["booking_reference"],
                        "vehicle_number": cand["vehicle_number"],
                        "strategy": "REQUEUED",
                        "status": "RESCHEDULED",
                        "original_charger": old_ch_code,
                        "new_charger": "FIFO Waiting Queue (Priority Preemption)",
                        "priority_level": p_level,
                        "message": f"Placed into Waiting Queue at Priority Level {p_level}.",
                    })

            except Exception as e:
                if conn:
                    conn.rollback()
                recovery_details.append({
                    "booking_id": cand["id"],
                    "booking_reference": cand["booking_reference"],
                    "strategy": "FAILED",
                    "status": "ERROR",
                    "message": str(e),
                })
            finally:
                if cursor:
                    cursor.close()
                if conn and conn.is_connected():
                    conn.close()

        return {
            "status": "success",
            "total_candidates": len(candidates),
            "reallocated_count": reallocated_count,
            "requeued_count": requeued_count,
            "details": recovery_details,
            "message": (
                f"Auto-Recovery complete: {reallocated_count} reallocated to alternative ports, "
                f"{requeued_count} placed into prioritized queue."
            ),
        }

    @classmethod
    def get_recovery_history(cls, limit=20):
        """Retrieves historical auto-recovery decisions from audit_logs."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT a.id, a.event_type, a.severity, a.user_id, a.station_id,
                       a.charger_id, a.booking_id, a.description, a.metadata_json, a.created_at,
                       b.booking_reference, s.station_name, c.charger_identifier
                FROM audit_logs a
                LEFT JOIN bookings b ON a.booking_id = b.id
                LEFT JOIN stations s ON a.station_id = s.id
                LEFT JOIN chargers c ON a.charger_id = c.id
                WHERE a.event_type = 'AUTO_RECOVERY'
                ORDER BY a.id DESC
                LIMIT %s
                """,
                (limit,),
            )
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


# ---------------------------------------------------------------------------
# Engine 1 Component D: Dijkstra Shortest Path Navigation for Nearby Stations
# ---------------------------------------------------------------------------

class DijkstraRoutingEngine:
    """
    Computes shortest path routes and nearby charging stations for drivers
    using Dijkstra's Shortest Path Algorithm over a weighted road network graph.
    """

    # Road network connecting major charging station hubs
    # (Adjacency list with road segment distances in km)
    NETWORK_EDGES = [
        (1, 5, 4.2),   # Central (MG Rd) <-> Indiranagar
        (1, 8, 4.5),   # Central <-> Malleshwaram
        (1, 4, 5.3),   # Central <-> Koramangala
        (1, 7, 7.8),   # Central <-> Hebbal
        (5, 3, 11.5),  # Indiranagar <-> Whitefield
        (5, 4, 4.8),   # Indiranagar <-> Koramangala
        (4, 2, 3.2),   # Koramangala <-> Silk Board
        (2, 6, 9.8),   # Silk Board <-> Electronic City
        (2, 3, 14.5),  # Silk Board <-> Whitefield (via ORR)
        (8, 7, 5.6),   # Malleshwaram <-> Hebbal
        (7, 3, 16.0),  # Hebbal <-> Whitefield (via Ring Road)
    ]

    @staticmethod
    def haversine_distance(lat1, lon1, lat2, lon2):
        """Calculate great-circle road distance estimate in km."""
        import math
        R = 6371.0  # Earth's radius in km
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
             math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return round(R * c * 1.25, 2)  # Urban road winding factor

    @classmethod
    def find_nearby_stations(cls, driver_lat, driver_lng, stations_list):
        """
        Runs Dijkstra's Algorithm from the driver's location to all stations.
        Returns stations sorted by shortest path distance with travel time estimates and route hops.
        """
        import heapq
        from collections import defaultdict

        if not stations_list:
            return []

        # 1. Build base road network graph
        graph = defaultdict(list)
        for u, v, w in cls.NETWORK_EDGES:
            graph[u].append((v, w))
            graph[v].append((u, w))

        # 2. Connect DRIVER node to all stations via direct road access distances
        driver_node = "DRIVER"
        for s in stations_list:
            s_lat = s.get("latitude")
            s_lng = s.get("longitude")
            if s_lat is not None and s_lng is not None:
                direct_dist = cls.haversine_distance(driver_lat, driver_lng, s_lat, s_lng)
                graph[driver_node].append((s["id"], direct_dist))
                graph[s["id"]].append((driver_node, direct_dist))

        # 3. Dijkstra's Algorithm with Min-Heap Priority Queue
        dist = {node: float("inf") for node in graph}
        dist[driver_node] = 0.0

        # Priority queue stores tuples of (current_dist, current_node, path)
        pq = [(0.0, driver_node, [driver_node])]

        while pq:
            d, u, path = heapq.heappop(pq)
            if d > dist[u]:
                continue

            for v, weight in graph[u]:
                if dist[u] + weight < dist[v]:
                    dist[v] = round(dist[u] + weight, 2)
                    heapq.heappush(pq, (dist[v], v, path + [v]))

        # 4. Format results
        results = []
        for s in stations_list:
            s_id = s["id"]
            shortest_km = dist.get(s_id, float("inf"))
            if shortest_km == float("inf"):
                continue

            # Estimate drive time assuming average city speed of 30 km/h
            est_minutes = max(2, round((shortest_km / 30.0) * 60))

            res_item = dict(s)
            res_item["dijkstra_distance_km"] = shortest_km
            res_item["estimated_drive_minutes"] = est_minutes
            res_item["route_hops"] = ["Your Location", s.get("station_name", f"Station #{s_id}")]
            results.append(res_item)

        # Sort by shortest Dijkstra distance ASC
        results.sort(key=lambda x: x["dijkstra_distance_km"])

        if results:
            results[0]["is_closest_recommended"] = True

        return results


# ---------------------------------------------------------------------------
# Engine 1 Unified Class
# ---------------------------------------------------------------------------

class DSAEngine:
    """Unified Facade for Engine 1 - Data Structures & Algorithms."""

    get_priority_level = staticmethod(QueueEngine.get_priority_level)
    recalculate_positions = staticmethod(QueueEngine.recalculate_positions)
    enqueue_request = QueueEngine.enqueue_request
    get_ordered_queue = QueueEngine.get_ordered_queue
    get_queue_entry_by_id = QueueEngine.get_queue_entry_by_id
    get_position_metrics = QueueEngine.get_position_metrics
    cancel_request = QueueEngine.cancel_request
    process_next = QueueEngine.process_next

    calculate_greedy_score = staticmethod(GreedyAllocationEngine.calculate_greedy_score)
    grid_capacity_allows = GreedyAllocationEngine.grid_capacity_allows
    find_feasible_chargers = GreedyAllocationEngine.find_feasible_chargers
    allocate_next_eligible = GreedyAllocationEngine.allocate_next_eligible

    get_recovery_candidates = RecoveryEngine.get_recovery_candidates
    recover_single_booking = RecoveryEngine.recover_single_booking
    recover_disrupted_bookings = RecoveryEngine.recover_disrupted_bookings
    get_recovery_history = RecoveryEngine.get_recovery_history

    # Dijkstra Routing
    haversine_distance = staticmethod(DijkstraRoutingEngine.haversine_distance)
    find_nearby_stations = DijkstraRoutingEngine.find_nearby_stations
