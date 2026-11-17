# EV Charging Scheduling System

A lightweight Flask and MySQL application for EV charging reservations. It
allocates compatible chargers, prevents overlapping bookings, prioritizes the
waiting queue, detects charger/grid conflicts, and attempts automated recovery.

## Features

- Driver registration, login, and EV registration.
- Public driver portal with private vehicle, booking, and queue history.
- Database-authorized admin dashboard and station/charger management.
- Greedy charger allocation by connector, availability, power fit, slot overlap,
  and projected grid capacity.
- Transactional booking creation, cancellation, and status changes.
- FIFO waiting queue with higher priority for emergency vehicles.
- Fault, overload, and booking-conflict detection.
- In-station recovery or priority queue fallback.
- Driver/admin dashboards and audit trail.
- Optional post-commit email/SMS notifications tracked in a MySQL outbox.
- REST API and a browser API explorer.

## Architecture

The existing Flask application is organized behind four engine facades:

1. **E1 - DSA:** `engines/engine1_dsa.py` owns queue ordering, greedy charger
   allocation, and recovery algorithms.
2. **E2 - DBMS:** `engines/engine2_dbms.py` owns MySQL access, booking
   transactions, overlap checks, state transitions, and audit operations.
3. **E3 - OS:** `engines/engine3_os.py` coordinates synchronized booking and
   queue-dispatch operations using station/charger locks.
4. **E4 - SE and Web:** `engines/engine4_se_web.py` creates the Flask app and
   exposes the existing monitoring, authorization, notification, and web
   integration services.

The existing `backend/routes/` and `backend/services/` interfaces remain in
place as compatibility adapters, so the frontend and REST API contracts stay
unchanged.

Standalone packages under `engines/engine1/` through `engines/engine4/` provide
one `main.py`, README, and entry-point test per team engine. They reuse the
implementations in `engines/engine1_dsa.py` through `engines/engine4_se_web.py`
and the existing backend services; they do not duplicate scheduling, booking,
locking, conflict, or recovery logic. All database-backed operations use the
shared `backend.config.Config` and Engine 2 `DatabaseEngine` connection.

See [Project Architecture](docs/PROJECT_ARCHITECTURE.md) for the data model,
transaction flow, and implementation boundaries.

## Technology

- Python, Flask, Flask-CORS
- MySQL/MariaDB with InnoDB and `mysql-connector-python`
- HTML, CSS, JavaScript, Bootstrap 5 CDN
- XAMPP for local MySQL administration

No Docker/Kubernetes, machine learning, or paid API is required.

## Installation and XAMPP setup

1. Install Python and XAMPP.
2. Start **MySQL** from the XAMPP Control Panel. Start Apache only if you want
   phpMyAdmin.
3. If a local `.env` file is not present, copy the template and set the database
   values for your machine:

   ```powershell
   Copy-Item .env.example .env
   ```

   Keep `.env` local; do not commit database credentials or a production
   `SECRET_KEY`.
4. In phpMyAdmin, select **Import** and import `database/schema.sql`. The schema
   creates `ev_charging_db`, its InnoDB tables, foreign keys, and sample data.
   For an existing database, apply each unapplied file in
   `database/migrations/`; do not re-import the full schema. Migration
   `002_vehicle_active_status.sql` adds the vehicle active flag without
   recreating the table; existing vehicles default to active.
   `003_deactivate_existing_vehicles.sql` is a one-time fleet reset: it marks
   vehicles already in the database inactive without deleting vehicles or
   changing booking history. Apply it only when you intend to start a fresh
   active fleet.
5. Create or activate the project's Python environment and install the listed
   packages:

   ```powershell
   py -3.13 -m venv venv
   .\venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   The project already contains a `venv` in this workspace; recreating it is
   unnecessary if it works.

6. Initialize the first administrator once after database setup. Set
   `INITIAL_ADMIN_NAME`, `INITIAL_ADMIN_EMAIL`, and
   `INITIAL_ADMIN_PASSWORD` in your private environment first. Never commit the
   password:

   ```powershell
   .\venv\Scripts\python.exe -m backend.bootstrap_admin
   ```

   The password must be at least 12 characters. Public registration only
   creates driver accounts. Do not run the bootstrap command on every startup:
   it intentionally updates the configured administrator's password.

## Run the application

From the project root:

```powershell
.\venv\Scripts\Activate.ps1
python -m backend.app
```

The Flask startup does not initialize, recreate, seed, or reset database
tables. Import `database/schema.sql` only when setting up a new database; normal
application restarts use the existing MySQL records. Keep MySQL running and
point `.env` at the same database to retain users, vehicles, stations, chargers,
bookings, and queue history.

Flask serves both the backend and frontend. Useful pages:

- Home: `http://127.0.0.1:5000/`
- Register/sign in: `/register`, `/login`
- Driver dashboard: `/dashboard`
- Admin dashboard: `/admin/dashboard`
- Stations and chargers: `/stations`, `/chargers`
- Queue and recovery: `/queue`, `/recovery`
- API explorer: `/docs` (also available at `/api/docs`)

## Run an individual engine

Run these commands from the project root. Engine 1 and Engine 3 run
database-free examples; Engine 2 checks the configured MySQL connection;
Engine 4 starts the existing full Flask application and its monitoring APIs.

```powershell
.\venv\Scripts\python.exe -m engines.engine1.main
.\venv\Scripts\python.exe -m engines.engine2.main
.\venv\Scripts\python.exe -m engines.engine3.main
.\venv\Scripts\python.exe -m engines.engine4.main
```

Engine 4 accepts optional `--host` and `--port` arguments. Each engine folder's
README documents its purpose, dependencies, sample output, and standalone test
command.

## API documentation

- [Complete API matrix](docs/API_MATRIX.md)
- [OpenAPI 3.0 specification](docs/openapi.yaml)
- JSON endpoint: `GET /api/openapi.json`
- YAML endpoint: `GET /api/openapi.yaml`

There are 53 Flask API operations in the current route map. API paths,
operations, and the matrix were compared with the OpenAPI document during
Phase 14. Most protected endpoints use the session cookie created by
`POST /api/auth/login`. `POST /schedule` creates a booking;
`POST /api/schedule` remains the separate waiting-queue dispatcher.

## Public deployment

The project is prepared for production configuration but has not been deployed.
Production uses environment-provided secrets, an external MySQL-compatible
database, explicit CORS origins, secure session cookies, and a Gunicorn WSGI
entry point. See the [Deployment Guide](docs/DEPLOYMENT_GUIDE.md), [Admin
Guide](docs/ADMIN_GUIDE.md), and
[Notification Setup](docs/NOTIFICATION_SETUP.md) before publishing.

## Testing

Run the four engine suites and combined regression suite against a disposable
clone of the configured database. The source database is not modified. The
MySQL account needs permission to create and drop the temporary test database.

```powershell
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py
```

Run one engine suite or the optional performance benchmark:

```powershell
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine1
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine2
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine3
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine4
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --performance
```

The standalone entry-point tests do not require MySQL:

```powershell
.\venv\Scripts\python.exe -m unittest engines.engine1.test_main
.\venv\Scripts\python.exe -m unittest engines.engine2.test_main
.\venv\Scripts\python.exe -m unittest engines.engine3.test_main
.\venv\Scripts\python.exe -m unittest engines.engine4.test_main
```

`tests/run_isolated_tests.py` remains a backward-compatible alias for the
isolated engine runner. Do not execute `tests/phase14_performance.py` directly
against the regular application database.

## Phase 14 reports

- [Final test report](docs/FINAL_TEST_REPORT.md)
- [Performance report](docs/PERFORMANCE_REPORT.md)
- [Project architecture](docs/PROJECT_ARCHITECTURE.md)
- [Demo guide and screenshot checklist](docs/DEMO_GUIDE.md)
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [Admin Guide](docs/ADMIN_GUIDE.md)
- [Notification Setup](docs/NOTIFICATION_SETUP.md)
- [Security Test Report](docs/SECURITY_TEST_REPORT.md)
