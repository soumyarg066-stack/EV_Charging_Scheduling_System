# Engine 4: Conflict Detection & Live Monitoring

Uses the existing conflict service and web facade to detect charger failures,
grid overloads, and overlapping bookings; identify affected bookings; expose
status and dashboard monitoring; and provide existing fault resolution and
recovery API operations. Recovery algorithms remain in Engine 1 and are
invoked through the current application services.

## Files and dependencies

- `main.py` — starts the existing Flask application and APIs.
- `test_main.py` — app health, monitoring-facade, and launch tests (no MySQL
  required).
- `engines/engine4_se_web.py` — shared Flask factory and monitoring facade.
- `backend/services/conflict_service.py` — live conflict detection, fault and
  overload handling, and audit events.
- `backend/services/dashboard_service.py` — live system/driver status metrics.
- Dependencies: the project requirements; database-backed monitoring and
  recovery API calls require the configured MySQL schema.

## Run from the project root

```powershell
python -m engines.engine4.main
```

Optional host and port:

```powershell
python -m engines.engine4.main --host 127.0.0.1 --port 5000
```

Sample input and output:

```text
GET http://127.0.0.1:5000/api/health
HTTP 200
{"message":"Flask backend is running successfully!","service":"EV Charging Scheduling System API","status":"success"}
```

Run the entry-point unit tests:

```powershell
python -m unittest engines.engine4.test_main
```

Run the Engine 4 integration suite against a disposable database clone:

```powershell
python -m tests.run_all_engine_tests --engine engine4
```
