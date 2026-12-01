import os
import secrets
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


def _as_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _session_samesite():
    value = os.getenv("SESSION_COOKIE_SAMESITE", "Lax").strip()
    if value.lower() == "none":
        return "None"
    return value.capitalize()


class Config:
    """Application configuration shared by local and hosted MySQL deployments."""
    ENVIRONMENT = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY and ENVIRONMENT != "production":
        SECRET_KEY = secrets.token_hex(32)

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "ev_charging_db")
    DB_SSL_CA = os.getenv("DB_SSL_CA")
    DB_SSL_VERIFY_CERT = _as_bool(
        "DB_SSL_VERIFY_CERT", default=ENVIRONMENT == "production"
    )
    DB_SSL_VERIFY_IDENTITY = _as_bool(
        "DB_SSL_VERIFY_IDENTITY", default=ENVIRONMENT == "production"
    )

    CORS_ALLOWED_ORIGINS = tuple(
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    )
    DEBUG = ENVIRONMENT == "development" and _as_bool("FLASK_DEBUG", True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = _session_samesite()
    SESSION_COOKIE_SECURE = _as_bool(
        "SESSION_COOKIE_SECURE", default=ENVIRONMENT == "production"
    )
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "").strip()
    SMTP_USE_TLS = _as_bool("SMTP_USE_TLS", default=True)
    SMTP_USE_SSL = _as_bool("SMTP_USE_SSL", default=False)
    SMTP_TIMEOUT_SECONDS = float(os.getenv("SMTP_TIMEOUT_SECONDS", "10"))

    SMS_PROVIDER = os.getenv("SMS_PROVIDER", "").strip().lower()
    SMS_API_URL = os.getenv("SMS_API_URL", "").strip()
    SMS_API_TOKEN = os.getenv("SMS_API_TOKEN", "")
    SMS_FROM_NUMBER = os.getenv("SMS_FROM_NUMBER", "").strip()
    SMS_TIMEOUT_SECONDS = float(os.getenv("SMS_TIMEOUT_SECONDS", "10"))

    # Twilio SMS configuration
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "").strip()

    # Fast2SMS configuration (India)
    FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "").strip()

    @classmethod
    def validate(cls):
        if cls.ENVIRONMENT != "production":
            return

        if not cls.SECRET_KEY or len(cls.SECRET_KEY) < 32:
            raise RuntimeError(
                "Production requires a SECRET_KEY with at least 32 characters."
            )
        if not cls.SESSION_COOKIE_SECURE:
            raise RuntimeError("Production requires SESSION_COOKIE_SECURE=true.")
        if not cls.CORS_ALLOWED_ORIGINS or "*" in cls.CORS_ALLOWED_ORIGINS:
            raise RuntimeError(
                "Production requires explicit CORS_ALLOWED_ORIGINS; wildcards are not allowed."
            )
        if cls.DB_HOST in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError(
                "Production DB_HOST must point to a reachable hosted MySQL server."
            )
        if not cls.DB_USER or not cls.DB_PASSWORD or not cls.DB_NAME:
            raise RuntimeError(
                "Production requires DB_USER, DB_PASSWORD, and DB_NAME."
            )
