"""Compatibility adapter exposing Engine 2 booking operations to Flask routes."""

import json

from engines.engine2_dbms import (
    AuditEngine,
    BookingNotFoundError,
    DBMSEngine,
    DoubleBookingConflictError,
    GridCapacityExceededError,
    NoCompatibleChargerError,
    SchedulingConflictError,
)
from engines.engine3_os import OSEngine


class BookingService:
    """Preserves the route-facing API while delegating booking logic to the engines."""

    _parse_time = staticmethod(DBMSEngine.parse_time)
    _parse_date = staticmethod(DBMSEngine.parse_date)

    @classmethod
    def check_time_overlap(cls, *args, **kwargs):
        return DBMSEngine.check_time_overlap(*args, **kwargs)

    @classmethod
    def create_booking(
        cls,
        user_id,
        vehicle_id,
        station_id,
        booking_date,
        start_time_val,
        end_time_val,
        charger_id=None,
        energy_demanded_kwh=None,
        is_admin=False,
        battery_percentage=None,
        charging_type=None,
    ):
        return OSEngine.safe_create_booking(
            user_id=user_id,
            vehicle_id=vehicle_id,
            station_id=station_id,
            booking_date=booking_date,
            start_time_val=start_time_val,
            end_time_val=end_time_val,
            charger_id=charger_id,
            energy_demanded_kwh=energy_demanded_kwh,
            is_admin=is_admin,
            battery_percentage=battery_percentage,
            charging_type=charging_type,
        )

    @classmethod
    def update_booking_status(cls, *args, **kwargs):
        return DBMSEngine.update_booking_status(*args, **kwargs)

    @classmethod
    def confirm_pending_booking(cls, *args, **kwargs):
        return DBMSEngine.confirm_pending_booking(*args, **kwargs)

    @classmethod
    def cancel_booking(cls, *args, **kwargs):
        return DBMSEngine.cancel_booking(*args, **kwargs)

    @classmethod
    def get_bookings(cls, *args, **kwargs):
        return DBMSEngine.get_bookings(*args, **kwargs)

    @classmethod
    def get_booking_by_id(cls, *args, **kwargs):
        return DBMSEngine.get_booking_by_id(*args, **kwargs)

    @classmethod
    def _log_audit_standalone(
        cls,
        event_type,
        severity,
        user_id,
        station_id,
        charger_id,
        booking_id,
        description,
        metadata_json,
    ):
        metadata = json.loads(metadata_json) if metadata_json else None
        AuditEngine.log_event(
            event_type=event_type,
            severity=severity,
            description=description,
            user_id=user_id,
            station_id=station_id,
            charger_id=charger_id,
            booking_id=booking_id,
            metadata_dict=metadata,
        )
