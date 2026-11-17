import json
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from backend.app import create_app
from backend.config import Config
from backend.database import get_db_connection
from backend.services.allocation_service import AllocationService
from backend.services.conflict_service import ConflictService
from backend.services.recovery_service import RecoveryService


def _timing_summary(samples):
    return {
        "runs": len(samples),
        "min_ms": round(min(samples) * 1000, 3),
        "median_ms": round(statistics.median(samples) * 1000, 3),
        "mean_ms": round(statistics.mean(samples) * 1000, 3),
        "max_ms": round(max(samples) * 1000, 3),
    }


def run_benchmarks():
    if not Config.DB_NAME.startswith("evcs_p14_"):
        raise RuntimeError(
            "Run benchmarks through tests/run_isolated_tests.py so fixture data "
            "is written only to a disposable database clone."
        )

    token = uuid.uuid4().hex[:8].upper()
    benchmark_date = date.today() + timedelta(days=10)
    concurrent_date = date.today() + timedelta(days=11)
    station_id = None
    vehicle_ids = []
    charger_ids = []
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            INSERT INTO stations (
                station_name, location, max_grid_capacity_kw, current_load_kw, status
            ) VALUES (%s, %s, 2000, 0, 'ACTIVE')
            """,
            (f"Phase14 Benchmark {token}", "Temporary benchmark fixture"),
        )
        station_id = cursor.lastrowid

        for index in range(20):
            cursor.execute(
                """
                INSERT INTO chargers (
                    station_id, charger_identifier, charger_type, power_rating_kw, status
                ) VALUES (%s, %s, 'Type2_AC', 22, 'AVAILABLE')
                """,
                (station_id, f"P14-{token}-A{index:02d}"),
            )
            charger_ids.append(cursor.lastrowid)

        for index in range(50):
            cursor.execute(
                """
                INSERT INTO chargers (
                    station_id, charger_identifier, charger_type, power_rating_kw, status
                ) VALUES (%s, %s, 'Type2_AC', 22, 'FAULTY')
                """,
                (station_id, f"P14-{token}-F{index:02d}"),
            )
            charger_ids.append(cursor.lastrowid)
            cursor.execute(
                """
                INSERT INTO vehicles (
                    user_id, vehicle_number, model_name, battery_capacity_kwh,
                    current_battery_percentage, charging_type, is_emergency
                ) VALUES (2, %s, 'Phase 14 Benchmark EV', 60, 40, 'Type2_AC', 0)
                """,
                (f"P14-{token}-{index:03d}",),
            )
            vehicle_ids.append(cursor.lastrowid)

        faulty_charger_ids = charger_ids[20:]
        for index, (vehicle_id, charger_id) in enumerate(zip(vehicle_ids, faulty_charger_ids)):
            cursor.execute(
                """
                INSERT INTO bookings (
                    booking_reference, user_id, vehicle_id, station_id, charger_id,
                    booking_date, start_time, end_time, priority, status,
                    energy_demanded_kwh
                ) VALUES (%s, 2, %s, %s, %s, %s, '14:00:00', '15:00:00',
                          'REGULAR', 'CONFIRMED', 12)
                """,
                (
                    f"P14-{token}-B{index:03d}",
                    vehicle_id,
                    station_id,
                    charger_id,
                    benchmark_date,
                ),
            )

        allocation_samples = []
        for vehicle_id in vehicle_ids:
            started = time.perf_counter()
            AllocationService.find_feasible_chargers(
                station_id=station_id,
                vehicle_id=vehicle_id,
                booking_date=benchmark_date,
                start_time_val="16:00",
                end_time_val="17:00",
            )
            allocation_samples.append(time.perf_counter() - started)

        conflict_samples = []
        for _ in range(3):
            started = time.perf_counter()
            ConflictService.detect_all_conflicts()
            conflict_samples.append(time.perf_counter() - started)

        recovery_started = time.perf_counter()
        recovery = RecoveryService.recover_disrupted_bookings(station_id=station_id)
        recovery_elapsed = time.perf_counter() - recovery_started

        app = create_app()
        app.config["TESTING"] = True
        client = app.test_client()
        with client.session_transaction() as browser_session:
            browser_session["user_id"] = 2
            browser_session["user_role"] = "DRIVER"

        api_samples = []
        for _ in range(5):
            started = time.perf_counter()
            response = client.post(
                "/schedule",
                json={
                    "vehicle_id": vehicle_ids[0],
                    "station_id": station_id,
                    "booking_date": benchmark_date.isoformat(),
                    "start_time": "16:00",
                    "end_time": "17:00",
                },
            )
            api_samples.append(time.perf_counter() - started)
            if response.status_code != 201:
                raise RuntimeError(f"Benchmark schedule request failed: {response.get_json()}")
            booking_id = response.get_json()["booking"]["id"]
            cursor.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))

        api_client_samples = []
        for _ in range(10):
            started = time.perf_counter()
            response = client.get("/api/health")
            api_client_samples.append(time.perf_counter() - started)
            if response.status_code != 200:
                raise RuntimeError(f"Health API returned {response.status_code}")

        single_charger_id = charger_ids[0]

        def concurrent_booking():
            with app.test_client() as thread_client:
                with thread_client.session_transaction() as browser_session:
                    browser_session["user_id"] = 2
                    browser_session["user_role"] = "DRIVER"
                return thread_client.post(
                    "/schedule",
                    json={
                        "vehicle_id": vehicle_ids[0],
                        "station_id": station_id,
                        "charger_id": single_charger_id,
                        "booking_date": concurrent_date.isoformat(),
                        "start_time": "14:00",
                        "end_time": "15:00",
                    },
                )

        concurrent_started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=8) as pool:
            concurrent_responses = list(pool.map(lambda _: concurrent_booking(), range(100)))
        concurrent_elapsed = time.perf_counter() - concurrent_started
        successes = [
            response for response in concurrent_responses if response.status_code == 201
        ]
        failures = [
            response for response in concurrent_responses if response.status_code != 201
        ]
        if len(successes) != 1 or any(response.status_code != 409 for response in failures):
            raise RuntimeError(
                "Concurrency test did not produce exactly one booking and 99 conflicts: "
                f"{[response.status_code for response in concurrent_responses]}"
            )
        return {
            "fixture": {
                "available_chargers": 20,
                "faulty_chargers": 50,
                "vehicles": 50,
                "fault_recovery_bookings": 50,
                "allocation_calls": len(allocation_samples),
            },
            "allocation_50_ev_20_charger_ms": _timing_summary(allocation_samples),
            "conflict_scan_with_50_faults_ms": _timing_summary(conflict_samples),
            "recovery_50_faulted_bookings_ms": {
                "elapsed_ms": round(recovery_elapsed * 1000, 3),
                "reallocated": recovery.get("reallocated_count"),
                "requeued": recovery.get("requeued_count"),
                "failed": sum(
                    detail.get("strategy") == "FAILED"
                    for detail in recovery.get("details", [])
                ),
            },
            "schedule_api_5_calls_ms": _timing_summary(api_samples),
            "health_api_10_calls_ms": _timing_summary(api_client_samples),
            "bounded_concurrency": {
                "requests": len(concurrent_responses),
                "worker_limit": 8,
                "elapsed_ms": round(concurrent_elapsed * 1000, 3),
                "created": len(successes),
                "conflicts": len(failures),
            },
        }
    finally:
        cursor.close()
        connection.close()
        if station_id is not None:
            cleanup = get_db_connection()
            cleanup_cursor = cleanup.cursor()
            try:
                cleanup_cursor.execute(
                    "DELETE FROM bookings WHERE station_id = %s", (station_id,)
                )
                if vehicle_ids:
                    cleanup_cursor.execute(
                        "DELETE FROM vehicles WHERE id IN (%s)"
                        % ",".join(["%s"] * len(vehicle_ids)),
                        tuple(vehicle_ids),
                    )
                cleanup_cursor.execute("DELETE FROM stations WHERE id = %s", (station_id,))
                cleanup.commit()
            finally:
                cleanup_cursor.close()
                cleanup.close()


if __name__ == "__main__":
    print(json.dumps(run_benchmarks(), indent=2))
