# Security and Integration Test Report

## Scope and method

Validation ran on Windows with Python 3.13 and the configured MySQL server. The
engine test runner cloned the configured database, applied the notification
outbox migration to the clone, and dropped the clone after each run. The source
database was not used for test writes.

```powershell
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py
```

The combined suite ran 40 tests: 9 DSA, 9 DBMS, 4 OS, and 18 SE/Web. All 40
passed. See [Final Test Report](./FINAL_TEST_REPORT.md) for the application,
database, and legacy baseline details.

## Security checks executed

- Public registration ignores a requested administrator role and stores a
  password hash rather than plaintext.
- Admin API access requires a valid session and a database-backed `ADMIN` role;
  a database role downgrade removes access.
- Drivers are denied access to another driver's booking.
- Booking and queue operations retain their existing ownership/authorization
  checks.
- Database connection parameters, including TLS options, are read from the
  configured settings.
- SMTP/SMS payloads, post-commit ordering, idempotency, and provider failure
  handling were tested with network operations mocked.

## Legacy test note

The former phase-specific suite was attempted before its removal. Phase 7
passed, but the complete Phase 7-16 run did not: later scripts depended on
specific seeded vehicle IDs absent from the configured database clone, and
some tests referenced outdated adapter details. Relevant cases were migrated
and adapted into the engine suites; the failed legacy run is not reported as a
pass.

## Not tested

- Real SMTP/SMS delivery and external provider availability.
- Production hosting, DNS, HTTPS, hosted database access, or cross-origin
  browser cookies.
- Physical charger hardware or a real telemetry feed.

## Remaining checks before public use

1. Apply `database/migrations/001_notification_outbox.sql` to the target
   database.
2. Set production secrets and hosted database TLS settings in the hosting
   provider.
3. Initialize the first administrator once using the private environment
   variables described in [Admin Guide](./ADMIN_GUIDE.md).
4. Configure and verify real SMTP/SMS providers if notifications are required.
5. Deploy on HTTPS, then test the actual domain, session cookies, CORS policy,
   database network access, and authorization using non-admin and admin
   accounts.
