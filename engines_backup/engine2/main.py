"""Runnable database connectivity check for booking-integrity operations."""

import json
import sys

from engines.engine2_dbms import DatabaseEngine


def run_demo():
    """Verify the configured shared MySQL database without changing its data."""
    health = DatabaseEngine.check_health()
    if health.get("status") != "connected":
        raise RuntimeError(health.get("message", "Database health check failed."))

    return {
        "status": health["status"],
        "database": health["database"],
        "mysql_version": health["version"],
        "tables_count": health["tables_count"],
    }


def main():
    try:
        print(json.dumps(run_demo(), indent=2))
    except RuntimeError as error:
        print(f"Engine 2 could not connect to MySQL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
