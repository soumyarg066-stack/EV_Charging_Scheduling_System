"""Smoke tests for Engine 3's standalone concurrency entry point."""

import unittest

from engines.engine3.main import run_demo


class TestEngine3EntryPoint(unittest.TestCase):
    def test_demo_runs_all_requests_through_station_lock(self):
        result = run_demo()

        self.assertEqual(result["input"]["concurrent_requests"], 4)
        self.assertEqual(result["output"]["completed_requests"], 4)
        self.assertEqual(
            [item["request_id"] for item in result["output"]["results"]],
            [1, 2, 3, 4],
        )
        self.assertEqual(
            {item["station_id"] for item in result["output"]["results"]},
            {result["input"]["station_id"]},
        )


if __name__ == "__main__":
    unittest.main()
