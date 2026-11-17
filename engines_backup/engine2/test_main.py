"""Smoke tests for Engine 2's shared-database entry point."""

import unittest
from unittest.mock import patch

from engines.engine2.main import run_demo
from engines.engine2_dbms import DatabaseEngine


class TestEngine2EntryPoint(unittest.TestCase):
    def test_demo_reports_the_configured_database_health(self):
        health = {
            "status": "connected",
            "database": "test_database",
            "version": "8.0",
            "tables_count": 12,
            "tables": [],
        }
        with patch.object(DatabaseEngine, "check_health", return_value=health):
            result = run_demo()

        self.assertEqual(
            result,
            {
                "status": "connected",
                "database": "test_database",
                "mysql_version": "8.0",
                "tables_count": 12,
            },
        )

    def test_demo_fails_explicitly_when_database_is_unavailable(self):
        with patch.object(
            DatabaseEngine,
            "check_health",
            return_value={"status": "error", "message": "MySQL is unavailable."},
        ):
            with self.assertRaisesRegex(RuntimeError, "MySQL is unavailable"):
                run_demo()


if __name__ == "__main__":
    unittest.main()
