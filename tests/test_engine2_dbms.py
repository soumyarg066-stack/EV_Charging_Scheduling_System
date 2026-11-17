"""
Unit & Integration Tests for Engine 2: Database Management & ACID Integrity (DBMS)
=================================================================================
Validates:
  1. MySQL connection lifecycle and health check diagnostics
  2. Mathematical double-booking interval collision check
  3. Non-overlapping adjacent slots (end_1 == start_2) allowed
  4. ACID transaction atomicity and rollback on error
  5. State machine transitions (CONFIRMED -> CHARGING -> COMPLETED)
  6. Manual Admin Confirmation: PENDING -> CONFIRMED with metadata preservation
  7. Audit log creation and retrieval
"""

import unittest
import uuid
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from backend.config import Config
from engines.engine2_dbms import (
    AuditEngine,
    DatabaseEngine,
    DBMSEngine,
    DoubleBookingConflictError,
)


class TestEngine2DBMS(unittest.TestCase):
    """Test suite for Engine 2 - DBMS and ACID integrity."""

    def test_01_database_health_check(self):
        """DatabaseEngine connects and returns health diagnostics."""
        health = DatabaseEngine.check_health()
        self.assertIsInstance(health, dict)
        self.assertEqual(health["status"], "connected")
        self.assertIn("database", health)
        self.assertIn("version", health)
        self.assertGreater(health["tables_count"], 0)

    def test_database_connection_uses_configured_mysql_options(self):
        with (
            patch.object(Config, "DB_HOST", "mysql.example.test"),
            patch.object(Config, "DB_PORT", 3307),
            patch.object(Config, "DB_USER", "test_user"),
            patch.object(Config, "DB_PASSWORD", "test_password"),
            patch.object(Config, "DB_NAME", "test_database"),
            patch.object(Config, "DB_SSL_CA", "test-ca.pem"),
            patch.object(Config, "DB_SSL_VERIFY_CERT", True),
            patch.object(Config, "DB_SSL_VERIFY_IDENTITY", True),
            patch("engines.engine2_dbms.mysql.connector.connect") as connect,
        ):
            DatabaseEngine.get_connection(autocommit=False)

        options = connect.call_args.kwargs
        self.assertEqual(options["host"], "mysql.example.test")
        self.assertEqual(options["port"], 3307)
        self.assertEqual(options["user"], "test_user")
        self.assertEqual(options["password"], "test_password")
        self.assertEqual(options["database"], "test_database")
        self.assertFalse(options["autocommit"])
        self.assertEqual(options["ssl_ca"], "test-ca.pem")
        self.assertTrue(options["ssl_verify_cert"])
        self.assertTrue(options["ssl_verify_identity"])

    def test_02_mathematical_overlap_detection(self):
        """
        Mathematical interval overlap: S_cand < E_exist AND E_cand > S_exist.
        Tests candidate slots against an existing confirmed slot [10:00, 11:00].
        """
        exist_s = time(10, 0)
        exist_e = time(11, 0)

        def is_overlap(cand_s, cand_e):
            return cand_s < exist_e and cand_e > exist_s

        # Overlapping cases:
        self.assertTrue(is_overlap(time(10, 15), time(10, 45)))  # Inside
        self.assertTrue(is_overlap(time(9, 30), time(10, 30)))   # Straddles start
        self.assertTrue(is_overlap(time(10, 30), time(11, 30)))  # Straddles end
        self.assertTrue(is_overlap(time(9, 0), time(12, 0)))     # Enclosing
        self.assertTrue(is_overlap(time(10, 0), time(11, 0)))    # Exact match

        # Non-overlapping adjacent cases (boundary touching is valid):
        self.assertFalse(is_overlap(time(9, 0), time(10, 0)))    # Right before (E_cand == S_exist)
        self.assertFalse(is_overlap(time(11, 0), time(12, 0)))   # Right after (S_cand == E_exist)
        self.assertFalse(is_overlap(time(8, 0), time(9, 0)))     # Far before
        self.assertFalse(is_overlap(time(12, 0), time(13, 0)))   # Far after

    def test_03_transactional_rollback_on_failure(self):
        """
        ACID Atomicity: An uncommitted or rolled-back transaction must leave no row in the database.
        """
        test_ref = f"BK-TEST-RB-{uuid.uuid4().hex[:6].upper()}"
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=False)
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT id FROM vehicles LIMIT 1")
            veh = cursor.fetchone()
            if not veh:
                self.skipTest("No vehicles found in database.")
            veh_id = veh["id"]

            cursor.execute(
                """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id,
                    booking_date, start_time, end_time, status
                ) VALUES (%s, 1, %s, 1, CURDATE(), '10:00:00', '11:00:00', 'PENDING')
                """,
                (test_ref, veh_id),
            )
            # Deliberately roll back
            conn.rollback()

            # Verify the row does NOT exist
            cursor.execute("SELECT id FROM bookings WHERE booking_reference = %s", (test_ref,))
            row = cursor.fetchone()
            self.assertIsNone(row, "Rolled back transaction must not be persisted in the database.")
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def test_04_manual_admin_confirmation_lifecycle(self):
        """
        Tests the Manual Admin Confirmation:
          1. Inserts a PENDING booking.
          2. Calls DBMSEngine.confirm_pending_booking().
          3. Verifies status changed to CONFIRMED.
          4. Verifies reference, vehicle, and timestamps are preserved.
          5. Cleans up test row safely.
        """
        test_ref = f"BK-TEST-CONF-{uuid.uuid4().hex[:6].upper()}"
        conn = None
        cursor = None
        booking_id = None
        try:
            conn = DatabaseEngine.get_connection(autocommit=True)
            cursor = conn.cursor(dictionary=True)

            # Insert sample PENDING booking using an existing vehicle, station, charger
            cursor.execute("SELECT id FROM vehicles LIMIT 1")
            veh = cursor.fetchone()
            cursor.execute("SELECT id FROM stations LIMIT 1")
            st = cursor.fetchone()
            cursor.execute("SELECT id FROM chargers LIMIT 1")
            ch = cursor.fetchone()

            if not veh or not st or not ch:
                self.skipTest("Missing fixture data in database.")

            cursor.execute(
                """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id, charger_id,
                    booking_date, start_time, end_time, priority, status
                ) VALUES (%s, 1, %s, %s, %s, CURDATE(), '15:00:00', '16:00:00', 'REGULAR', 'PENDING')
                """,
                (test_ref, veh["id"], st["id"], ch["id"]),
            )
            booking_id = cursor.lastrowid

            # Verify initial status is PENDING
            cursor.execute("SELECT status, booking_reference, vehicle_id FROM bookings WHERE id = %s", (booking_id,))
            initial = cursor.fetchone()
            self.assertEqual(initial["status"], "PENDING")
            self.assertEqual(initial["booking_reference"], test_ref)

            # Execute Manual Admin Confirmation
            res = DBMSEngine.confirm_pending_booking(
                booking_id=booking_id,
                admin_user_id=1,
                notes="Manual admin verification test."
            )
            self.assertEqual(res["new_status"], "CONFIRMED")
            self.assertEqual(res["old_status"], "PENDING")

            # Verify in MySQL
            cursor.execute("SELECT status, allocated_at, booking_reference, vehicle_id FROM bookings WHERE id = %s", (booking_id,))
            confirmed = cursor.fetchone()
            self.assertEqual(confirmed["status"], "CONFIRMED")
            self.assertIsNotNone(confirmed["allocated_at"])
            self.assertEqual(confirmed["booking_reference"], test_ref)
            self.assertEqual(confirmed["vehicle_id"], veh["id"])

        finally:
            if booking_id and cursor:
                cursor.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def test_05_audit_engine_logging(self):
        """AuditEngine logs events and retrieves recent audit entries."""
        test_desc = f"Engine2DBMS test audit entry {uuid.uuid4().hex[:6]}"
        AuditEngine.log_event(
            event_type="SYSTEM_ALERT",
            severity="INFO",
            description=test_desc,
            metadata_dict={"test": True, "engine": "DBMS"},
        )

        logs = AuditEngine.get_logs(limit=10, event_type="SYSTEM_ALERT")
        self.assertIsInstance(logs, list)
        found = any(test_desc in log["description"] for log in logs)
        self.assertTrue(found, "Newly logged audit event must appear in audit log retrieval.")

    def test_06_state_machine_transitions(self):
        """Validates state transitions CONFIRMED -> CHARGING -> COMPLETED."""
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        booking_id = None
        try:
            cursor.execute("""
                SELECT s.id AS station_id, c.id AS charger_id, v.id AS vehicle_id, v.user_id
                FROM chargers c
                JOIN stations s ON c.station_id = s.id
                JOIN vehicles v ON c.charger_type = v.charging_type
                WHERE (s.current_load_kw + c.power_rating_kw) <= s.max_grid_capacity_kw
                LIMIT 1
            """)
            match = cursor.fetchone()
            if not match:
                self.skipTest("No station with sufficient capacity for state machine test.")

            test_ref = f"BK-STATE-{uuid.uuid4().hex[:6].upper()}"
            cursor.execute("""
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id, charger_id,
                    booking_date, start_time, end_time, status
                ) VALUES (%s, %s, %s, %s, %s, CURDATE(), '10:00:00', '11:00:00', 'CONFIRMED')
            """, (test_ref, match["user_id"], match["vehicle_id"], match["station_id"], match["charger_id"]))
            booking_id = cursor.lastrowid
            conn.commit()

            # Transition to CHARGING
            res_chg = DBMSEngine.update_booking_status(booking_id, "CHARGING", user_id=match["user_id"], is_admin=True)
            self.assertEqual(res_chg["new_status"], "CHARGING")

            # Transition to COMPLETED
            res_comp = DBMSEngine.update_booking_status(booking_id, "COMPLETED", user_id=match["user_id"], is_admin=True)
            self.assertEqual(res_comp["new_status"], "COMPLETED")

            # Terminal state cannot transition to CHARGING
            with self.assertRaises(ValueError):
                DBMSEngine.update_booking_status(booking_id, "CHARGING", user_id=match["user_id"], is_admin=True)

        finally:
            if booking_id:
                cursor.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
                conn.commit()
            cursor.close()
            conn.close()

    def test_07_foreign_key_enforcement(self):
        """MySQL InnoDB foreign key constraints block non-existent vehicle references."""
        import mysql.connector
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor()
        try:
            with self.assertRaises(mysql.connector.Error):
                cursor.execute("""
                    INSERT INTO bookings (
                        booking_reference, user_id, vehicle_id, station_id,
                        booking_date, start_time, end_time, status
                    ) VALUES (%s, 1, 999999, 1, CURDATE(), '10:00:00', '11:00:00', 'PENDING')
                """, (f"BK-FK-TEST-{uuid.uuid4().hex[:6]}",))
        finally:
            cursor.close()
            conn.close()

    def test_08_double_booking_collision_prevention(self):
        """DoubleBookingConflictError is raised and logged when candidate slot overlaps existing confirmed booking."""
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        booking1_id = None
        try:
            cursor.execute("""
                SELECT c.id AS charger_id, c.station_id, v.id AS vehicle_id, v.user_id
                FROM chargers c
                JOIN vehicles v ON c.charger_type = v.charging_type
                WHERE c.status = 'AVAILABLE'
                LIMIT 1
            """)
            match = cursor.fetchone()
            if not match:
                self.skipTest("No compatible available charger and vehicle.")

            test_date = (date.today() + timedelta(days=3000 + (uuid.uuid4().int % 300))).isoformat()

            # First booking succeeds
            b1 = DBMSEngine.create_booking(
                user_id=match["user_id"],
                vehicle_id=match["vehicle_id"],
                station_id=match["station_id"],
                booking_date=test_date,
                start_time_val="10:00",
                end_time_val="11:00",
                charger_id=match["charger_id"],
                is_admin=True,
            )
            booking1_id = b1["id"]

            # Overlapping second booking fails with DoubleBookingConflictError
            with self.assertRaises(DoubleBookingConflictError):
                DBMSEngine.create_booking(
                    user_id=match["user_id"],
                    vehicle_id=match["vehicle_id"],
                    station_id=match["station_id"],
                    booking_date=test_date,
                    start_time_val="10:30",
                    end_time_val="11:30",
                    charger_id=match["charger_id"],
                    is_admin=True,
                )

        finally:
            if booking1_id:
                cleanup_cur = conn.cursor()
                cleanup_cur.execute("DELETE FROM bookings WHERE id = %s", (booking1_id,))
                conn.commit()
                cleanup_cur.close()
            cursor.close()
            conn.close()


if __name__ == "__main__":
    unittest.main()
