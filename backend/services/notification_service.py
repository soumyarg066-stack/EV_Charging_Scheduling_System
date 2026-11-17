import json
import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import mysql.connector
from mysql.connector import errorcode

from backend.config import Config
from backend.database import get_db_connection


logger = logging.getLogger(__name__)


class NotificationDeliveryError(Exception):
    """Raised when a configured notification provider cannot deliver a message."""


class NotificationService:
    """Persists and delivers one email and one SMS per confirmed booking."""

    @staticmethod
    def enqueue_for_booking(cursor, booking_id):
        try:
            cursor.executemany(
                """
                INSERT IGNORE INTO notification_outbox (booking_id, channel)
                VALUES (%s, %s)
                """,
                ((booking_id, "EMAIL"), (booking_id, "SMS")),
            )
        except mysql.connector.Error as error:
            if error.errno != errorcode.ER_NO_SUCH_TABLE:
                raise
            logger.exception(
                "Notification outbox is missing; booking %s will still commit.",
                booking_id,
            )

    @staticmethod
    def _email_configuration_error():
        if not Config.SMTP_HOST or not Config.SMTP_FROM_EMAIL:
            return "SMTP is not configured."
        if Config.SMTP_USERNAME and not Config.SMTP_PASSWORD:
            return "SMTP_USERNAME is set but SMTP_PASSWORD is missing."
        if Config.SMTP_USE_SSL and Config.SMTP_USE_TLS:
            return "Configure either SMTP implicit SSL or STARTTLS, not both."
        return None

    @staticmethod
    def _sms_configuration_error():
        if not Config.SMS_PROVIDER:
            return "SMS provider is not configured."
        if Config.SMS_PROVIDER != "http_json":
            return f"Unsupported SMS_PROVIDER '{Config.SMS_PROVIDER}'."
        required = (
            Config.SMS_API_URL,
            Config.SMS_API_TOKEN,
            Config.SMS_FROM_NUMBER,
        )
        if not all(required):
            return "HTTP JSON SMS gateway URL, token, or sender number is missing."
        return None

    @staticmethod
    def _get_booking_details(booking_id):
        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT b.id AS booking_id, b.booking_reference, b.status,
                       b.booking_date, b.start_time, b.end_time, b.charger_id,
                       u.full_name AS driver_name, u.email AS driver_email,
                       u.phone AS driver_phone, s.station_name, s.location AS station_address,
                       c.charger_identifier
                FROM bookings b
                JOIN users u ON b.user_id = u.id
                JOIN stations s ON b.station_id = s.id
                LEFT JOIN chargers c ON b.charger_id = c.id
                WHERE b.id = %s
                """,
                (booking_id,),
            )
            return cursor.fetchone()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    @staticmethod
    def _get_outbox_rows(booking_id):
        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT id, channel, status, error_message, provider_message_id
                FROM notification_outbox
                WHERE booking_id = %s
                ORDER BY channel
                """,
                (booking_id,),
            )
            return cursor.fetchall()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    @staticmethod
    def _update_outbox(notification_id, status, error_message=None, provider_message_id=None):
        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE notification_outbox
                SET status = %s, error_message = %s,
                    provider_message_id = %s,
                    sent_at = CASE WHEN %s = 'SENT' THEN NOW() ELSE sent_at END,
                    updated_at = NOW()
                WHERE id = %s AND status = 'PROCESSING'
                """,
                (
                    status,
                    error_message[:2000] if error_message else None,
                    provider_message_id,
                    status,
                    notification_id,
                ),
            )
            connection.commit()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    @staticmethod
    def _skip_outbox(notification_id, error_message):
        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE notification_outbox
                SET status = 'SKIPPED', error_message = %s, updated_at = NOW()
                WHERE id = %s AND status = 'PENDING'
                """,
                (error_message[:2000], notification_id),
            )
            connection.commit()
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    @staticmethod
    def _claim_outbox(notification_id):
        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE notification_outbox
                SET status = 'PROCESSING', attempt_count = attempt_count + 1,
                    error_message = NULL, updated_at = NOW()
                WHERE id = %s AND status = 'PENDING'
                """,
                (notification_id,),
            )
            claimed = cursor.rowcount == 1
            connection.commit()
            return claimed
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

    @staticmethod
    def _send_email(details):
        message = EmailMessage()
        message["Subject"] = f"EV charging booking confirmed: {details['booking_reference']}"
        message["From"] = Config.SMTP_FROM_EMAIL
        message["To"] = details["driver_email"]
        message.set_content(
            "\n".join(
                (
                    f"Driver: {details['driver_name']}",
                    f"Booking ID: {details['booking_reference']}",
                    f"Station: {details['station_name']}",
                    f"Address: {details['station_address']}",
                    f"Charger: {details['charger_identifier']}",
                    f"Booking date: {details['booking_date']}",
                    f"Start time: {details['start_time']}",
                    f"End time: {details['end_time']}",
                    f"Status: {details['status']}",
                )
            )
        )

        try:
            if Config.SMTP_USE_SSL:
                smtp = smtplib.SMTP_SSL(
                    Config.SMTP_HOST,
                    Config.SMTP_PORT,
                    timeout=Config.SMTP_TIMEOUT_SECONDS,
                    context=ssl.create_default_context(),
                )
            else:
                smtp = smtplib.SMTP(
                    Config.SMTP_HOST,
                    Config.SMTP_PORT,
                    timeout=Config.SMTP_TIMEOUT_SECONDS,
                )

            with smtp:
                if Config.SMTP_USE_TLS:
                    smtp.starttls(context=ssl.create_default_context())
                if Config.SMTP_USERNAME:
                    smtp.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
                smtp.send_message(message)
        except (OSError, ValueError, smtplib.SMTPException, ssl.SSLError) as error:
            detail = str(error)
            for secret in (Config.SMTP_USERNAME, Config.SMTP_PASSWORD):
                if secret:
                    detail = detail.replace(secret, "[redacted]")
            raise NotificationDeliveryError(
                f"SMTP delivery failed: {detail[:500]}"
            ) from error

        return None

    @staticmethod
    def _send_http_sms(details):
        body = (
            f"EV booking confirmed: {details['booking_reference']} at "
            f"{details['station_name']}, {details['booking_date']} "
            f"{details['start_time']}-{details['end_time']}, charger "
            f"{details['charger_identifier']}. Status: {details['status']}."
        )
        payload = json.dumps(
            {
                "to": details["driver_phone"],
                "from": Config.SMS_FROM_NUMBER,
                "message": body,
            }
        ).encode("utf-8")
        request = Request(
            Config.SMS_API_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {Config.SMS_API_TOKEN}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=Config.SMS_TIMEOUT_SECONDS) as response:
                response_body = response.read().decode("utf-8")
                if not response_body:
                    return None
                try:
                    result = json.loads(response_body)
                except json.JSONDecodeError:
                    return None
                if not isinstance(result, dict):
                    return None
                return result.get("message_id") or result.get("id")
        except HTTPError as error:
            raise NotificationDeliveryError(
                f"SMS provider returned HTTP {error.code}."
            ) from error
        except (URLError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise NotificationDeliveryError(
                "SMS provider request failed due to a network or response error."
            ) from error

    @classmethod
    def dispatch_booking_notifications(cls, booking_id):
        """Claim and deliver a booking's pending messages after its DB commit."""
        try:
            details = cls._get_booking_details(booking_id)
            if not details:
                return {
                    "status": "UNAVAILABLE",
                    "error": "Booking notification details could not be loaded.",
                    "channels": [],
                }

            rows = cls._get_outbox_rows(booking_id)
            results = []
            for row in rows:
                channel = row["channel"]
                if row["status"] != "PENDING":
                    results.append(
                        {
                            "channel": channel,
                            "status": row["status"],
                            "error": row["error_message"],
                        }
                    )
                    continue

                if details["status"] != "CONFIRMED":
                    skip_reason = "Booking is not confirmed."
                elif not details["charger_identifier"]:
                    skip_reason = "A charger has not been assigned to this booking."
                elif channel == "EMAIL" and not details["driver_email"]:
                    skip_reason = "The driver has no email address on file."
                elif channel == "SMS" and not details["driver_phone"]:
                    skip_reason = "The driver has no mobile number on file."
                elif channel == "EMAIL":
                    skip_reason = cls._email_configuration_error()
                else:
                    skip_reason = cls._sms_configuration_error()

                if skip_reason:
                    cls._skip_outbox(row["id"], skip_reason)
                    results.append(
                        {"channel": channel, "status": "SKIPPED", "error": skip_reason}
                    )
                    continue

                if not cls._claim_outbox(row["id"]):
                    results.append(
                        {"channel": channel, "status": "PROCESSING", "error": None}
                    )
                    continue

                try:
                    provider_message_id = (
                        cls._send_email(details)
                        if channel == "EMAIL"
                        else cls._send_http_sms(details)
                    )
                except NotificationDeliveryError as error:
                    logger.warning(
                        "%s notification delivery failed for booking %s: %s",
                        channel,
                        booking_id,
                        error,
                    )
                    cls._update_outbox(row["id"], "FAILED", str(error))
                    results.append(
                        {"channel": channel, "status": "FAILED", "error": str(error)}
                    )
                else:
                    cls._update_outbox(
                        row["id"],
                        "SENT",
                        provider_message_id=provider_message_id,
                    )
                    results.append(
                        {
                            "channel": channel,
                            "status": "SENT",
                            "error": None,
                            "provider_message_id": provider_message_id,
                        }
                    )

            return {"status": "PROCESSED", "channels": results}
        except (mysql.connector.Error, RuntimeError):
            logger.exception(
                "Notification tracking failed after booking %s was committed.",
                booking_id,
            )
            return {
                "status": "UNAVAILABLE",
                "error": (
                    "The booking was saved, but notification status could not "
                    "be recorded or retrieved."
                ),
                "channels": [],
            }

    @classmethod
    def dispatch_pending(cls, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000.")

        connection = None
        cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT DISTINCT booking_id
                FROM notification_outbox
                WHERE status = 'PENDING'
                ORDER BY booking_id
                LIMIT %s
                """,
                (limit,),
            )
            booking_ids = [row[0] for row in cursor.fetchall()]
        finally:
            if cursor is not None:
                cursor.close()
            if connection is not None and connection.is_connected():
                connection.close()

        return [
            cls.dispatch_booking_notifications(booking_id)
            for booking_id in booking_ids
        ]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(NotificationService.dispatch_pending(), indent=2))
