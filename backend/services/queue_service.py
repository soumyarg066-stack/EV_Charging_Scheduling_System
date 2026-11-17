"""
QueueService Adapter delegating to Engine 1 (DSA) - QueueEngine.
Preserves full backward compatibility for existing routes and tests.
"""

from engines.engine1_dsa import QueueEngine
from engines.engine3_os import OSEngine


class QueueService:
    """Delegates to Engine 1 (DSA) - QueueEngine."""

    @staticmethod
    def get_priority_level(is_emergency):
        return QueueEngine.get_priority_level(is_emergency)

    @staticmethod
    def _recalculate_positions(station_id, cursor):
        return QueueEngine.recalculate_positions(station_id, cursor)

    @classmethod
    def enqueue_request(cls, *args, **kwargs):
        return QueueEngine.enqueue_request(*args, **kwargs)

    @classmethod
    def get_ordered_queue(cls, *args, **kwargs):
        return QueueEngine.get_ordered_queue(*args, **kwargs)

    @classmethod
    def get_queue_entry_by_id(cls, *args, **kwargs):
        return QueueEngine.get_queue_entry_by_id(*args, **kwargs)

    @classmethod
    def get_position_metrics(cls, *args, **kwargs):
        return QueueEngine.get_position_metrics(*args, **kwargs)

    @classmethod
    def cancel_request(cls, *args, **kwargs):
        return QueueEngine.cancel_request(*args, **kwargs)

    @classmethod
    def process_next(cls, *args, **kwargs):
        return OSEngine.safe_process_next(*args, **kwargs)
