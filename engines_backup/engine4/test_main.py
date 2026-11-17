"""Smoke tests for Engine 4's app and monitoring entry points."""

import unittest
from unittest.mock import patch

from engines.engine4.main import main
from engines.engine4_se_web import MonitoringEngine, create_app


class TestEngine4EntryPoint(unittest.TestCase):
    def test_existing_health_endpoint_is_available_without_database(self):
        app = create_app()
        app.config["TESTING"] = True

        response = app.test_client().get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "success")

    def test_monitoring_facade_preserves_scanned_at_contract(self):
        report = {"scan_time": "2026-11-17 12:00:00", "conflicts": []}
        with patch(
            "backend.services.conflict_service.ConflictService.detect_all_conflicts",
            return_value=report,
        ):
            result = MonitoringEngine.detect_all_conflicts()

        self.assertEqual(result["scanned_at"], report["scan_time"])
        self.assertIs(result, report)

    def test_main_runs_the_existing_app_factory(self):
        app = create_app()
        app.config["DEBUG"] = False
        with patch("engines.engine4.main.create_app", return_value=app):
            with patch.object(app, "run") as run:
                self.assertEqual(
                    main(["--host", "127.0.0.1", "--port", "5055"]),
                    0,
                )

        run.assert_called_once_with(host="127.0.0.1", port=5055, debug=False)


if __name__ == "__main__":
    unittest.main()
