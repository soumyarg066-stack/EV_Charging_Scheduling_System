"""
RecoveryService Adapter delegating to Engine 1 (DSA) - RecoveryEngine.
Preserves full backward compatibility for existing routes and tests.
"""

from engines.engine1_dsa import RecoveryEngine


class RecoveryService:
    """Delegates to Engine 1 (DSA) - RecoveryEngine."""

    @classmethod
    def get_recovery_candidates(cls, *args, **kwargs):
        return RecoveryEngine.get_recovery_candidates(*args, **kwargs)

    @classmethod
    def recover_single_booking(cls, *args, **kwargs):
        return RecoveryEngine.recover_single_booking(*args, **kwargs)

    @classmethod
    def recover_disrupted_bookings(cls, *args, **kwargs):
        return RecoveryEngine.recover_disrupted_bookings(*args, **kwargs)

    @classmethod
    def get_recovery_history(cls, *args, **kwargs):
        return RecoveryEngine.get_recovery_history(*args, **kwargs)
