# Engine 2: Booking & Data Integrity

Uses the existing DBMS implementation for MySQL transactions, atomic booking
creation/cancellation, overlap prevention, rollback, state transitions, and
audit logging. All engine packages use the same `backend.config.Config` and
`DatabaseEngine` connection; no database or schema is created by this entry
point.

## Files and dependencies

- `main.py` — read-only health check against the configured MySQL database.
- `test_main.py` — unit tests for healthy and unavailable database responses.
- `engines/engine2_dbms.py` — shared database and booking transaction logic.
- `backend/config.py` — shared `.env` configuration.
- Dependencies: the project requirements; MySQL must be running and the schema
  must already be installed for the command and integration tests.

## Run from the project root

```powershell
python -m engines.engine2.main
```

The command reports a connection error and exits nonzero when MySQL is not
available. Example output when configured MySQL is reachable (the version and
table count are read from that database):

```json
{
  "status": "connected",
  "database": "ev_charging_db",
  "mysql_version": "8.0.36",
  "tables_count": 10
}
```

Run the entry-point unit tests (no database required):

```powershell
python -m unittest engines.engine2.test_main
```

Run the full Engine 2 integration suite against a disposable database clone:

```powershell
python -m tests.run_all_engine_tests --engine engine2
```
