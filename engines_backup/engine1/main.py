"""Runnable demonstration for scheduling and optimization."""

import json

from engines.engine1_dsa import GreedyAllocationEngine, QueueEngine


def run_demo():
    """Run a database-free sample through the existing priority and scoring logic."""
    is_emergency = True
    charger_power_kw = 62.0
    target_power_kw = 60.0
    return {
        "input": {
            "is_emergency": is_emergency,
            "charger_power_kw": charger_power_kw,
            "target_power_kw": target_power_kw,
        },
        "output": {
            "priority_level": QueueEngine.get_priority_level(is_emergency),
            "greedy_score": GreedyAllocationEngine.calculate_greedy_score(
                charger_power_kw, target_power_kw
            ),
        },
    }


def main():
    print(json.dumps(run_demo(), indent=2))


if __name__ == "__main__":
    main()
