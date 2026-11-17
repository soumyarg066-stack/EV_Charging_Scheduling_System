"""Smoke tests for Engine 1's standalone entry point."""

import unittest

from engines.engine1.main import run_demo


class TestEngine1EntryPoint(unittest.TestCase):
    def test_demo_uses_existing_priority_and_greedy_logic(self):
        result = run_demo()

        self.assertEqual(result["input"]["is_emergency"], True)
        self.assertEqual(result["output"]["priority_level"], 3)
        self.assertEqual(result["output"]["greedy_score"], 2.0)


if __name__ == "__main__":
    unittest.main()
