"""
Unit & Integration Tests for Engine 4: Software Engineering & Web Architecture
==============================================================================
Validates:
  1. Flask application factory and JSON error handlers
  2. Health check endpoint (GET /api/health)
  3. RBAC endpoint access control (@login_required, @admin_required)
  4. MonitoringEngine conflict detection and live dashboard KPI aggregation
  5. Manual Admin Confirmation endpoint (POST /api/bookings/<id>/confirm)
"""

import json
import unittest
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from backend.config import Config
from backend.services.notification_service import (
    NotificationDeliveryError,
    NotificationService,
)
from engines.engine2_dbms import DatabaseEngine
from engines.engine4_se_web import MonitoringEngine, SEWebEngine, create_app
from werkzeug.security import check_password_hash, generate_password_hash


class TestEngine4SEWeb(unittest.TestCase):
    """Test suite for Engine 4 - Software Engineering & Web Architecture."""

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def _create_notification_booking(self):
        connection = DatabaseEngine.get_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT v.id AS vehicle_id, v.user_id, s.id AS station_id,
                       c.id AS charger_id
                FROM vehicles v
                JOIN users u ON u.id = v.user_id
                JOIN stations s ON s.status = 'ACTIVE'
                JOIN chargers c ON c.station_id = s.id
                              AND c.charger_type = v.charging_type
                              AND c.status = 'AVAILABLE'
                WHERE v.is_active = 1 AND u.role = 'DRIVER'
                ORDER BY v.id, s.id, c.id
                LIMIT 1
                """
            )
            fixture = cursor.fetchone()
        finally:
            cursor.close()
            connection.close()

        if not fixture:
            self.skipTest("No active driver vehicle and station are available.")

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = fixture["user_id"]
            browser_session["user_role"] = "DRIVER"

        response = self.client.post(
            "/schedule",
            json={
                "vehicle_id": fixture["vehicle_id"],
                "station_id": fixture["station_id"],
                "charger_id": fixture["charger_id"],
                "booking_date": (
                    date.today() + timedelta(days=1000 + uuid.uuid4().int % 10000)
                ).isoformat(),
                "start_time": "14:00",
                "end_time": "15:00",
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["booking"], response.get_json()

    @staticmethod
    def _delete_booking(booking_id):
        connection = DatabaseEngine.get_connection()
        cursor = connection.cursor()
        try:
            cursor.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
            connection.commit()
        finally:
            cursor.close()
            connection.close()

    def test_01_health_endpoint(self):
        """GET /api/health returns healthy HTTP 200 response."""
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn(data.get("status"), ("success", "healthy"))
        self.assertIn("message", data)

    def test_02_rbac_unauthenticated_access_denied(self):
        """Unauthenticated requests to protected endpoints receive HTTP 401."""
        res = self.client.get("/api/bookings")
        self.assertEqual(res.status_code, 401)
        data = res.get_json()
        self.assertEqual(data.get("status"), "error")

    def test_03_rbac_driver_forbidden_from_admin_dashboard(self):
        """A user with DRIVER role receives HTTP 403 when accessing Admin APIs."""
        with self.client.session_transaction() as sess:
            sess["user_id"] = 2
            sess["user_role"] = "DRIVER"

        res = self.client.get("/api/dashboard/admin")
        self.assertEqual(res.status_code, 403)
        data = res.get_json()
        self.assertEqual(data.get("status"), "error")

    def test_04_admin_dashboard_kpi_aggregation(self):
        """Admin dashboard metrics unify all 4 CS engineering engines."""
        metrics = MonitoringEngine.get_admin_dashboard_metrics()
        self.assertIsInstance(metrics, dict)
        self.assertIn("system_health", metrics)
        self.assertIn("infrastructure", metrics)
        self.assertIn("engine_1_dsa", metrics)
        self.assertIn("engine_2_dbms", metrics)
        self.assertIn("engine_3_os", metrics)
        self.assertIn("engine_4_monitoring", metrics)
        self.assertIn("recent_audit_trail", metrics)

    def test_05_manual_admin_confirmation_endpoint(self):
        """
        POST /api/bookings/<id>/confirm:
          - Denies unauthenticated access (401).
          - Denies non-admin drivers (403).
          - Allows admin to manually confirm a PENDING booking in MySQL (200).
        """
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        booking_id = None
        try:
            cursor.execute("SELECT id FROM vehicles LIMIT 1")
            veh = cursor.fetchone()
            cursor.execute("SELECT id FROM stations LIMIT 1")
            st = cursor.fetchone()
            cursor.execute("SELECT id FROM chargers LIMIT 1")
            ch = cursor.fetchone()

            if not veh or not st or not ch:
                self.skipTest("Missing fixture data for confirmation test.")

            test_ref = f"BK-TEST-API-CONF-{uuid.uuid4().hex[:6].upper()}"
            cursor.execute(
                """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id, charger_id,
                    booking_date, start_time, end_time, priority, status
                ) VALUES (%s, 1, %s, %s, %s, CURDATE(), '16:00:00', '17:00:00', 'REGULAR', 'PENDING')
                """,
                (test_ref, veh["id"], st["id"], ch["id"]),
            )
            booking_id = cursor.lastrowid
            conn.commit()

            # 1. Unauthenticated test (401)
            unauth_res = self.client.post(f"/api/bookings/{booking_id}/confirm")
            self.assertEqual(unauth_res.status_code, 401)

            # 2. Driver role test (403)
            with self.client.session_transaction() as sess:
                sess["user_id"] = 2
                sess["user_role"] = "DRIVER"
            driver_res = self.client.post(f"/api/bookings/{booking_id}/confirm")
            self.assertEqual(driver_res.status_code, 403)

            # 3. Admin role test (200 success)
            with self.client.session_transaction() as sess:
                sess["user_id"] = 1
                sess["user_role"] = "ADMIN"

            admin_res = self.client.post(
                f"/api/bookings/{booking_id}/confirm",
                json={"notes": "Manual admin approval from test."}
            )
            self.assertEqual(admin_res.status_code, 200)
            res_data = admin_res.get_json()
            self.assertEqual(res_data.get("status"), "success")
            self.assertEqual(res_data["booking"]["new_status"], "CONFIRMED")

            # 4. Verify in MySQL database that row was updated to CONFIRMED
            cursor.execute("SELECT status, allocated_at, booking_reference FROM bookings WHERE id = %s", (booking_id,))
            confirmed_row = cursor.fetchone()
            self.assertEqual(confirmed_row["status"], "CONFIRMED")
            self.assertIsNotNone(confirmed_row["allocated_at"])
            self.assertEqual(confirmed_row["booking_reference"], test_ref)

        finally:
            if booking_id:
                cursor.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
                conn.commit()
            cursor.close()
            conn.close()

    def test_06_driver_dashboard_metrics(self):
        """Driver dashboard returns driver vehicle summary and overview metrics."""
        metrics = MonitoringEngine.get_driver_dashboard_metrics(user_id=2)
        self.assertIsInstance(metrics, dict)
        self.assertIn("vehicles", metrics)
        self.assertIn("active_bookings", metrics)
        self.assertIn("history_summary", metrics)
        self.assertIn("stations_overview", metrics)

    def test_07_input_validation_on_schedule(self):
        """Schedule endpoint rejects missing fields, negative IDs, and non-finite percentages."""
        with self.client.session_transaction() as sess:
            sess["user_id"] = 2
            sess["user_role"] = "DRIVER"

        # Missing required fields -> 400
        res1 = self.client.post("/schedule", json={})
        self.assertEqual(res1.status_code, 400)
        self.assertIn("missing_fields", res1.get_json())

        # Negative vehicle_id -> 400
        res2 = self.client.post("/schedule", json={
            "vehicle_id": -5,
            "station_id": 1,
            "booking_date": "2026-12-01",
            "start_time": "14:00",
            "end_time": "15:00",
        })
        self.assertEqual(res2.status_code, 400)

        # Invalid charging type -> 400
        res3 = self.client.post("/schedule", json={
            "vehicle_id": 1,
            "station_id": 1,
            "booking_date": "2026-12-01",
            "start_time": "14:00",
            "end_time": "15:00",
            "charging_type": "INVALID_CONNECTOR",
        })
        self.assertEqual(res3.status_code, 400)

    def test_08_driver_cannot_access_other_users_booking(self):
        """Driver session receives HTTP 403 when trying to access another user's booking."""
        with self.client.session_transaction() as sess:
            sess["user_id"] = 2
            sess["user_role"] = "DRIVER"

        # Query a booking that belongs to user 1 or user 3
        conn = DatabaseEngine.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM bookings WHERE user_id != 2 LIMIT 1")
            other_b = cursor.fetchone()
            if not other_b:
                self.skipTest("No bookings belonging to other users.")

            res = self.client.get(f"/api/bookings/{other_b['id']}")
            self.assertEqual(res.status_code, 403)
        finally:
            cursor.close()
            conn.close()

    def test_driver_cannot_enqueue_another_users_vehicle(self):
        connection = DatabaseEngine.get_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT v.id AS vehicle_id, s.id AS station_id
                FROM vehicles v
                JOIN stations s ON s.status = 'ACTIVE'
                WHERE v.user_id != %s AND v.is_active = 1
                ORDER BY v.id, s.id
                LIMIT 1
                """,
                (2,),
            )
            fixture = cursor.fetchone()
        finally:
            cursor.close()
            connection.close()

        if not fixture:
            self.skipTest("No active vehicle owned by another user is available.")

        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 2
            browser_session["user_role"] = "DRIVER"
        response = self.client.post(
            "/api/queue",
            json={
                "vehicle_id": fixture["vehicle_id"],
                "station_id": fixture["station_id"],
            },
        )
        self.assertEqual(response.status_code, 403, response.get_json())

    def test_09_conflict_detection_service(self):
        """MonitoringEngine.detect_all_conflicts returns structured anomalies and summary."""
        conflicts = MonitoringEngine.detect_all_conflicts()
        self.assertIsInstance(conflicts, dict)
        self.assertIn("system_status", conflicts)
        self.assertIn("summary", conflicts)
        self.assertIn("conflicts", conflicts)
        self.assertIn("scanned_at", conflicts)

    def test_existing_frontend_and_api_documentation_routes(self):
        for path in (
            "/",
            "/register",
            "/login",
            "/stations",
            "/chargers",
            "/docs",
            "/api/docs",
            "/api/openapi.json",
            "/api/openapi.yaml",
            "/api/health",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_public_registration_creates_a_hashed_driver_account(self):
        token = uuid.uuid4().hex[:12]
        email = f"engine4-{token}@example.test"
        password = "Engine4Registration!23"
        try:
            response = self.client.post(
                "/api/auth/register",
                json={
                    "full_name": "Engine 4 Test Driver",
                    "email": email,
                    "password": password,
                    "confirm_password": password,
                    "role": "ADMIN",
                },
            )
            self.assertEqual(response.status_code, 201, response.get_json())
            self.assertEqual(response.get_json()["user"]["role"], "DRIVER")

            connection = DatabaseEngine.get_connection()
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, password_hash, role FROM users WHERE email = %s",
                    (email,),
                )
                account = cursor.fetchone()
            finally:
                cursor.close()
                connection.close()

            self.assertIsNotNone(account)
            self.assertEqual(account["role"], "DRIVER")
            self.assertNotEqual(account["password_hash"], password)
            self.assertTrue(check_password_hash(account["password_hash"], password))
        finally:
            connection = DatabaseEngine.get_connection()
            cursor = connection.cursor()
            try:
                cursor.execute("DELETE FROM users WHERE email = %s", (email,))
                connection.commit()
            finally:
                cursor.close()
                connection.close()

    def test_database_account_role_remains_authoritative(self):
        token = uuid.uuid4().hex[:12]
        email = f"engine4-admin-{token}@example.test"
        connection = DatabaseEngine.get_connection()
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'ADMIN')
                """,
                (
                    "Engine 4 Test Administrator",
                    email,
                    generate_password_hash(uuid.uuid4().hex),
                ),
            )
            admin_id = cursor.lastrowid
            connection.commit()
        finally:
            cursor.close()
            connection.close()

        try:
            with self.client.session_transaction() as browser_session:
                browser_session["user_id"] = admin_id
                browser_session["user_role"] = "DRIVER"
            self.assertEqual(
                self.client.get("/api/dashboard/admin").status_code,
                200,
            )

            connection = DatabaseEngine.get_connection()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "UPDATE users SET role = 'DRIVER' WHERE id = %s",
                    (admin_id,),
                )
                connection.commit()
            finally:
                cursor.close()
                connection.close()
            self.assertEqual(
                self.client.get("/api/dashboard/admin").status_code,
                403,
            )
        finally:
            connection = DatabaseEngine.get_connection()
            cursor = connection.cursor()
            try:
                cursor.execute("DELETE FROM users WHERE id = %s", (admin_id,))
                connection.commit()
            finally:
                cursor.close()
                connection.close()

    def test_confirmed_booking_notification_delivery_is_idempotent(self):
        def verify_committed_booking(details):
            connection = DatabaseEngine.get_connection()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT status FROM bookings WHERE id = %s",
                    (details["booking_id"],),
                )
                self.assertEqual(cursor.fetchone()[0], "CONFIRMED")
            finally:
                cursor.close()
                connection.close()

        booking_id = None
        try:
            with (
                patch.object(NotificationService, "_email_configuration_error", return_value=None),
                patch.object(NotificationService, "_sms_configuration_error", return_value=None),
                patch.object(
                    NotificationService,
                    "_send_email",
                    side_effect=verify_committed_booking,
                ) as email_sender,
                patch.object(
                    NotificationService,
                    "_send_http_sms",
                    side_effect=verify_committed_booking,
                ) as sms_sender,
            ):
                booking, response = self._create_notification_booking()
                booking_id = booking["id"]
                self.assertEqual(response["notifications"]["status"], "PROCESSED")
                self.assertEqual(
                    {row["status"] for row in response["notifications"]["channels"]},
                    {"SENT"},
                )
                repeated = NotificationService.dispatch_booking_notifications(booking_id)

            email_sender.assert_called_once()
            sms_sender.assert_called_once()
            self.assertEqual({row["status"] for row in repeated["channels"]}, {"SENT"})
        finally:
            if booking_id is not None:
                self._delete_booking(booking_id)

    def test_notification_provider_failure_does_not_undo_booking(self):
        booking_id = None
        try:
            with (
                patch.object(NotificationService, "_email_configuration_error", return_value=None),
                patch.object(NotificationService, "_sms_configuration_error", return_value=None),
                patch.object(
                    NotificationService,
                    "_send_email",
                    side_effect=NotificationDeliveryError("SMTP test failure."),
                ) as email_sender,
                patch.object(
                    NotificationService,
                    "_send_http_sms",
                    return_value="SMS-test",
                ) as sms_sender,
            ):
                booking, response = self._create_notification_booking()
                booking_id = booking["id"]
                statuses = {
                    row["channel"]: row["status"]
                    for row in response["notifications"]["channels"]
                }
                repeated = NotificationService.dispatch_booking_notifications(booking_id)

            self.assertEqual(booking["status"], "CONFIRMED")
            self.assertEqual(statuses, {"EMAIL": "FAILED", "SMS": "SENT"})
            self.assertEqual(
                {row["status"] for row in repeated["channels"]},
                {"FAILED", "SENT"},
            )
            email_sender.assert_called_once()
            sms_sender.assert_called_once()
        finally:
            if booking_id is not None:
                self._delete_booking(booking_id)

    def test_unconfigured_notification_providers_are_recorded_as_skipped(self):
        booking_id = None
        try:
            with (
                patch.object(Config, "SMTP_HOST", ""),
                patch.object(Config, "SMTP_FROM_EMAIL", ""),
                patch.object(Config, "SMS_PROVIDER", ""),
            ):
                booking, response = self._create_notification_booking()
                booking_id = booking["id"]

            channels = {
                row["channel"]: row
                for row in response["notifications"]["channels"]
            }
            self.assertEqual(
                {row["status"] for row in channels.values()},
                {"SKIPPED"},
            )
            self.assertIn("not configured", channels["EMAIL"]["error"])
            self.assertIn("not configured", channels["SMS"]["error"])
        finally:
            if booking_id is not None:
                self._delete_booking(booking_id)

    def test_smtp_sender_formats_booking_fields_without_network(self):
        details = {
            "booking_reference": "BK-TEST-1",
            "driver_name": "Test Driver",
            "driver_email": "driver@example.test",
            "station_name": "Test Station",
            "station_address": "1 Test Road",
            "charger_identifier": "TEST-CH-1",
            "booking_date": "2030-01-02",
            "start_time": "14:00",
            "end_time": "15:00",
            "status": "CONFIRMED",
        }
        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        with (
            patch.object(Config, "SMTP_HOST", "smtp.example.test"),
            patch.object(Config, "SMTP_PORT", 587),
            patch.object(Config, "SMTP_FROM_EMAIL", "noreply@example.test"),
            patch.object(Config, "SMTP_USERNAME", ""),
            patch.object(Config, "SMTP_PASSWORD", ""),
            patch.object(Config, "SMTP_USE_SSL", False),
            patch.object(Config, "SMTP_USE_TLS", True),
            patch("backend.services.notification_service.smtplib.SMTP", return_value=smtp),
        ):
            NotificationService._send_email(details)

        message = smtp.send_message.call_args.args[0]
        self.assertEqual(message["To"], details["driver_email"])
        for expected in (
            "Test Driver",
            "BK-TEST-1",
            "Test Station",
            "1 Test Road",
            "TEST-CH-1",
            "2030-01-02",
            "14:00",
            "15:00",
            "CONFIRMED",
        ):
            self.assertIn(expected, message.get_content())
        smtp.starttls.assert_called_once()

    def test_http_sms_sender_posts_expected_fields_without_network(self):
        details = {
            "booking_reference": "BK-TEST-2",
            "driver_phone": "+15550000000",
            "station_name": "Test Station",
            "charger_identifier": "TEST-CH-2",
            "booking_date": "2030-01-03",
            "start_time": "16:00",
            "end_time": "17:00",
            "status": "CONFIRMED",
        }
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"message_id":"provider-message-id"}'
        with (
            patch.object(Config, "SMS_API_URL", "https://sms.example.test/api"),
            patch.object(Config, "SMS_API_TOKEN", "test-token"),
            patch.object(Config, "SMS_FROM_NUMBER", "+15551111111"),
            patch(
                "backend.services.notification_service.urlopen",
                return_value=response,
            ) as urlopen_mock,
        ):
            provider_id = NotificationService._send_http_sms(details)

        request = urlopen_mock.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(provider_id, "provider-message-id")
        self.assertEqual(request.full_url, "https://sms.example.test/api")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertEqual(payload["to"], details["driver_phone"])
        self.assertIn("BK-TEST-2", payload["message"])
        self.assertIn("TEST-CH-2", payload["message"])
        self.assertEqual(
            urlopen_mock.call_args.kwargs["timeout"],
            Config.SMS_TIMEOUT_SECONDS,
        )

    def test_sms_configuration_error_validation(self):
        with patch.object(Config, "SMS_PROVIDER", ""):
            self.assertEqual(NotificationService._sms_configuration_error(), "SMS provider is not configured.")

        with patch.object(Config, "SMS_PROVIDER", "invalid_provider"):
            self.assertIn("Unsupported SMS_PROVIDER", NotificationService._sms_configuration_error())

        with patch.object(Config, "SMS_PROVIDER", "console"):
            self.assertIsNone(NotificationService._sms_configuration_error())

        with patch.object(Config, "SMS_PROVIDER", "mock"):
            self.assertIsNone(NotificationService._sms_configuration_error())

        with (
            patch.object(Config, "SMS_PROVIDER", "twilio"),
            patch.object(Config, "TWILIO_ACCOUNT_SID", ""),
        ):
            self.assertIn("Twilio requires", NotificationService._sms_configuration_error())

        with (
            patch.object(Config, "SMS_PROVIDER", "twilio"),
            patch.object(Config, "TWILIO_ACCOUNT_SID", "AC123"),
            patch.object(Config, "TWILIO_AUTH_TOKEN", "auth123"),
            patch.object(Config, "TWILIO_FROM_NUMBER", "+12345"),
        ):
            self.assertIsNone(NotificationService._sms_configuration_error())

        with (
            patch.object(Config, "SMS_PROVIDER", "fast2sms"),
            patch.object(Config, "FAST2SMS_API_KEY", ""),
            patch.object(Config, "SMS_API_TOKEN", ""),
        ):
            self.assertIn("Fast2SMS requires", NotificationService._sms_configuration_error())

        with (
            patch.object(Config, "SMS_PROVIDER", "fast2sms"),
            patch.object(Config, "FAST2SMS_API_KEY", "f2s_key_123"),
        ):
            self.assertIsNone(NotificationService._sms_configuration_error())

    def test_console_sms_sender_returns_simulated_id_and_logs(self):
        details = {
            "booking_id": 99,
            "booking_reference": "BK-SIM-1",
            "driver_name": "Simulated Driver",
            "driver_phone": "+919876543210",
            "station_name": "Central Hub",
            "charger_identifier": "CH-SIM-1",
            "booking_date": "2030-01-05",
            "start_time": "10:00",
            "end_time": "11:00",
            "status": "CONFIRMED",
        }
        msg_id = NotificationService._send_console_sms(details)
        self.assertTrue(msg_id.startswith("SIM-SMS-99-"))

    def test_twilio_sms_sender_posts_to_twilio_api(self):
        details = {
            "booking_id": 101,
            "booking_reference": "BK-TW-1",
            "driver_name": "Twilio Driver",
            "driver_phone": "+1234567890",
            "station_name": "MG Road",
            "charger_identifier": "CH-TW-1",
            "booking_date": "2030-01-06",
            "start_time": "12:00",
            "end_time": "13:00",
            "status": "CONFIRMED",
        }
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"sid":"SMtest123","status":"queued"}'
        with (
            patch.object(Config, "TWILIO_ACCOUNT_SID", "ACtest123"),
            patch.object(Config, "TWILIO_AUTH_TOKEN", "authtoken123"),
            patch.object(Config, "TWILIO_FROM_NUMBER", "+18889990000"),
            patch(
                "backend.services.notification_service.urlopen",
                return_value=response,
            ) as urlopen_mock,
        ):
            provider_id = NotificationService._send_twilio_sms(details)

        request = urlopen_mock.call_args.args[0]
        self.assertEqual(provider_id, "SMtest123")
        self.assertIn("ACtest123", request.full_url)
        self.assertEqual(request.get_header("Content-type"), "application/x-www-form-urlencoded")
        self.assertTrue(request.get_header("Authorization").startswith("Basic "))
        data_str = request.data.decode("utf-8")
        self.assertIn("BK-TW-1", data_str)
        self.assertIn("%2B1234567890", data_str)

    def test_fast2sms_sender_posts_to_fast2sms_api(self):
        details = {
            "booking_id": 102,
            "booking_reference": "BK-F2S-1",
            "driver_name": "Fast Driver",
            "driver_phone": "9876543210",
            "station_name": "Indiranagar Hub",
            "charger_identifier": "CH-F2S-1",
            "booking_date": "2030-01-07",
            "start_time": "14:00",
            "end_time": "15:00",
            "status": "CONFIRMED",
        }
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"return":true,"request_id":"F2S-REQ-99","message":["SMS sent successfully."]}'
        with (
            patch.object(Config, "FAST2SMS_API_KEY", "f2skey123"),
            patch(
                "backend.services.notification_service.urlopen",
                return_value=response,
            ) as urlopen_mock,
        ):
            provider_id = NotificationService._send_fast2sms(details)

        request = urlopen_mock.call_args.args[0]
        self.assertEqual(provider_id, "F2S-REQ-99")
        self.assertIn("fast2sms.com", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "f2skey123")
        payload = json.loads(request.data)
        self.assertEqual(payload["numbers"], "9876543210")
        self.assertIn("BK-F2S-1", payload["message"])

    def test_update_profile_unauthenticated(self):
        res = self.client.put("/api/auth/profile", json={"phone": "9876543210"})
        self.assertEqual(res.status_code, 401)

    def test_update_profile_invalid_phone(self):
        with self.client.session_transaction() as sess:
            sess["user_id"] = 1
            sess["user_role"] = "DRIVER"

        with patch("backend.auth_utils._load_current_user_role", return_value="DRIVER"):
            # Less than 7 digits
            res = self.client.put("/api/auth/profile", json={"phone": "123"})
            self.assertEqual(res.status_code, 400)
            data = res.get_json()
            self.assertIn("between 7 and 15 digits", data["message"])


if __name__ == "__main__":
    unittest.main()
