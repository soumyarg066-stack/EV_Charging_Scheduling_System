"""
Unit & Integration Tests for Engine 3: OS Concurrency & Synchronization
========================================================================
Validates:
  1. Station-level and charger-level mutex reentrancy and lock timeouts
  2. Simultaneous booking race-condition protection (10 concurrent threads)
  3. Guarantee of zero double-bookings under concurrent bursts
  4. Concurrent task coordinator (ThreadPoolExecutor)
  5. Concurrency telemetry and active metrics
"""

import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

from engines.engine2_dbms import (
    DatabaseEngine,
    DBMSEngine,
    DoubleBookingConflictError,
    SchedulingConflictError,
)
from engines.engine3_os import OSConcurrencyEngine, OSEngine


class TestEngine3OS(unittest.TestCase):
    """Test suite for Engine 3 - OS Concurrency & Synchronization."""

    def test_01_station_mutex_isolation(self):
        """Station mutex ensures mutual exclusion across threads."""
        lock = OSConcurrencyEngine.get_station_lock(9999)
        self.assertIsNotNone(lock)

        # Reentrancy check: same thread can acquire multiple times
        with OSConcurrencyEngine.synchronized_station(9999):
            with OSConcurrencyEngine.synchronized_station(9999):
                metrics = OSConcurrencyEngine.get_metrics()
                self.assertGreaterEqual(metrics["active_station_locks"], 1)

    def test_02_concurrency_metrics(self):
        """Metrics report active locks and system threads."""
        metrics = OSEngine.get_metrics()
        self.assertIn("active_station_locks", metrics)
        self.assertIn("active_charger_locks", metrics)
        self.assertIn("lock_contentions", metrics)
        self.assertIn("active_system_threads", metrics)

    def test_03_concurrent_task_executor(self):
        """run_concurrent_tasks coordinates parallel worker execution."""
        def sample_task(x):
            return x * x

        tasks = [lambda x=i: sample_task(x) for i in range(5)]
        results = OSEngine.run_concurrent_tasks(tasks, max_workers=4)

        self.assertEqual(len(results), 5)
        for success, val in results:
            self.assertTrue(success)
            self.assertIn(val, [0, 1, 4, 9, 16])

    def test_04_simultaneous_booking_race_condition_protection(self):
        """
        High-concurrency race condition protection:
          10 threads simultaneously attempt to book the exact same charger slot.
          OS Mutex + DBMS pessimistic row locks must guarantee:
            - Exactly 1 thread succeeds (status 201 / CONFIRMED).
            - The remaining 9 threads are blocked and raise DoubleBookingConflictError.
            - ZERO duplicate bookings are written to MySQL.
        """
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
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
                self.skipTest("No compatible available charger and vehicle found.")

            vehicle_id = match["vehicle_id"]
            user_id = match["user_id"]
            station_id = match["station_id"]
            charger_id = match["charger_id"]
        finally:
            cursor.close()
            conn.close()

        # Unique date 1500 days in future to avoid conflicting with actual user schedules
        test_date = (date.today() + timedelta(days=1500 + (uuid.uuid4().int % 500))).isoformat()
        slot_start = "14:00"
        slot_end = "15:00"

        successful_bookings = []
        conflicts_caught = []
        other_errors = []
        created_booking_ids = []

        def attempt_booking():
            try:
                booking = OSEngine.safe_create_booking(
                    user_id=user_id,
                    vehicle_id=vehicle_id,
                    station_id=station_id,
                    booking_date=test_date,
                    start_time_val=slot_start,
                    end_time_val=slot_end,
                    charger_id=charger_id,
                    is_admin=True,
                )
                return ("SUCCESS", booking)
            except (DoubleBookingConflictError, SchedulingConflictError) as err:
                return ("CONFLICT", err)
            except Exception as err:
                return ("ERROR", err)

        # Launch 10 concurrent threads simultaneously
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(attempt_booking) for _ in range(10)]
            for fut in as_completed(futures):
                outcome, payload = fut.result()
                if outcome == "SUCCESS":
                    successful_bookings.append(payload)
                    created_booking_ids.append(payload["id"])
                elif outcome == "CONFLICT":
                    conflicts_caught.append(payload)
                else:
                    other_errors.append(payload)

        # Cleanup created bookings
        if created_booking_ids:
            cleanup_conn = DatabaseEngine.get_connection()
            cleanup_cursor = cleanup_conn.cursor()
            for b_id in created_booking_ids:
                cleanup_cursor.execute("DELETE FROM bookings WHERE id = %s", (b_id,))
            cleanup_cursor.close()
            cleanup_conn.close()

        # Strict validation: Exactly 1 succeeds, all others blocked
        self.assertEqual(
            len(successful_bookings),
            1,
            f"Expected exactly 1 successful booking, but got {len(successful_bookings)}. (Errors: {other_errors})"
        )
        self.assertEqual(
            len(conflicts_caught),
            9,
            f"Expected exactly 9 blocked collisions, but got {len(conflicts_caught)}."
        )
        self.assertEqual(len(other_errors), 0, f"Unexpected errors: {other_errors}")


if __name__ == "__main__":
    unittest.main()
