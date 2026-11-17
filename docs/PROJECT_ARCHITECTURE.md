# Project Architecture

## Objective

The EV Charging Scheduling System provides a local web application for driver
registration, EV registration, charger scheduling, waiting-queue management,
station administration, conflict monitoring, and recovery. The implementation
uses the existing Flask application and MySQL database. The four modules in
`engines/` provide domain-specific entry points, while existing routes and
services remain the compatibility boundary for the UI and REST API.

## Technology

- Python 3.13 in the validation environment
- Flask and Flask-CORS
- MySQL/MariaDB with InnoDB and `mysql-connector-python`
- HTML, CSS, JavaScript, and Bootstrap 5 from a CDN
- XAMPP for local MySQL administration

No containers, machine learning, paid APIs, or additional runtime packages were
introduced for Phase 14.

## High-level flow

```text
Browser / API client
        |
        v
Flask application and route blueprints
  | auth/vehicle/station/charger routes
  | booking/allocation/queue routes
  | conflict/recovery/dashboard routes
        |
        v
Engine facades and compatibility services
  | Engine 1 DSA | Engine 2 DBMS
  | Engine 3 OS  | Engine 4 SE and Web
        |
        v
Backend service layer
  | BookingService      | AllocationService
  | QueueService        | ConflictService
  | RecoveryService     | DashboardService
        |
        v
MySQL/MariaDB (InnoDB)
  users, vehicles, stations, chargers,
  bookings, waiting_queue, audit_logs
```

`backend/app.py` keeps the public application factory and delegates app creation
to Engine 4. Routes validate requests and call compatibility services. Engine 1
provides scheduling and queue algorithms, Engine 2 owns connection and booking
transactions, Engine 3 synchronizes booking and queue dispatch, and Engine 4
integrates Flask, authorization, monitoring, and notifications. The frontend is
served by Flask; a separate frontend build or server is not required.

## Four engineering engines

| Engine | Implementation | Main responsibilities |
|---|---|---|
| **E1: Data Structures & Algorithms (DSA)** | `engines/engine1_dsa.py`; `backend/services/allocation_service.py` and `queue_service.py` adapters | Priority queue ordering, greedy charger feasibility/scoring, allocation, and disrupted-booking recovery. |
| **E2: Database Management (DBMS)** | `engines/engine2_dbms.py`; `backend/services/booking_service.py` adapter; `database/schema.sql` | MySQL connection and health checks, transactional booking lifecycle, overlap prevention, audit logging, and foreign-key-backed integrity. |
| **E3: Operating Systems (OS)** | `engines/engine3_os.py`; `backend/services/queue_service.py` adapter | Station/charger synchronization around booking and dispatch work, plus concurrent task coordination. InnoDB locks remain the cross-process authority. |
| **E4: Software Engineering & Web** | `engines/engine4_se_web.py`; `backend/routes/` and monitoring services | Flask application factory, API and frontend integration, authorization, monitoring/dashboard facade, and notification integration. |

These are application-level engineering mechanisms. OS synchronization uses
Python threads for in-process exclusion and database row locks for persisted
state. The application does not implement a separate real-time telemetry
service.

## Data model and integrity

The schema has seven InnoDB tables: `users`, `vehicles`, `stations`, `chargers`,
`bookings`, `waiting_queue`, and `audit_logs`. The configured database reported
12 foreign-key constraints during validation. Foreign keys and unique keys
protect ownership, charger/station relations, queue-to-booking relations, and
unique booking references.

For booking creation, the service locks the station, validates the requested
charger and slot, checks overlapping reservations and projected station grid
load, then inserts the booking and its audit event in one transaction. If an
audit insert fails, the booking insert is rolled back. When a booking conflict is
found, its audit event is written using the same locked transaction to avoid the
lock-order deadlock observed in a high-contention test.

Grid validation considers overlapping `CONFIRMED`, `CHARGING`, and `RESCHEDULED`
bookings. Current station load is also considered when the requested slot spans
the current time; it is not incorrectly applied to a future appointment.

## Main project areas

- `backend/routes/`: Flask request handlers and API endpoints.
- `backend/services/`: scheduling, booking, queue, conflict, recovery, and
  dashboard behavior.
- `engines/`: the four engineering engine implementations and facades.
- `backend/algorithms/`: retained package marker for compatibility.
- `frontend/templates/`: pages served by Flask.
- `frontend/static/`: browser CSS and JavaScript.
- `database/schema.sql`: schema and local seed data.
- `tests/`: engine-specific suites, isolated combined runner, and optional
  performance harness.
- `docs/`: API specification, API matrix, final test report, performance report,
  this architecture description, and demo instructions.

## Boundaries and limitations

- Conflict scans run when requested or refreshed; there is no background polling
  worker or websocket stream.
- Charger failures and overloads are simulated by application routes; no physical
  charger protocol or sensor feed is connected.
- The greedy score is a lightweight heuristic, not a global optimizer.
- The measured concurrency validation uses local Flask test clients and a local
  database. It is not a production deployment or network benchmark.
