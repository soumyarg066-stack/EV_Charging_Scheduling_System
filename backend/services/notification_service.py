import base64
import json
import logging
import smtplib
import ssl
import time
import urllib.parse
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
        provider = Config.SMS_PROVIDER.lower()
        supported = {"http_json", "twilio", "fast2sms", "console", "mock", "simulation", "log"}
        if provider not in supported:
            return f"Unsupported SMS_PROVIDER '{Config.SMS_PROVIDER}'."
        if provider == "http_json":
            required = (
                Config.SMS_API_URL,
                Config.SMS_API_TOKEN,
                Config.SMS_FROM_NUMBER,
            )
            if not all(required):
                return "HTTP JSON SMS gateway URL, token, or sender number is missing."
        elif provider == "twilio":
            sender = Config.TWILIO_FROM_NUMBER or Config.SMS_FROM_NUMBER
            if not Config.TWILIO_ACCOUNT_SID or not Config.TWILIO_AUTH_TOKEN or not sender:
                return "Twilio requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER (or SMS_FROM_NUMBER)."
        elif provider == "fast2sms":
            key = Config.FAST2SMS_API_KEY or Config.SMS_API_TOKEN
            if not key:
                return "Fast2SMS requires FAST2SMS_API_KEY (or SMS_API_TOKEN)."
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

    @classmethod
    def _format_sms_body(cls, details):
        driver = details.get("driver_name")
        driver_prefix = f"Dear {driver}, " if driver else ""
        status_text = "successfully booked and CONFIRMED" if details.get("status") == "CONFIRMED" else details.get("status", "CONFIRMED")
        return (
            f"{driver_prefix}EV charging slot {status_text}! "
            f"Booking Ref: {details['booking_reference']} at {details['station_name']}, "
            f"Date: {details['booking_date']}, Time: {details['start_time']}-{details['end_time']}, "
            f"Charger: {details['charger_identifier']}."
        )

    @classmethod
    def _send_console_sms(cls, details):
        body = cls._format_sms_body(details)
        recipient = details.get("driver_phone")
        provider_id = f"SIM-SMS-{details.get('booking_id')}-{int(time.time())}"
        logger.info(
            "SIMULATED SMS SENT: To=%s | Ref=%s | Msg=%s",
            recipient,
            details.get("booking_reference"),
            body,
        )
        print(f"\n==================== [SMS NOTIFICATION DISPATCHED] ====================")
        print(f"To Driver Phone: {recipient}")
        print(f"Driver Name:     {details.get('driver_name')}")
        print(f"Message:         {body}")
        print(f"Status:          DELIVERED (SIMULATED / CONSOLE PROVIDER)")
        print(f"Provider ID:     {provider_id}")
        print(f"========================================================================\n")
        return provider_id

    @classmethod
    def _send_twilio_sms(cls, details):
        account_sid = Config.TWILIO_ACCOUNT_SID
        auth_token = Config.TWILIO_AUTH_TOKEN
        from_number = Config.TWILIO_FROM_NUMBER or Config.SMS_FROM_NUMBER
        body = cls._format_sms_body(details)
        to_number = details.get("driver_phone")

        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        form_data = urllib.parse.urlencode({
            "To": to_number,
            "From": from_number,
            "Body": body,
        }).encode("utf-8")

        auth_header = "Basic " + base64.b64encode(f"{account_sid}:{auth_token}".encode("utf-8")).decode("utf-8")
        req = Request(
            url,
            data=form_data,
            headers={
                "Authorization": auth_header,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with urlopen(req, timeout=Config.SMS_TIMEOUT_SECONDS) as response:
                resp_text = response.read().decode("utf-8")
                res_json = json.loads(resp_text) if resp_text else {}
                return res_json.get("sid") or "TWILIO-SENT"
        except HTTPError as error:
            error_body = ""
            try:
                error_body = error.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            raise NotificationDeliveryError(
                f"Twilio SMS delivery failed with HTTP {error.code}: {error_body[:300]}"
            ) from error
        except Exception as error:
            raise NotificationDeliveryError(
                f"Twilio SMS request failed: {str(error)[:300]}"
            ) from error

    @classmethod
    def _send_fast2sms(cls, details):
        api_key = Config.FAST2SMS_API_KEY or Config.SMS_API_TOKEN
        body = cls._format_sms_body(details)
        raw_phone = str(details.get("driver_phone", "")).strip()
        cleaned_phone = "".join(filter(str.isdigit, raw_phone))
        if len(cleaned_phone) > 10 and cleaned_phone.startswith("91"):
            cleaned_phone = cleaned_phone[-10:]

        url = "https://www.fast2sms.com/dev/bulkV2"
        payload = json.dumps({
            "route": "q",
            "message": body,
            "language": "english",
            "flash": 0,
            "numbers": cleaned_phone,
        }).encode("utf-8")

        req = Request(
            url,
            data=payload,
            headers={
                "authorization": api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(req, timeout=Config.SMS_TIMEOUT_SECONDS) as response:
                resp_text = response.read().decode("utf-8")
                res_json = json.loads(resp_text) if resp_text else {}
                if res_json.get("return") is True:
                    req_id = res_json.get("request_id")
                    return str(req_id) if req_id else "FAST2SMS-SENT"
                else:
                    msg = res_json.get("message")
                    raise NotificationDeliveryError(f"Fast2SMS error: {msg}")
        except HTTPError as error:
            raise NotificationDeliveryError(
                f"Fast2SMS returned HTTP {error.code}"
            ) from error
        except Exception as error:
            raise NotificationDeliveryError(
                f"Fast2SMS request failed: {str(error)[:300]}"
            ) from error

    @classmethod
    def _send_http_sms(cls, details):
        body = cls._format_sms_body(details)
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
                    if channel == "EMAIL":
                        provider_message_id = cls._send_email(details)
                    else:
                        sms_provider = (Config.SMS_PROVIDER or "").lower()
                        if sms_provider in ("console", "mock", "simulation", "log"):
                            provider_message_id = cls._send_console_sms(details)
                        elif sms_provider == "twilio":
                            provider_message_id = cls._send_twilio_sms(details)
                        elif sms_provider == "fast2sms":
                            provider_message_id = cls._send_fast2sms(details)
                        else:
                            provider_message_id = cls._send_http_sms(details)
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
