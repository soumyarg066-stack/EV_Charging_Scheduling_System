"""Engine 4: Flask application, authorization, monitoring, and web integration."""

import os

from flask import Flask, jsonify
from flask_cors import CORS

from backend.auth_utils import (
    _get_account_role,
    _load_current_user_role,
    admin_required,
    login_required,
)
from backend.config import Config


def get_account_role(user_id):
    """Return the authoritative role stored for an account."""
    return _get_account_role(user_id)


def load_current_user_role():
    """Load and cache the authenticated account role for the current request."""
    return _load_current_user_role()


class MonitoringEngine:
    """Expose the existing monitoring and dashboard services through Engine 4."""

    @classmethod
    def detect_all_conflicts(cls):
        from backend.services.conflict_service import ConflictService

        report = ConflictService.detect_all_conflicts()
        if "scanned_at" not in report and "scan_time" in report:
            report["scanned_at"] = report["scan_time"]
        return report

    @classmethod
    def get_admin_dashboard_metrics(cls):
        from backend.services.dashboard_service import DashboardService

        return DashboardService.get_admin_dashboard_metrics()

    @classmethod
    def get_driver_dashboard_metrics(cls, user_id):
        from backend.services.dashboard_service import DashboardService

        return DashboardService.get_user_dashboard_metrics(user_id)


class NotificationEngine:
    """Expose notification outbox operations to the web engine."""

    @staticmethod
    def enqueue_for_booking(cursor, booking_id):
        from backend.services.notification_service import NotificationService

        return NotificationService.enqueue_for_booking(cursor, booking_id)

    @staticmethod
    def dispatch_booking_notifications(booking_id):
        from backend.services.notification_service import NotificationService

        return NotificationService.dispatch_booking_notifications(booking_id)


def create_app():
    """Create the existing Flask application and register its route blueprints."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    app = Flask(
        "backend.app",
        template_folder=os.path.join(base_dir, "frontend", "templates"),
        static_folder=os.path.join(base_dir, "frontend", "static"),
    )
    app.config.from_object(Config)
    Config.validate()

    if app.config["CORS_ALLOWED_ORIGINS"]:
        CORS(
            app,
            resources={
                r"/api/*": {
                    "origins": list(app.config["CORS_ALLOWED_ORIGINS"])
                }
            },
            supports_credentials=True,
        )

    from backend.routes.allocation_routes import allocation_bp
    from backend.routes.api_docs_routes import api_docs_bp
    from backend.routes.auth_routes import auth_bp
    from backend.routes.booking_routes import booking_bp
    from backend.routes.charger_routes import charger_bp
    from backend.routes.conflict_routes import conflict_bp
    from backend.routes.dashboard_routes import dashboard_bp
    from backend.routes.health_routes import health_bp
    from backend.routes.page_routes import page_bp
    from backend.routes.queue_routes import queue_bp
    from backend.routes.recovery_routes import recovery_bp
    from backend.routes.station_routes import station_bp
    from backend.routes.vehicle_routes import vehicle_bp

    for blueprint in (
        health_bp,
        page_bp,
        auth_bp,
        vehicle_bp,
        station_bp,
        charger_bp,
        queue_bp,
        allocation_bp,
        booking_bp,
        conflict_bp,
        recovery_bp,
        dashboard_bp,
        api_docs_bp,
    ):
        app.register_blueprint(blueprint)

    @app.errorhandler(404)
    def not_found_error(error):
        return jsonify({
            "status": "error",
            "message": "The requested endpoint or page was not found.",
        }), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({
            "status": "error",
            "message": "Internal server error occurred.",
        }), 500

    return app


class SEWebEngine:
    """Unified facade for Engine 4 web and software engineering functionality."""

    create_app = staticmethod(create_app)
    login_required = staticmethod(login_required)
    admin_required = staticmethod(admin_required)
    get_account_role = staticmethod(get_account_role)
    load_current_user_role = staticmethod(load_current_user_role)
    detect_all_conflicts = staticmethod(MonitoringEngine.detect_all_conflicts)
    get_admin_dashboard_metrics = staticmethod(
        MonitoringEngine.get_admin_dashboard_metrics
    )
    get_driver_dashboard_metrics = staticmethod(
        MonitoringEngine.get_driver_dashboard_metrics
    )
    dispatch_notifications = staticmethod(
        NotificationEngine.dispatch_booking_notifications
    )
