"""
Engine 2 – DBMS: Database Management, ACID Transactions & Booking Integrity
=============================================================================
Encapsulates:
  - MySQL connection lifecycle, connection pooling, and health diagnostics
  - Strict ACID transaction properties (Atomicity, Consistency, Isolation, Durability)
  - Row-level pessimistic locking (SELECT ... FOR UPDATE) and deadlock retry handling
  - Double-booking overlap mathematical collision detection
  - State machine lifecycle management (PENDING -> CONFIRMED -> CHARGING -> COMPLETED / CANCELLED)
  - Manual admin confirmation for PENDING bookings
  - Immutable audit trail logging into MySQL
"""

import json
import math
import uuid
from datetime import date, datetime, time, timedelta
from time import sleep

import mysql.connector
from mysql.connector import errorcode

from backend.config import Config


# ---------------------------------------------------------------------------
# DBMS Domain Exceptions
# ---------------------------------------------------------------------------

class BookingNotFoundError(ValueError):
    """Raised when a requested vehicle, station, or charger does not exist."""


class SchedulingConflictError(ValueError):
    """Raised when the requested charging slot cannot be scheduled."""


class NoCompatibleChargerError(SchedulingConflictError):
    """Raised when no available compatible charger can serve the request."""


class GridCapacityExceededError(SchedulingConflictError):
    """Raised when a charger allocation would exceed station grid capacity."""


class DoubleBookingConflictError(SchedulingConflictError):
    """Raised when a candidate booking overlaps with an existing confirmed booking on the same charger."""

    def __init__(self, message, conflict_details=None):
        super().__init__(message)
        self.conflict_details = conflict_details or {}


# ---------------------------------------------------------------------------
# Database Connection Engine
# ---------------------------------------------------------------------------

class DatabaseEngine:
    """Manages low-level MySQL connections, SSL options, and database health."""

    @staticmethod
    def get_connection(autocommit=True):
        """Connect to the configured MySQL database with robust error reporting."""
        try:
            connection_options = {
                "host": Config.DB_HOST,
                "port": Config.DB_PORT,
                "user": Config.DB_USER,
                "password": Config.DB_PASSWORD,
                "database": Config.DB_NAME,
                "autocommit": autocommit,
            }
            if Config.DB_SSL_CA:
                connection_options["ssl_ca"] = Config.DB_SSL_CA
            if Config.DB_SSL_VERIFY_CERT:
                connection_options["ssl_verify_cert"] = True
            if Config.DB_SSL_VERIFY_IDENTITY:
                connection_options["ssl_verify_identity"] = True

            return mysql.connector.connect(**connection_options)
        except mysql.connector.Error as err:
            if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
                raise RuntimeError(
                    "Database connection failed: Invalid MySQL username or password."
                ) from err
            if err.errno == errorcode.ER_BAD_DB_ERROR:
                raise RuntimeError(
                    f"Database connection failed: Database '{Config.DB_NAME}' does not exist."
                ) from err
            if err.errno == 2003:
                raise RuntimeError(
                    "Database connection failed: Cannot connect to the configured MySQL server."
                ) from err
            raise RuntimeError(
                f"Database connection error [{err.errno}]: {err.msg}"
            ) from err

    @classmethod
    def check_health(cls):
        """Returns connection status, current database, version, and table counts."""
        conn = None
        cursor = None
        try:
            conn = cls.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT DATABASE() AS current_db, VERSION() AS mysql_version")
            info = cursor.fetchone()
            cursor.execute("SHOW TABLES")
            raw_tables = cursor.fetchall()
            tables = [list(row.values())[0] for row in raw_tables]
            return {
                "status": "connected",
                "database": info["current_db"] if info else Config.DB_NAME,
                "version": info["mysql_version"] if info else "Unknown",
                "tables_count": len(tables),
                "tables": tables,
            }
        except (RuntimeError, mysql.connector.Error) as error:
            return {"status": "error", "message": str(error)}
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None and conn.is_connected():
                conn.close()


# ---------------------------------------------------------------------------
# Immutable Audit Logging Engine
# ---------------------------------------------------------------------------

class AuditEngine:
    """Provides structured, immutable logging into the MySQL audit_logs table."""

    VALID_EVENT_TYPES = {
        "BOOKING_CREATED",
        "CHARGER_ALLOCATED",
        "DOUBLE_BOOKING_PREVENTED",
        "CHARGER_FAILURE",
        "GRID_OVERLOAD",
        "AUTO_RECOVERY",
        "STATUS_CHANGE",
        "SYSTEM_ALERT",
    }

    @classmethod
    def log_event(
        cls,
        event_type,
        severity,
        description,
        user_id=None,
        station_id=None,
        charger_id=None,
        booking_id=None,
        metadata_dict=None,
        cursor=None,
    ):
        """Logs an event within an existing transaction or as a standalone commit."""
        if event_type not in cls.VALID_EVENT_TYPES:
            event_type = "SYSTEM_ALERT"

        severity = severity.upper() if severity else "INFO"
        meta_json = json.dumps(metadata_dict) if metadata_dict else None

        if cursor is not None:
            cursor.execute(
                """
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, charger_id,
                    booking_id, description, metadata_json
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event_type,
                    severity,
                    user_id,
                    station_id,
                    charger_id,
                    booking_id,
                    description,
                    meta_json,
                ),
            )
            return

        # Standalone insert if no cursor was provided
        conn = None
        local_cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=True)
            local_cursor = conn.cursor()
            local_cursor.execute(
                """
                INSERT INTO audit_logs (
                    event_type, severity, user_id, station_id, charger_id,
                    booking_id, description, metadata_json
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event_type,
                    severity,
                    user_id,
                    station_id,
                    charger_id,
                    booking_id,
                    description,
                    meta_json,
                ),
            )
        except Exception:
            pass
        finally:
            if local_cursor:
                local_cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_logs(cls, limit=50, event_type=None, station_id=None):
        """Retrieves audit log entries ordered newest first."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)
            query = """
                SELECT a.id, a.event_type, a.severity, a.user_id, a.station_id,
                       a.charger_id, a.booking_id, a.description, a.metadata_json, a.created_at,
                       b.booking_reference, s.station_name, c.charger_identifier,
                       u.full_name AS user_name
                FROM audit_logs a
                LEFT JOIN bookings b ON a.booking_id = b.id
                LEFT JOIN stations s ON a.station_id = s.id
                LEFT JOIN chargers c ON a.charger_id = c.id
                LEFT JOIN users u ON a.user_id = u.id
                WHERE 1=1
            """
            params = []
            if event_type:
                query += " AND a.event_type = %s"
                params.append(event_type.upper())
            if station_id and str(station_id).isdigit():
                query += " AND a.station_id = %s"
                params.append(int(station_id))

            query += " ORDER BY a.id DESC LIMIT %s"
            params.append(int(limit))

            cursor.execute(query, tuple(params))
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
# Engine 2 – Core DBMS Booking Integrity Engine
# ---------------------------------------------------------------------------

class DBMSEngine:
    """
    Core DBMS Engine providing transactional booking creation, overlap detection,
    lifecycle state transitions, and manual admin confirmation.
    """

    @staticmethod
    def parse_time(t):
        """Converts str, time, or timedelta to datetime.time."""
        if isinstance(t, time):
            return t
        if isinstance(t, timedelta):
            total_seconds = int(t.total_seconds())
            hours = (total_seconds // 3600) % 24
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60
            return time(hours, minutes, seconds)
        if isinstance(t, str):
            parts = t.strip().split(":")
            return time(
                int(parts[0]),
                int(parts[1]),
                int(parts[2]) if len(parts) > 2 else 0,
            )
        raise ValueError(f"Cannot parse time value: {t}")

    @staticmethod
    def parse_date(d):
        """Converts str or date to datetime.date."""
        if isinstance(d, date):
            return d
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, str):
            return datetime.strptime(d.strip(), "%Y-%m-%d").date()
        raise ValueError(f"Cannot parse date value: {d}")

    @classmethod
    def check_time_overlap(
        cls,
        charger_id,
        booking_date,
        start_time_val,
        end_time_val,
        exclude_booking_id=None,
        cursor=None,
    ):
        """
        Mathematical overlap condition on intervals [S_cand, E_cand] and [S_exist, E_exist]:
            S_cand < E_exist AND E_cand > S_exist
        Adjacent bookings (E_cand == S_exist or S_cand == E_exist) do not collide.
        """
        close_cursor = False
        conn = None
        if cursor is None:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)
            close_cursor = True

        try:
            b_date = cls.parse_date(booking_date)
            s_time = cls.parse_time(start_time_val)
            e_time = cls.parse_time(end_time_val)

            query = """
                SELECT b.id, b.booking_reference, b.charger_id, b.booking_date,
                       b.start_time, b.end_time, b.status, b.user_id,
                       u.full_name AS driver_name, v.vehicle_number
                FROM bookings b
                LEFT JOIN users u ON b.user_id = u.id
                LEFT JOIN vehicles v ON b.vehicle_id = v.id
                WHERE b.charger_id = %s
                  AND b.booking_date = %s
                  AND b.status IN ('CONFIRMED', 'CHARGING', 'RESCHEDULED')
                  AND (b.start_time < %s AND b.end_time > %s)
            """
            params = [charger_id, b_date, e_time, s_time]

            if exclude_booking_id:
                query += " AND b.id != %s"
                params.append(exclude_booking_id)

            query += " LIMIT 1 FOR UPDATE"
            cursor.execute(query, tuple(params))
            conflict = cursor.fetchone()

            if conflict:
                s_str = str(conflict["start_time"])
                e_str = str(conflict["end_time"])
                conflict["start_time_str"] = s_str[:5] if len(s_str) >= 5 else s_str
                conflict["end_time_str"] = e_str[:5] if len(e_str) >= 5 else e_str
                return conflict

            return None
        finally:
            if close_cursor:
                cursor.close()
                if conn and conn.is_connected():
                    conn.close()

    @classmethod
    def create_booking(
        cls,
        user_id,
        vehicle_id,
        station_id,
        booking_date,
        start_time_val,
        end_time_val,
        charger_id=None,
        energy_demanded_kwh=None,
        is_admin=False,
        battery_percentage=None,
        charging_type=None,
        _retry_attempt=0,
    ):
        """
        Creates a scheduled EV charging appointment with strict double-booking prevention.
        Executes within an atomic InnoDB transaction with row-level locks.
        """
        # Late import to prevent circular dependency
        from engines.engine1.engine import DSAEngine
        from backend.services.notification_service import NotificationService

        conn = None
        cursor = None
        try:
            b_date = cls.parse_date(booking_date)
            s_time = cls.parse_time(start_time_val)
            e_time = cls.parse_time(end_time_val)

            today = date.today()
            if b_date < today:
                raise ValueError(f"Booking date ({b_date}) cannot be in the past.")

            dt_start = datetime.combine(b_date, s_time)
            dt_end = datetime.combine(b_date, e_time)
            if dt_end <= dt_start:
                raise ValueError(
                    f"End time ({e_time.strftime('%H:%M')}) must be strictly after "
                    f"start time ({s_time.strftime('%H:%M')})."
                )

            slot_duration_mins = (dt_end - dt_start).total_seconds() / 60.0
            if slot_duration_mins < 15:
                raise ValueError("Minimum charging appointment duration is 15 minutes.")
            if slot_duration_mins > 480:
                raise ValueError("Maximum charging appointment duration is 8 hours.")

            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            # 1. Validate Vehicle
            cursor.execute(
                """
                SELECT id, user_id, vehicle_number, model_name, battery_capacity_kwh,
                       current_battery_percentage, charging_type, is_emergency, is_active
                FROM vehicles WHERE id = %s FOR UPDATE
                """,
                (vehicle_id,),
            )
            vehicle = cursor.fetchone()
            if not vehicle:
                raise BookingNotFoundError(f"Vehicle #{vehicle_id} not found.")

            if not is_admin and vehicle["user_id"] != user_id:
                raise PermissionError("Access denied. You can only book slots for your own registered vehicles.")
            if not vehicle["is_active"]:
                raise SchedulingConflictError(
                    f"Vehicle '{vehicle['vehicle_number']}' is inactive and cannot be booked."
                )

            if charging_type is not None and charging_type != vehicle["charging_type"]:
                raise ValueError(
                    f"Charging type '{charging_type}' does not match the registered vehicle connector "
                    f"'{vehicle['charging_type']}'."
                )
            if battery_percentage is not None:
                battery_percentage = float(battery_percentage)
                if not math.isfinite(battery_percentage) or not 0 <= battery_percentage <= 100:
                    raise ValueError("Battery percentage must be between 0 and 100.")

            priority_level = DSAEngine.get_priority_level(vehicle["is_emergency"])
            priority = "EMERGENCY" if priority_level == 3 else "REGULAR"

            # 2. Validate Station
            cursor.execute(
                """
                SELECT id, station_name, max_grid_capacity_kw, current_load_kw, status
                FROM stations WHERE id = %s FOR UPDATE
                """,
                (station_id,),
            )
            station = cursor.fetchone()
            if not station:
                raise BookingNotFoundError(f"Charging station #{station_id} not found.")
            if station["status"] == "OFFLINE":
                raise SchedulingConflictError(f"Station '{station['station_name']}' is currently OFFLINE.")

            # 3. Charger Selection & Compatibility Check
            target_charger = None
            if charger_id:
                cursor.execute(
                    """
                    SELECT id, station_id, charger_identifier, charger_type, power_rating_kw, status
                    FROM chargers WHERE id = %s FOR UPDATE
                    """,
                    (charger_id,),
                )
                target_charger = cursor.fetchone()
                if not target_charger:
                    raise BookingNotFoundError(f"Charger #{charger_id} does not exist.")
                if target_charger["station_id"] != station_id:
                    raise ValueError(
                        f"Charger '{target_charger['charger_identifier']}' does not belong "
                        f"to station '{station['station_name']}'."
                    )
                if target_charger["status"] != "AVAILABLE":
                    raise SchedulingConflictError(
                        f"Charger '{target_charger['charger_identifier']}' is currently "
                        f"{target_charger['status']} and cannot be booked."
                    )
                if target_charger["charger_type"] != vehicle["charging_type"]:
                    raise ValueError(
                        f"Connector incompatibility! Charger port '{target_charger['charger_identifier']}' "
                        f"requires {target_charger['charger_type']}, but EV '{vehicle['vehicle_number']}' "
                        f"uses {vehicle['charging_type']}."
                    )
            else:
                # Use Engine 1 Greedy Allocation to find optimal feasible charger
                feasible = DSAEngine.find_feasible_chargers(
                    station_id=station_id,
                    vehicle_id=vehicle_id,
                    charging_type=vehicle["charging_type"],
                    booking_date=b_date,
                    start_time_val=s_time,
                    end_time_val=e_time,
                    cursor=cursor,
                )
                if not feasible:
                    cursor.execute(
                        """
                        SELECT power_rating_kw, status
                        FROM chargers
                        WHERE station_id = %s AND charger_type = %s
                        """,
                        (station_id, vehicle["charging_type"]),
                    )
                    matching_chargers = cursor.fetchall()
                    available_matching = [
                        charger for charger in matching_chargers
                        if charger["status"] == "AVAILABLE"
                    ]
                    if available_matching and all(
                        not DSAEngine.grid_capacity_allows(
                            station_id=station_id,
                            charger_power_kw=charger["power_rating_kw"],
                            booking_date=b_date,
                            start_time_val=s_time,
                            end_time_val=e_time,
                            station=station,
                            cursor=cursor,
                        )
                        for charger in available_matching
                    ):
                        raise GridCapacityExceededError(
                            f"Grid capacity at '{station['station_name']}' is insufficient for an available compatible charger."
                        )
                    raise NoCompatibleChargerError(
                        f"No available compatible chargers at '{station['station_name']}' for time slot "
                        f"{s_time.strftime('%H:%M')}-{e_time.strftime('%H:%M')}."
                    )
                target_charger_id = feasible[0]["id"]
                cursor.execute(
                    """
                    SELECT id, station_id, charger_identifier, charger_type, power_rating_kw, status
                    FROM chargers WHERE id = %s FOR UPDATE
                    """,
                    (target_charger_id,),
                )
                target_charger = cursor.fetchone()
                if not target_charger or target_charger["status"] != "AVAILABLE":
                    raise SchedulingConflictError(
                        "The selected charger became unavailable while the booking was being processed."
                    )

            charger_power = float(target_charger["power_rating_kw"])

            # 4. Double Booking Prevention Check
            conflict = cls.check_time_overlap(
                charger_id=target_charger["id"],
                booking_date=b_date,
                start_time_val=s_time,
                end_time_val=e_time,
                cursor=cursor,
            )
            if conflict:
                log_meta = {
                    "charger_id": target_charger["id"],
                    "charger_identifier": target_charger["charger_identifier"],
                    "requested_date": str(b_date),
                    "requested_slot": f"{s_time.strftime('%H:%M')}-{e_time.strftime('%H:%M')}",
                    "conflicting_booking_id": conflict["id"],
                    "conflicting_reference": conflict["booking_reference"],
                    "conflicting_slot": f"{conflict['start_time_str']}-{conflict['end_time_str']}",
                }
                AuditEngine.log_event(
                    event_type="DOUBLE_BOOKING_PREVENTED",
                    severity="WARNING",
                    description=(
                        f"Double booking prevented on charger {target_charger['charger_identifier']}. "
                        f"Requested: {s_time.strftime('%H:%M')}-{e_time.strftime('%H:%M')}, "
                        f"Collided with: {conflict['booking_reference']} "
                        f"({conflict['start_time_str']}-{conflict['end_time_str']})."
                    ),
                    user_id=user_id,
                    station_id=station_id,
                    charger_id=target_charger["id"],
                    booking_id=conflict["id"],
                    metadata_dict=log_meta,
                    cursor=cursor,
                )
                conn.commit()
                raise DoubleBookingConflictError(
                    f"Double booking collision detected on charger '{target_charger['charger_identifier']}'! "
                    f"Requested slot ({s_time.strftime('%H:%M')}-{e_time.strftime('%H:%M')}) overlaps with existing "
                    f"confirmed booking '{conflict['booking_reference']}' ({conflict['start_time_str']}-{conflict['end_time_str']}).",
                    conflict_details={
                        "conflicting_reference": conflict["booking_reference"],
                        "conflicting_slot": f"{conflict['start_time_str']}-{conflict['end_time_str']}",
                        "charger_identifier": target_charger["charger_identifier"],
                    },
                )

            # 5. Grid Capacity Validation across slot
            max_grid = float(station["max_grid_capacity_kw"])
            curr_load = float(station["current_load_kw"])
            is_immediate = (b_date == today) and (s_time <= datetime.now().time() <= e_time)
            if not DSAEngine.grid_capacity_allows(
                station_id=station_id,
                charger_power_kw=charger_power,
                booking_date=b_date,
                start_time_val=s_time,
                end_time_val=e_time,
                station=station,
                cursor=cursor,
            ):
                raise GridCapacityExceededError(
                    f"Grid capacity exceeded! The requested slot at '{station['station_name']}' "
                    f"would exceed its {max_grid:.1f} kW limit."
                )

            # 6. Insert Booking Record
            ref_code = f"BK-{b_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            if energy_demanded_kwh is not None:
                energy_val = float(energy_demanded_kwh)
            elif battery_percentage is not None:
                energy_val = round(
                    float(vehicle["battery_capacity_kwh"]) * (100 - battery_percentage) / 100,
                    2,
                )
            else:
                energy_val = None

            insert_sql = """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id, charger_id,
                    booking_date, start_time, end_time, priority, status,
                    energy_demanded_kwh, allocated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'CONFIRMED', %s, NOW())
            """
            cursor.execute(
                insert_sql,
                (
                    ref_code,
                    user_id,
                    vehicle_id,
                    station_id,
                    target_charger["id"],
                    b_date,
                    s_time,
                    e_time,
                    priority,
                    energy_val,
                ),
            )
            new_booking_id = cursor.lastrowid

            # 7. Update live charger occupancy and station load if immediate
            if is_immediate:
                cursor.execute(
                    "UPDATE chargers SET status = 'OCCUPIED', updated_at = NOW() WHERE id = %s",
                    (target_charger["id"],),
                )
                new_load = curr_load + charger_power
                cursor.execute(
                    "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                    (new_load, station_id),
                )

            # 8. Audit Logging
            audit_meta = {
                "booking_id": new_booking_id,
                "booking_reference": ref_code,
                "charger_identifier": target_charger["charger_identifier"],
                "power_rating_kw": charger_power,
                "date": str(b_date),
                "time_slot": f"{s_time.strftime('%H:%M')}-{e_time.strftime('%H:%M')}",
                "priority": priority,
                "is_immediate": is_immediate,
            }
            AuditEngine.log_event(
                event_type="BOOKING_CREATED",
                severity="INFO",
                description=(
                    f"Booking {ref_code} confirmed for EV {vehicle['vehicle_number']} at "
                    f"{station['station_name']} on charger {target_charger['charger_identifier']}."
                ),
                user_id=user_id,
                station_id=station_id,
                charger_id=target_charger["id"],
                booking_id=new_booking_id,
                metadata_dict=audit_meta,
                cursor=cursor,
            )

            NotificationService.enqueue_for_booking(cursor, new_booking_id)
            conn.commit()

            return {
                "id": new_booking_id,
                "booking_reference": ref_code,
                "user_id": user_id,
                "vehicle_id": vehicle_id,
                "vehicle_number": vehicle["vehicle_number"],
                "station_id": station_id,
                "station_name": station["station_name"],
                "charger_id": target_charger["id"],
                "charger_identifier": target_charger["charger_identifier"],
                "charger_type": target_charger["charger_type"],
                "power_rating_kw": charger_power,
                "booking_date": str(b_date),
                "start_time": s_time.strftime("%H:%M"),
                "end_time": e_time.strftime("%H:%M"),
                "priority": priority,
                "status": "CONFIRMED",
                "energy_demanded_kwh": energy_val,
            }

        except mysql.connector.Error as error:
            if conn:
                conn.rollback()
            if error.errno == errorcode.ER_LOCK_DEADLOCK and _retry_attempt < 3:
                sleep(0.01 * (2 ** _retry_attempt))
                return cls.create_booking(
                    user_id=user_id,
                    vehicle_id=vehicle_id,
                    station_id=station_id,
                    booking_date=booking_date,
                    start_time_val=start_time_val,
                    end_time_val=end_time_val,
                    charger_id=charger_id,
                    energy_demanded_kwh=energy_demanded_kwh,
                    is_admin=is_admin,
                    battery_percentage=battery_percentage,
                    charging_type=charging_type,
                    _retry_attempt=_retry_attempt + 1,
                )
            raise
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
    def update_booking_status(
        cls,
        booking_id,
        new_status,
        user_id,
        is_admin=False,
        notes=None,
    ):
        """
        Manages state transitions in the booking lifecycle:
          CONFIRMED -> CHARGING -> COMPLETED
          CONFIRMED / CHARGING -> CANCELLED
          PENDING -> CONFIRMED (Admin confirmation)
        """
        allowed_statuses = ("CONFIRMED", "CHARGING", "COMPLETED", "CANCELLED")
        if new_status not in allowed_statuses:
            raise ValueError(
                f"Invalid target status '{new_status}'. Allowed: {', '.join(allowed_statuses)}"
            )

        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT b.id, b.booking_reference, b.user_id, b.vehicle_id, b.station_id,
                       b.charger_id, b.booking_date, b.start_time, b.end_time, b.status,
                       c.charger_identifier, c.power_rating_kw, c.status AS charger_status,
                       s.station_name, s.current_load_kw, s.max_grid_capacity_kw,
                       v.vehicle_number
                FROM bookings b
                JOIN stations s ON b.station_id = s.id
                LEFT JOIN chargers c ON b.charger_id = c.id
                JOIN vehicles v ON b.vehicle_id = v.id
                WHERE b.id = %s
                FOR UPDATE
                """,
                (booking_id,),
            )
            booking = cursor.fetchone()
            if not booking:
                raise ValueError(f"Booking #{booking_id} not found.")

            if not is_admin and booking["user_id"] != user_id:
                raise PermissionError("Access denied. You can only update your own bookings.")

            current_status = booking["status"]
            charger_id = booking["charger_id"]
            station_id = booking["station_id"]
            charger_power = float(booking["power_rating_kw"]) if booking["power_rating_kw"] else 0.0
            current_station_load = float(booking["current_load_kw"])

            if current_status == new_status:
                conn.rollback()
                return {
                    "booking_id": booking_id,
                    "status": current_status,
                    "message": f"Booking is already {current_status}.",
                }

            if current_status in ("COMPLETED", "CANCELLED", "FAILED"):
                raise ValueError(
                    f"Terminal booking status! Cannot transition from '{current_status}' to '{new_status}'."
                )

            # Transition: PENDING -> CONFIRMED (Admin Manual Confirmation)
            if new_status == "CONFIRMED":
                if current_status != "PENDING":
                    raise ValueError(f"Cannot confirm booking from status '{current_status}'. Must be 'PENDING'.")
                if not is_admin:
                    raise PermissionError("Administrator privileges required to manually confirm bookings.")
                cursor.execute(
                    "UPDATE bookings SET status = 'CONFIRMED', allocated_at = NOW(), updated_at = NOW() WHERE id = %s",
                    (booking_id,),
                )

            # Transition: CONFIRMED -> CHARGING
            elif new_status == "CHARGING":
                if current_status != "CONFIRMED":
                    raise ValueError(f"Cannot start charging from status '{current_status}'. Must be 'CONFIRMED'.")
                max_grid = float(booking["max_grid_capacity_kw"])
                if current_station_load + charger_power > max_grid:
                    raise ValueError(f"Grid capacity reached at {booking['station_name']}! Cannot begin charging session.")

                if charger_id:
                    cursor.execute(
                        "UPDATE chargers SET status = 'OCCUPIED', updated_at = NOW() WHERE id = %s",
                        (charger_id,),
                    )
                new_load = round(current_station_load + charger_power, 2)
                cursor.execute(
                    "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                    (new_load, station_id),
                )
                cursor.execute(
                    "UPDATE bookings SET status = 'CHARGING', updated_at = NOW() WHERE id = %s",
                    (booking_id,),
                )

            # Transition: CHARGING -> COMPLETED
            elif new_status == "COMPLETED":
                if current_status != "CHARGING":
                    raise ValueError(f"Cannot complete session from status '{current_status}'. Vehicle must be 'CHARGING'.")
                if charger_id:
                    cursor.execute(
                        "UPDATE chargers SET status = 'AVAILABLE', updated_at = NOW() WHERE id = %s",
                        (charger_id,),
                    )
                new_load = max(0.0, round(current_station_load - charger_power, 2))
                cursor.execute(
                    "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                    (new_load, station_id),
                )
                cursor.execute(
                    "UPDATE bookings SET status = 'COMPLETED', updated_at = NOW() WHERE id = %s",
                    (booking_id,),
                )

            # Transition: CANCELLED
            elif new_status == "CANCELLED":
                if current_status == "CHARGING":
                    if charger_id:
                        cursor.execute(
                            "UPDATE chargers SET status = 'AVAILABLE', updated_at = NOW() WHERE id = %s",
                            (charger_id,),
                        )
                    new_load = max(0.0, round(current_station_load - charger_power, 2))
                    cursor.execute(
                        "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                        (new_load, station_id),
                    )
                elif current_status == "CONFIRMED":
                    if charger_id and booking["charger_status"] == "OCCUPIED":
                        cursor.execute(
                            "UPDATE chargers SET status = 'AVAILABLE', updated_at = NOW() WHERE id = %s",
                            (charger_id,),
                        )
                        new_load = max(0.0, round(current_station_load - charger_power, 2))
                        cursor.execute(
                            "UPDATE stations SET current_load_kw = %s, updated_at = NOW() WHERE id = %s",
                            (new_load, station_id),
                        )

                cursor.execute(
                    "UPDATE waiting_queue SET status = 'CANCELLED', updated_at = NOW() WHERE booking_id = %s",
                    (booking_id,),
                )
                cursor.execute(
                    "UPDATE bookings SET status = 'CANCELLED', updated_at = NOW() WHERE id = %s",
                    (booking_id,),
                )

            # Log audit trail
            meta = {
                "booking_id": booking_id,
                "booking_reference": booking["booking_reference"],
                "old_status": current_status,
                "new_status": new_status,
                "charger_identifier": booking["charger_identifier"],
                "notes": notes,
            }
            AuditEngine.log_event(
                event_type="STATUS_CHANGE",
                severity="INFO",
                description=f"Booking {booking['booking_reference']} transitioned from {current_status} to {new_status}.",
                user_id=user_id,
                station_id=station_id,
                charger_id=charger_id,
                booking_id=booking_id,
                metadata_dict=meta,
                cursor=cursor,
            )

            conn.commit()

            return {
                "booking_id": booking_id,
                "booking_reference": booking["booking_reference"],
                "old_status": current_status,
                "new_status": new_status,
                "charger_identifier": booking["charger_identifier"],
                "message": f"Booking successfully transitioned to {new_status}.",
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
    def confirm_pending_booking(cls, booking_id, admin_user_id, notes=None):
        """
        Explicit admin method to manually confirm a PENDING booking.
        Preserves booking reference, vehicle details, and audit history.
        """
        return cls.update_booking_status(
            booking_id=booking_id,
            new_status="CONFIRMED",
            user_id=admin_user_id,
            is_admin=True,
            notes=notes or "Manually confirmed by administrator.",
        )

    @classmethod
    def cancel_booking(cls, booking_id, user_id, is_admin=False, reason=None):
        """Convenience method for booking cancellation."""
        return cls.update_booking_status(
            booking_id=booking_id,
            new_status="CANCELLED",
            user_id=user_id,
            is_admin=is_admin,
            notes=reason,
        )

    @classmethod
    def get_bookings(
        cls,
        user_id=None,
        is_admin=False,
        station_id=None,
        charger_id=None,
        booking_date=None,
        status=None,
    ):
        """Retrieves booking records with full relational context and filtering options."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)

            query = """
                SELECT b.id, b.booking_reference, b.user_id, b.vehicle_id, b.station_id,
                       b.charger_id, b.booking_date, b.start_time, b.end_time, b.priority,
                       b.status, b.energy_demanded_kwh, b.allocated_at, b.created_at,
                       u.full_name AS driver_name, u.email AS driver_email, u.phone AS driver_phone,
                       n_sms.status AS sms_status, n_sms.provider_message_id AS sms_provider_id,
                       v.vehicle_number, v.model_name, v.charging_type, v.is_emergency,
                       s.station_name, s.location, s.max_grid_capacity_kw, s.current_load_kw,
                       c.charger_identifier, c.charger_type, c.power_rating_kw, c.status AS charger_status
                FROM bookings b
                JOIN users u ON b.user_id = u.id
                JOIN vehicles v ON b.vehicle_id = v.id
                JOIN stations s ON b.station_id = s.id
                LEFT JOIN chargers c ON b.charger_id = c.id
                LEFT JOIN notification_outbox n_sms ON n_sms.booking_id = b.id AND n_sms.channel = 'SMS'
                WHERE 1=1
            """
            params = []
            if not is_admin:
                query += " AND b.user_id = %s"
                params.append(user_id)
            elif user_id and str(user_id).isdigit():
                query += " AND b.user_id = %s"
                params.append(int(user_id))

            if station_id and str(station_id).isdigit():
                query += " AND b.station_id = %s"
                params.append(int(station_id))

            if charger_id and str(charger_id).isdigit():
                query += " AND b.charger_id = %s"
                params.append(int(charger_id))

            if booking_date:
                query += " AND b.booking_date = %s"
                params.append(cls.parse_date(booking_date))

            if status:
                query += " AND b.status = %s"
                params.append(status.upper())

            query += " ORDER BY b.booking_date DESC, b.start_time DESC"
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()

            for r in rows:
                if r.get("booking_date"):
                    r["booking_date"] = str(r["booking_date"])
                if r.get("start_time"):
                    r["start_time"] = str(r["start_time"])
                if r.get("end_time"):
                    r["end_time"] = str(r["end_time"])
                if r.get("allocated_at"):
                    r["allocated_at"] = str(r["allocated_at"])
                if r.get("created_at"):
                    r["created_at"] = str(r["created_at"])
                if r.get("power_rating_kw") is not None:
                    r["power_rating_kw"] = float(r["power_rating_kw"])
                if r.get("energy_demanded_kwh") is not None:
                    r["energy_demanded_kwh"] = float(r["energy_demanded_kwh"])

            return rows
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    @classmethod
    def get_booking_by_id(cls, booking_id, user_id=None, is_admin=False):
        """Retrieves a single booking by ID with ownership check."""
        results = cls.get_bookings(user_id=None, is_admin=True)
        for b in results:
            if b["id"] == booking_id:
                if not is_admin and b["user_id"] != user_id:
                    raise PermissionError("Access denied. You can only view your own bookings.")
                return b
        return None
