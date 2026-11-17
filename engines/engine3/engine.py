"""
Engine 3 – OS: Operating System Concurrency, Synchronization & Threading
=============================================================================
Encapsulates:
  - Thread synchronization, mutexes, and reentrant locks (threading.RLock)
  - Critical section management protecting scarce physical resources (chargers & grid limits)
  - Simultaneous booking protection: OS thread synchronization coupled with DBMS row locks
  - Race-condition prevention under high-throughput concurrent booking bursts
  - Concurrency-safe queue dispatching and background worker execution
  - Thread-pool coordination for high-concurrency workloads
"""

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager

from engines.engine1.engine import DSAEngine, QueueEngine
from engines.engine2.engine import DBMSEngine, DatabaseEngine


# ---------------------------------------------------------------------------
# Station & Charger Level Lock Registry (Mutual Exclusion)
# ---------------------------------------------------------------------------

class OSConcurrencyEngine:
    """
    OS-level synchronization subsystem providing reentrant mutexes,
    atomic critical sections, and race-condition prevention guards.
    """

    _registry_lock = threading.Lock()
    _station_locks = {}
    _charger_locks = {}
    _global_scheduling_lock = threading.RLock()
    _active_threads_count = 0
    _lock_contentions = 0

    @classmethod
    def get_station_lock(cls, station_id):
        """Returns or instantiates a reentrant mutex (RLock) dedicated to a station."""
        with cls._registry_lock:
            if station_id not in cls._station_locks:
                cls._station_locks[station_id] = threading.RLock()
            return cls._station_locks[station_id]

    @classmethod
    def get_charger_lock(cls, charger_id):
        """Returns or instantiates a reentrant mutex (RLock) dedicated to a charger unit."""
        with cls._registry_lock:
            if charger_id not in cls._charger_locks:
                cls._charger_locks[charger_id] = threading.RLock()
            return cls._charger_locks[charger_id]

    @classmethod
    @contextmanager
    def synchronized_station(cls, station_id):
        """Context manager acquiring mutual exclusion over a charging station."""
        lock = cls.get_station_lock(station_id)
        acquired = lock.acquire(timeout=10.0)
        if not acquired:
            cls._lock_contentions += 1
            raise TimeoutError(
                f"OS Concurrency timeout: Could not acquire lock for Station #{station_id} within 10s."
            )
        try:
            yield
        finally:
            lock.release()

    @classmethod
    @contextmanager
    def synchronized_charger(cls, charger_id):
        """Context manager acquiring mutual exclusion over a specific charger."""
        lock = cls.get_charger_lock(charger_id)
        acquired = lock.acquire(timeout=10.0)
        if not acquired:
            cls._lock_contentions += 1
            raise TimeoutError(
                f"OS Concurrency timeout: Could not acquire lock for Charger #{charger_id} within 10s."
            )
        try:
            yield
        finally:
            lock.release()

    @classmethod
    def safe_create_booking(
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
        """
        Guarantees strict simultaneous booking protection.
        Acquires the station mutex (OS layer) before entering the InnoDB row-level
        transaction (DBMS layer), preventing race conditions, grid overloading,
        and double-booking collisions during simultaneous concurrent booking requests.
        """
        with cls.synchronized_station(station_id):
            if charger_id:
                with cls.synchronized_charger(charger_id):
                    return DBMSEngine.create_booking(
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
            return DBMSEngine.create_booking(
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
    def safe_process_next(cls, station_id=None):
        """
        Concurrency-safe next request dispatch.
        Guarantees that two concurrent dispatch workers never dequeue or
        allocate the same waiting EV simultaneously.
        """
        if station_id:
            with cls.synchronized_station(station_id):
                return QueueEngine.process_next(station_id=station_id)

        with cls._global_scheduling_lock:
            return QueueEngine.process_next(station_id=None)

    @classmethod
    def run_concurrent_tasks(cls, callables_list, max_workers=8):
        """
        Runs a list of zero-argument callable tasks concurrently using a ThreadPoolExecutor.
        Used for concurrent benchmark testing and parallel background operations.
        Returns a list of (success: bool, result_or_exception).
        """
        results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(fn) for fn in callables_list]
            for future in as_completed(futures):
                try:
                    res = future.result()
                    results.append((True, res))
                except Exception as exc:
                    results.append((False, exc))
        return results

    @classmethod
    def get_metrics(cls):
        """Returns live OS concurrency and lock metrics."""
        with cls._registry_lock:
            return {
                "active_station_locks": len(cls._station_locks),
                "active_charger_locks": len(cls._charger_locks),
                "lock_contentions": cls._lock_contentions,
                "active_system_threads": threading.active_count(),
            }


# ---------------------------------------------------------------------------
# Engine 3 Unified Class
# ---------------------------------------------------------------------------

class OSEngine:
    """Unified Facade for Engine 3 - Operating Systems Principles."""

    get_station_lock = OSConcurrencyEngine.get_station_lock
    get_charger_lock = OSConcurrencyEngine.get_charger_lock
    synchronized_station = OSConcurrencyEngine.synchronized_station
    synchronized_charger = OSConcurrencyEngine.synchronized_charger
    safe_create_booking = OSConcurrencyEngine.safe_create_booking
    safe_process_next = OSConcurrencyEngine.safe_process_next
    run_concurrent_tasks = OSConcurrencyEngine.run_concurrent_tasks
    get_metrics = OSConcurrencyEngine.get_metrics
