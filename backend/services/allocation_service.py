"""
AllocationService Adapter delegating to Engine 1 (DSA) - GreedyAllocationEngine and Engine 2 (DBMS).
Preserves full backward compatibility for existing routes and tests.
"""

from engines.engine1_dsa import GreedyAllocationEngine
from engines.engine2_dbms import DBMSEngine


class AllocationService:
    """Delegates to Engine 1 (DSA) - GreedyAllocationEngine."""

    @staticmethod
    def _calculate_greedy_score(charger_power, target_power):
        return GreedyAllocationEngine.calculate_greedy_score(charger_power, target_power)

    @staticmethod
    def _time_value(value):
        return GreedyAllocationEngine.time_value(value)

    @classmethod
    def grid_capacity_allows(cls, *args, **kwargs):
        return GreedyAllocationEngine.grid_capacity_allows(*args, **kwargs)

    @classmethod
    def find_feasible_chargers(cls, *args, **kwargs):
        return GreedyAllocationEngine.find_feasible_chargers(*args, **kwargs)

    @classmethod
    def allocate_next_eligible(cls, *args, **kwargs):
        return GreedyAllocationEngine.allocate_next_eligible(*args, **kwargs)

    @classmethod
    def get_user_bookings(cls, user_id, is_admin=False, station_id=None, status=None):
        return DBMSEngine.get_bookings(
            user_id=user_id,
            is_admin=is_admin,
            station_id=station_id,
            status=status,
        )

    @classmethod
    def get_booking_by_id(cls, booking_id, user_id=None, is_admin=False):
        return DBMSEngine.get_booking_by_id(
            booking_id=booking_id,
            user_id=user_id,
            is_admin=is_admin,
        )
