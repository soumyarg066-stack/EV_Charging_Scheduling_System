# Engine 3: Concurrency & Priority Control

Uses the existing concurrency facade to coordinate simultaneous booking and
queue-dispatch requests, protect station/charger critical sections, and report
lock metrics. Booking safety combines process-local Python thread locks with
Engine 2's MySQL row locks and transactions; the current implementation does
not provide a cross-process mutex.

## Files and dependencies

- `main.py` — concurrent sample requests serialized by the existing station
  lock.
- `test_main.py` — database-free entry-point test.
- `engines/engine3_os.py` — locks, synchronized booking/dispatch, and worker
  pool.
- `engines/engine2_dbms.py` — transactional booking implementation shared by
  the synchronized API.
- Dependencies: the project requirements; real booking operations require the
  configured MySQL database.

## Run from the project root

```powershell
python -m engines.engine3.main
```

Sample input and output:

```json
{
  "input": {
    "station_id": 1,
    "concurrent_requests": 4
  },
  "output": {
    "completed_requests": 4,
    "results": [
      {"request_id": 1, "station_id": 1},
      {"request_id": 2, "station_id": 1},
      {"request_id": 3, "station_id": 1},
      {"request_id": 4, "station_id": 1}
    ]
  }
}
```

Run the entry-point unit test:

```powershell
python -m unittest engines.engine3.test_main
```

Run the Engine 3 integration suite against a disposable database clone:

```powershell
python -m tests.run_all_engine_tests --engine engine3
```
