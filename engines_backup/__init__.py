"""
Engines Package - EV Charging Scheduling System
Consolidates the four core computer science and engineering disciplines:
  Engine 1: Data Structures & Algorithms (engines.engine1_dsa)
  Engine 2: Database Management & ACID Integrity (engines.engine2_dbms)
  Engine 3: OS Concurrency & Synchronization (engines.engine3_os)
  Engine 4: Software Engineering & Web Architecture (engines.engine4_se_web)
"""

from engines.engine1_dsa import (
    DSAEngine,
    QueueEngine,
    GreedyAllocationEngine,
    RecoveryEngine,
)
from engines.engine2_dbms import (
    DBMSEngine,
    DatabaseEngine,
    AuditEngine,
    BookingNotFoundError,
    SchedulingConflictError,
    NoCompatibleChargerError,
    GridCapacityExceededError,
    DoubleBookingConflictError,
)
from engines.engine3_os import (
    OSEngine,
    OSConcurrencyEngine,
)
from engines.engine4_se_web import (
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
