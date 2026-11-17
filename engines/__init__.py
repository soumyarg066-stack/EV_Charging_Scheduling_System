"""
Engines Package - EV Charging Scheduling System
Consolidates the four core computer science and engineering disciplines:
  Engine 1: Scheduling & Optimization (engines.engine1)
  Engine 2: Booking & Data Integrity (engines.engine2)
  Engine 3: Concurrency & Priority Control (engines.engine3)
  Engine 4: Conflict Detection & Live Monitoring (engines.engine4)
"""

from engines.engine1 import (
    DSAEngine,
    QueueEngine,
    GreedyAllocationEngine,
    RecoveryEngine,
)
from engines.engine2 import (
    DBMSEngine,
    DatabaseEngine,
    AuditEngine,
    BookingNotFoundError,
    SchedulingConflictError,
    NoCompatibleChargerError,
    GridCapacityExceededError,
    DoubleBookingConflictError,
)
from engines.engine3 import (
    OSEngine,
    OSConcurrencyEngine,
)
from engines.engine4 import (
    SEWebEngine,
    MonitoringEngine,
    NotificationEngine,
    create_app,
)

__all__ = [
    "DSAEngine",
    "QueueEngine",
    "GreedyAllocationEngine",
    "RecoveryEngine",
    "DBMSEngine",
    "DatabaseEngine",
    "AuditEngine",
    "BookingNotFoundError",
    "SchedulingConflictError",
    "NoCompatibleChargerError",
    "GridCapacityExceededError",
    "DoubleBookingConflictError",
    "OSEngine",
    "OSConcurrencyEngine",
    "SEWebEngine",
    "MonitoringEngine",
    "NotificationEngine",
    "create_app",
]
