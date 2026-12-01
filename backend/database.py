"""
Database connection adapter delegating to Engine 2 - DBMS.
Preserves backward compatibility for all existing scripts and tests.
"""


def get_db_connection():
    """Connect to the configured MySQL-compatible database via Engine 2 (DBMS)."""
    from engines.engine2_dbms import DatabaseEngine
    return DatabaseEngine.get_connection(autocommit=True)


def check_db_health():
    """Return connection status and basic database diagnostics via Engine 2 (DBMS)."""
    from engines.engine2_dbms import DatabaseEngine
    return DatabaseEngine.check_health()
