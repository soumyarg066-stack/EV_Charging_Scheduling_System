"""Backward-compatible imports for the Engine 1 implementation."""

from engines.engine1.engine import (
    DSAEngine,
    GreedyAllocationEngine,
    QueueEngine,
    RecoveryEngine,
    DijkstraRoutingEngine,
)

__all__ = [
    "DSAEngine",
    "GreedyAllocationEngine",
    "QueueEngine",
    "RecoveryEngine",
    "DijkstraRoutingEngine",
]
