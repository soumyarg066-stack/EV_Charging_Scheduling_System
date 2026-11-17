# Engine 1: Scheduling & Optimization

Uses the existing DSA implementation for emergency-first FIFO queue ordering,
charger compatibility and feasibility checks, greedy allocation, and disrupted
booking recovery. The implementation remains in `engines/engine1_dsa.py`; this
package provides a root-runnable entry point without copying business logic.

## Files and dependencies

- `main.py` — a database-free sample of the existing priority and greedy score
  functions.
- `test_main.py` — entry-point smoke test.
- `engines/engine1_dsa.py` — shared scheduling, allocation, and recovery logic.
- `engines/engine2_dbms.py` — shared MySQL access used by DB-backed operations.
- Dependencies: the project requirements; database-backed operations require
  the configured MySQL database.

## Run from the project root

```powershell
python -m engines.engine1.main
```

Sample input and output:

```json
{
  "input": {
    "is_emergency": true,
    "charger_power_kw": 62.0,
    "target_power_kw": 60.0
  },
  "output": {
    "priority_level": 3,
    "greedy_score": 2.0
  }
}
```

Run the entry-point unit test:

```powershell
python -m unittest engines.engine1.test_main
```

Run the full Engine 1 integration suite against a disposable database clone:

```powershell
python -m tests.run_all_engine_tests --engine engine1
```
