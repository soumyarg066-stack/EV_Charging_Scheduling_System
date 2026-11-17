# Engine Restructuring Validation Report

**Validation date:** 2026-11-16  
**Environment:** Windows, Python 3.13, Flask, MySQL  
**Database safety:** Engine suites ran against disposable clones of the
configured database. The source database was not modified.

## Engine suites

| Suite | Tests | Result |
|---|---:|---|
| Engine 1 - DSA | 9 | PASS |
| Engine 2 - DBMS | 9 | PASS |
| Engine 3 - OS | 4 | PASS |
| Engine 4 - SE and Web | 18 | PASS |
| Combined suite | 40 | PASS |

Coverage includes queue priority and recovery, greedy allocation, booking
transactions and overlap prevention, MySQL connection configuration, concurrent
booking protection, Flask routes and authorization, account registration and
role checks, dashboard/conflict monitoring, API documentation routes, and
post-commit email/SMS outbox behavior using mocked providers.

## Application and database checks

- Started the Flask development server on `127.0.0.1:5058`; `GET /api/health`
  returned HTTP 200.
- Engine 4 route smoke tests returned HTTP 200 for the public pages, API docs,
  OpenAPI JSON/YAML, and API health endpoint.
- MySQL health check reported `connected` with seven tables.
- After the runs, source table counts were:
  users 6, vehicles 7, stations 3, chargers 8, bookings 21, waiting queue 17,
  audit logs 177.
- The notification outbox migration was applied only to temporary test clones.

## Legacy phase-suite baseline

Before removing the phase-specific test files, the old isolated phase runner
was executed. Phase 7 passed. Phases 8-16 did not pass as a complete regression
run because the scripts assume demo vehicle identifiers and data not present
in the configured database clone; further failures included stale database
adapter references and a dashboard metric mismatch. The corresponding useful
coverage was moved into the engine suites and adapted to use database fixtures
that exist at runtime.

The old phase-suite results are not represented as a passing result. This
report records the current engine-suite and startup results only.

## Limitations

- Real SMTP and SMS delivery was not attempted; provider behavior was validated
  with network calls mocked.
- No production deployment, external DNS/HTTPS, physical charger telemetry, or
  browser/device compatibility matrix was tested.
- The Flask check used the local development server.
