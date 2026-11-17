from backend.routes.health_routes import health_bp
from backend.routes.page_routes import page_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.vehicle_routes import vehicle_bp
from backend.routes.station_routes import station_bp
from backend.routes.charger_routes import charger_bp
from backend.routes.queue_routes import queue_bp
from backend.routes.allocation_routes import allocation_bp
from backend.routes.booking_routes import booking_bp
from backend.routes.conflict_routes import conflict_bp
from backend.routes.recovery_routes import recovery_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.api_docs_routes import api_docs_bp

__all__ = [
    "health_bp",
    "page_bp",
    "auth_bp",
    "vehicle_bp",
    "station_bp",
    "charger_bp",
    "queue_bp",
    "allocation_bp",
    "booking_bp",
    "conflict_bp",
    "recovery_bp",
    "dashboard_bp",
    "api_docs_bp"
]
