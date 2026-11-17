"""
Unit & Integration Tests for Engine 1: Data Structures & Algorithms (DSA)
========================================================================
Validates:
  1. Priority level assignment (Emergency Level 3 vs Regular Level 1)
  2. FIFO queue dynamic ordering and emergency preemption
  3. Greedy allocation slack scoring function
  4. Multi-constraint charger feasibility filtering (connector match, grid limits)
  5. Recovery Strategy 1: In-station greedy port reallocation
  6. Recovery Strategy 2: Prioritized waiting queue fallback
"""

import unittest
from datetime import date, datetime, time, timedelta

from engines.engine1_dsa import (
    DSAEngine,
    GreedyAllocationEngine,
    QueueEngine,
    RecoveryEngine,
)
from engines.engine2_dbms import DatabaseEngine


class TestEngine1DSA(unittest.TestCase):
    """Test suite for Engine 1 - DSA algorithms."""

    def test_01_priority_level_assignment(self):
        """Emergency vehicles must be assigned Level 3; Regular vehicles Level 1."""
        self.assertEqual(QueueEngine.get_priority_level(True), 3)
        self.assertEqual(QueueEngine.get_priority_level(False), 1)
        self.assertEqual(DSAEngine.get_priority_level(1), 3)
        self.assertEqual(DSAEngine.get_priority_level(0), 1)

    def test_02_greedy_slack_score_calculation(self):
        """
        Greedy scoring function:
          - If charger_power >= target_power, score = charger_power - target_power (slack).
          - If charger_power < target_power, penalty = (target_power - charger_power) * 2.
          - Lower score is better.
        """
        # Exact match
        self.assertEqual(GreedyAllocationEngine.calculate_greedy_score(50.0, 50.0), 0.0)
        # Larger charger has slack
        self.assertEqual(GreedyAllocationEngine.calculate_greedy_score(60.0, 50.0), 10.0)
        self.assertEqual(GreedyAllocationEngine.calculate_greedy_score(120.0, 50.0), 70.0)
        # Smaller charger incurs 2x penalty
        self.assertEqual(GreedyAllocationEngine.calculate_greedy_score(22.0, 50.0), 56.0)

        # Better match produces lower score
        score_60 = GreedyAllocationEngine.calculate_greedy_score(60.0, 50.0)
        score_120 = GreedyAllocationEngine.calculate_greedy_score(120.0, 50.0)
        self.assertLess(score_60, score_120)

    def test_03_time_value_parsing(self):
        """time_value parser handles strings, datetime.time, and timedeltas."""
        t1 = GreedyAllocationEngine.time_value("14:30")
        self.assertEqual(t1, time(14, 30))

        t2 = GreedyAllocationEngine.time_value(time(9, 15))
        self.assertEqual(t2, time(9, 15))

        t3 = GreedyAllocationEngine.time_value(timedelta(hours=10, minutes=45))
        self.assertEqual(t3, time(10, 45))

    def test_04_fifo_ordering_and_emergency_preemption_logic(self):
        """
        Simulate an in-memory queue to verify emergency preemption over FIFO.
        Level 3 (Emergency) must be sorted ahead of Level 1 (Regular), regardless of arrival time.
        """
        queue = [
            {"id": 101, "vehicle": "REG-1", "priority_level": 1, "joined_at": "2026-11-16 10:00:00"},
            {"id": 102, "vehicle": "REG-2", "priority_level": 1, "joined_at": "2026-11-16 10:05:00"},
            {"id": 103, "vehicle": "EMG-1", "priority_level": 3, "joined_at": "2026-11-16 10:10:00"},
            {"id": 104, "vehicle": "REG-3", "priority_level": 1, "joined_at": "2026-11-16 10:12:00"},
            {"id": 105, "vehicle": "EMG-2", "priority_level": 3, "joined_at": "2026-11-16 10:15:00"},
        ]

        sorted_queue = sorted(
            queue,
            key=lambda x: (-x["priority_level"], x["joined_at"], x["id"]),
        )

        expected_order = ["EMG-1", "EMG-2", "REG-1", "REG-2", "REG-3"]
        actual_order = [item["vehicle"] for item in sorted_queue]
        self.assertEqual(actual_order, expected_order)

    def test_05_grid_capacity_evaluation(self):
        """Evaluates station grid load allowance against capacity bounds."""
        conn = None
        cursor = None
        try:
            conn = DatabaseEngine.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id FROM stations LIMIT 1")
            station = cursor.fetchone()
            if not station:
                self.skipTest("No stations found in database.")

            station_id = station["id"]
            # Far future date with zero existing load
            future_date = date.today() + timedelta(days=2000)
            allowed = DSAEngine.grid_capacity_allows(
                station_id=station_id,
                charger_power_kw=50.0,
                booking_date=future_date,
                start_time_val=time(10, 0),
                end_time_val=time(11, 0),
                cursor=cursor,
            )
            self.assertTrue(allowed)

            # Enormous power load exceeding any normal grid capacity
            impossible_load_allowed = DSAEngine.grid_capacity_allows(
                station_id=station_id,
                charger_power_kw=999999.0,
                booking_date=future_date,
                start_time_val=time(10, 0),
                end_time_val=time(11, 0),
                cursor=cursor,
            )
            self.assertFalse(impossible_load_allowed)
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def test_06_recovery_candidate_detection(self):
        """Recovery candidate scanner must run and return a valid list."""
        candidates = RecoveryEngine.get_recovery_candidates()
        self.assertIsInstance(candidates, list)

    def test_07_enqueue_and_queue_lifecycle(self):
        """QueueEngine enqueues a request, checks position metrics, and cancels it safely."""
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, user_id FROM vehicles WHERE is_active = 1 LIMIT 1")
            veh = cursor.fetchone()
            cursor.execute("SELECT id FROM stations WHERE status = 'ACTIVE' LIMIT 1")
            st = cursor.fetchone()

            if not veh or not st:
                self.skipTest("No active vehicles or stations available for queue test.")

            user_id = veh["user_id"]
            veh_id = veh["id"]
            st_id = st["id"]

            # Ensure no leftover active queue for this vehicle
            cursor.execute("""
                SELECT q.id FROM waiting_queue q
                JOIN bookings b ON q.booking_id = b.id
                WHERE b.vehicle_id = %s AND q.status = 'WAITING'
            """, (veh_id,))
            leftover = cursor.fetchall()
            for lo in leftover:
                cursor.execute("UPDATE waiting_queue SET status = 'CANCELLED' WHERE id = %s", (lo["id"],))
            conn.commit()
        finally:
            cursor.close()
            conn.close()

        res = QueueEngine.enqueue_request(
            user_id=user_id,
            vehicle_id=veh_id,
            station_id=st_id,
            energy_demanded_kwh=25.0,
        )
        self.assertIn("queue_id", res)
        self.assertEqual(res["status"], "WAITING")
        queue_id = res["queue_id"]
        booking_id = res["booking_id"]

        try:
            # Check position metrics
            metrics = QueueEngine.get_position_metrics(queue_id, user_id=user_id, is_admin=True)
            self.assertIsNotNone(metrics)
            self.assertGreaterEqual(metrics["queue_position"], 1)

            # Cancel request
            cancel_res = QueueEngine.cancel_request(queue_id, user_id=user_id, is_admin=True)
            self.assertIn("message", cancel_res)
        finally:
            cleanup_conn = DatabaseEngine.get_connection()
            cleanup_cur = cleanup_conn.cursor()
            cleanup_cur.execute("DELETE FROM waiting_queue WHERE id = %s", (queue_id,))
            cleanup_cur.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
            cleanup_conn.commit()
            cleanup_cur.close()
            cleanup_conn.close()

    def test_08_feasible_chargers_filtering(self):
        """find_feasible_chargers filters chargers by station and connector type."""
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM stations WHERE status = 'ACTIVE' LIMIT 1")
            st = cursor.fetchone()
            if not st:
                self.skipTest("No active stations.")
            st_id = st["id"]

            future_date = date.today() + timedelta(days=2500)
            ccs_chargers = GreedyAllocationEngine.find_feasible_chargers(
                station_id=st_id,
                charging_type="CCS2_DC",
                booking_date=future_date,
                start_time_val=time(11, 0),
                end_time_val=time(12, 0),
                cursor=cursor,
            )
            self.assertIsInstance(ccs_chargers, list)
            for ch in ccs_chargers:
                self.assertEqual(ch["charger_type"], "CCS2_DC")
        finally:
            cursor.close()
            conn.close()

    def test_09_recovery_engine_pipeline(self):
        """RecoveryEngine executes recovery pipeline and returns formatted results."""
        recovery_result = RecoveryEngine.recover_disrupted_bookings()
        self.assertIsInstance(recovery_result, dict)
        self.assertEqual(recovery_result.get("status"), "success")
        self.assertIn("total_candidates", recovery_result)
        self.assertIn("reallocated_count", recovery_result)
        self.assertIn("requeued_count", recovery_result)
        self.assertIn("details", recovery_result)


if __name__ == "__main__":
    unittest.main()
