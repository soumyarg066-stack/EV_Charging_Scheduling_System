# Project Demonstration Guide

## 1. Prepare the local application

1. Start **MySQL** in the XAMPP Control Panel. Apache is only needed if you use
   phpMyAdmin; Flask serves the project pages itself.
2. Confirm `.env` points to the local database. Use `.env.example` as a template
   if a local environment file has not been created.
3. If the schema has not been loaded, import `database/schema.sql` into the
   local MySQL instance using phpMyAdmin.
4. From the project root, activate the existing virtual environment and start
   Flask:

   ```powershell
   .\venv\Scripts\Activate.ps1
   python backend\app.py
   ```

5. Open `http://127.0.0.1:5000/`. The API explorer is at
   `http://127.0.0.1:5000/docs`; OpenAPI files are at
   `http://127.0.0.1:5000/api/openapi.json` and
   `http://127.0.0.1:5000/api/openapi.yaml`.

## 2. Demonstrate the driver flow

1. Register a driver from `/register`, then sign in at `/login`.
2. Register an EV from `/vehicles/register`. Choose a connector and battery
   percentage from 0 to 100.
3. Open `/book` or send the API call below. Use a vehicle owned by the signed-in
   driver, an active station, and a compatible charger type.
4. Open `/dashboard` or `/bookings/history` to inspect the booking and its
   current status. Cancel through the booking page or the booking API if needed.

### Schedule API example

Use the session cookie from `POST /api/auth/login`. Substitute a real owned
`vehicle_id`, an active `station_id`, a future date, and a charging type matching
the registered vehicle.

```http
POST http://127.0.0.1:5000/schedule
Content-Type: application/json
```

```json
{
  "vehicle_id": 3,
  "station_id": 3,
  "booking_date": "2030-05-01",
  "start_time": "14:00",
  "end_time": "15:00",
  "battery_percentage": 45,
  "charging_type": "Type2_AC"
}
```

The date, IDs, booking reference, and charger in the response are generated from
the live database. A successful response has HTTP `201` and a `booking` object;
invalid input returns `400`, missing resources return `404`, scheduling
conflicts return `409`, and an unavailable database returns `503`.

## 3. Demonstrate the admin and monitoring flows

1. Sign in with an administrator account for station/charger management.
2. Add or edit stations and chargers from the administration pages.
3. Add a waiting request from the queue interface. Add an emergency test vehicle
   only when appropriate; queue order is emergency priority first, then FIFO
   within the same priority.
4. Open `/conflicts` or call `GET /api/conflicts` to scan charger state, grid
   overload, and schedule overlaps.
5. Use the admin conflict controls to simulate a charger fault or grid overload,
   then run recovery from `/recovery`. Verify a compatible alternative booking
   or a queue fallback and inspect `/audit-logs`.
6. Refresh the admin dashboard to see database-backed counts.

### Conflict API example

```http
GET http://127.0.0.1:5000/api/conflicts
Accept: application/json
```

The response contains the scan time, system status, summary counters, and the
conflicts actually detected in the configured database:

```json
{
  "status": "success",
  "data": {
    "scan_time": "<scan timestamp>",
    "system_status": "NOMINAL",
    "summary": {
      "total_conflicts": 0,
      "critical_conflicts": 0,
      "warning_conflicts": 0,
      "faulty_chargers_count": 0,
      "grid_overloads_count": 0,
      "impacted_bookings_count": 0,
      "double_bookings_count": 0
    },
    "conflicts": []
  }
}
```

This is the response shape for a clear system; the endpoint computes the counts
and conflict list from MySQL and does not return a hardcoded sample.

## 4. Capture demonstration screenshots

Capture screenshots from the running local app, with test data appropriate to
the selected scenario:

1. Landing page and project overview.
2. Driver dashboard showing registered EVs and bookings.
3. Queue view showing emergency priority and regular FIFO order.
4. Station/charger management view.
5. Conflict page showing a simulated charger fault or overload.
6. Recovery history/audit log showing reallocation or queue fallback.
7. Admin dashboard after the metrics refresh.

Before sharing screenshots, remove or obscure personal names, email addresses,
vehicle plates, booking references, and any machine-specific secrets.

## 5. Safe test and performance commands

Run the four engine suites and combined regression suite against a temporary
database clone:

```powershell
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py
```

Run an individual engine suite or add the bounded performance workload:

```powershell
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine1
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine2
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine3
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --engine engine4
.\venv\Scripts\python.exe .\tests\run_all_engine_tests.py --performance
```

The runner requires MySQL privileges to create and drop temporary databases.
It drops only the uniquely named clone that it creates; the configured
application database is not used for test writes.
