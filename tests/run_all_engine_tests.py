"""Run all engine suites against a disposable clone of the configured database."""

import argparse
import os
import sys
import unittest
import uuid

import mysql.connector

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.config import Config
from tests.test_engine1_dsa import TestEngine1DSA
from tests.test_engine2_dbms import TestEngine2DBMS
from tests.test_engine3_os import TestEngine3OS
from tests.test_engine4_se_web import TestEngine4SEWeb


def _clone_database(cursor, source_name, target_name):
    cursor.execute(f"USE `{target_name}`")
    cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
    cursor.execute(
        f"SHOW FULL TABLES FROM `{source_name}` WHERE Table_type = 'BASE TABLE'"
    )
    table_names = [row[0] for row in cursor.fetchall()]

    for table_name in table_names:
        cursor.execute(f"SHOW CREATE TABLE `{source_name}`.`{table_name}`")
        cursor.execute(cursor.fetchone()[1])

    for table_name in table_names:
        cursor.execute(
            f"INSERT INTO `{target_name}`.`{table_name}` "
            f"SELECT * FROM `{source_name}`.`{table_name}`"
        )

    cursor.execute("SET FOREIGN_KEY_CHECKS = 1")


def _apply_notification_migration(cursor):
    migration_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "database",
        "migrations",
        "001_notification_outbox.sql",
    )
    with open(migration_path, encoding="utf-8") as migration_file:
        cursor.execute(migration_file.read())


def _run_suite(engine=None, include_performance=False):
    test_cases = {
        "engine1": TestEngine1DSA,
        "engine2": TestEngine2DBMS,
        "engine3": TestEngine3OS,
        "engine4": TestEngine4SEWeb,
    }
    suite = unittest.TestSuite()
    selected_cases = (
        (test_cases[engine],) if engine else tuple(test_cases.values())
    )
    for test_case in selected_cases:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(test_case))

    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful() and include_performance:
        from tests.phase14_performance import run_benchmarks

        print("\nOptional performance benchmark:")
        print(run_benchmarks())

    passed = result.testsRun - len(result.failures) - len(result.errors)
    print("\n" + "=" * 70)
    print(f"Tests run: {result.testsRun}")
    print(f"Passed: {passed}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print("Status: " + ("PASS" if result.wasSuccessful() else "FAIL"))
    print("=" * 70)
    return 0 if result.wasSuccessful() else 1


def run_engine_tests(engine=None, include_performance=False):
    source_name = Config.DB_NAME
    target_name = f"evcs_engines_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    admin = None
    cursor = None
    created = False
    try:
        admin = mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            autocommit=True,
        )
        cursor = admin.cursor()
        cursor.execute(
            f"CREATE DATABASE `{target_name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        created = True
        _clone_database(cursor, source_name, target_name)
        _apply_notification_migration(cursor)
        Config.DB_NAME = target_name
        return _run_suite(engine, include_performance)
    except Exception as error:
        print(f"Engine test run failed: {error}", file=sys.stderr)
        return 1
    finally:
        Config.DB_NAME = source_name
        if cursor is not None:
            cursor.close()
        if created and admin is not None:
            cleanup_cursor = admin.cursor()
            try:
                cleanup_cursor.execute(f"DROP DATABASE `{target_name}`")
            finally:
                cleanup_cursor.close()
        if admin is not None:
            admin.close()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run engine tests against an isolated database clone."
    )
    parser.add_argument(
        "--engine",
        choices=("engine1", "engine2", "engine3", "engine4"),
        help="Run one engine suite instead of the combined suite.",
    )
    parser.add_argument(
        "--performance",
        action="store_true",
        help="Also run the Phase 14 benchmark against the disposable clone.",
    )
    arguments = parser.parse_args(argv)
    return run_engine_tests(arguments.engine, arguments.performance)


if __name__ == "__main__":
    sys.exit(main())
