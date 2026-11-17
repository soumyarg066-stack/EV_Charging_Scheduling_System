# REST API Matrix

The local base URL is `http://127.0.0.1:5000`; in deployment, use the public
application origin. Authenticated endpoints use the Flask session cookie
created by `POST /api/auth/login`. All request bodies are JSON.
An authenticated API may also return `503` if the server cannot verify the
account's current database role.
`GET /conflicts` returns the HTML conflicts page to browser requests that prefer
HTML; use `?format=json` or `GET /api/conflicts` for JSON.

| Method | Endpoint | Purpose | Request parameters / JSON | Success response (status) | Error status codes |
|---|---|---|---|---|---|
| GET | `/api/health` | Check Flask liveness. | None | `{"status":"success","service":"...","message":"..."}` (200) | — |
| GET | `/api/db-check` | Check MySQL connectivity and list tables (admin only). | Admin session cookie | `{"status":"success","database":"...","tables":[...]}` (200) | 401, 403, 500 |
| POST | `/api/auth/register` | Register a driver. | `{"full_name":"...","email":"...","password":"...","confirm_password":"...","phone":"..."}` (`phone` optional) | `{"status":"success","user":{...}}` (201) | 400, 409, 500 |
| POST | `/api/auth/login` | Authenticate and create a session cookie. | `{"email":"...","password":"..."}` | `{"status":"success","user":{...},"redirect_url":"..."}` (200) | 400, 401, 500 |
| POST | `/api/auth/logout` | Clear the session cookie. | None | `{"status":"success","message":"..."}` (200) | — |
| GET | `/api/auth/me` | Get the authenticated user's profile. | Session cookie | `{"status":"success","user":{...}}` (200) | 401, 500 |
| POST | `/api/auth/change-password` | Change the authenticated user's password; session is cleared after success. | `{"current_password":"...","new_password":"...","confirm_password":"..."}` (new password minimum 12 characters) | `{"status":"success","message":"..."}` (200) | 400, 401, 503 |
| POST | `/api/vehicles` | Register a vehicle for the current user. | `{"vehicle_number":"...","model_name":"...","battery_capacity_kwh":40,"current_battery_percentage":50,"charging_type":"CCS2_DC","is_emergency":false}` | `{"status":"success","vehicle":{...}}` (201) | 400, 401, 409, 500 |
| GET | `/api/vehicles` | List active vehicles for the current user; admin may use `?all=true` to include all vehicles. | Query: `all` (admin only) | `{"status":"success","count":0,"vehicles":[]}` (200) | 401, 500 |
| PATCH | `/api/vehicles/{vehicle_id}/status` | Activate or deactivate an owned vehicle; deactivation is rejected while confirmed, charging, rescheduled, or waiting bookings exist. | Path: `vehicle_id`; `{"is_active":false}` | `{"status":"success","vehicle":{"id":1,"is_active":false}}` (200) | 400, 401, 403, 404, 409, 500 |
| GET | `/api/stations` | List stations and charger counts. | None | `{"status":"success","count":0,"stations":[]}` (200) | 500 |
| GET | `/api/stations/{station_id}` | Get a station and its chargers. | Path: positive `station_id` | `{"status":"success","station":{...,"chargers":[]}}` (200) | 404, 500 |
| POST | `/api/stations` | Create a station (admin only). | `{"station_name":"...","location":"...","max_grid_capacity_kw":150,"status":"ACTIVE"}`; coordinates optional | `{"status":"success","station":{...}}` (201) | 400, 401, 403, 500 |
| PUT | `/api/stations/{station_id}` | Update station details (admin only). | Path ID; JSON may include `station_name`, `location`, `max_grid_capacity_kw`, `status`, `latitude`, `longitude` | `{"status":"success","station":{...}}` (200) | 400, 401, 403, 404, 500 |
| GET | `/api/chargers` | List chargers. | Query: `station_id`, `status`, `type` (all optional) | `{"status":"success","count":0,"chargers":[]}` (200) | 500 |
| GET | `/api/chargers/{charger_id}` | Get one charger. | Path: positive `charger_id` | `{"status":"success","charger":{...}}` (200) | 404, 500 |
| GET | `/api/stations/{station_id}/chargers` | List chargers at a station. | Path: positive `station_id` | `{"status":"success","station_id":1,"count":0,"chargers":[]}` (200) | 404, 500 |
| POST | `/api/chargers` | Create a charger (admin only). | `{"station_id":1,"charger_identifier":"...","charger_type":"CCS2_DC","power_rating_kw":50,"status":"AVAILABLE"}` | `{"status":"success","charger":{...}}` (201) | 400, 401, 403, 404, 409, 500 |
| PUT | `/api/chargers/{charger_id}` | Update a charger (admin only). | Path ID; JSON may include `charger_identifier`, `charger_type`, `power_rating_kw`, `status` | `{"status":"success","charger":{...}}` (200) | 400, 401, 403, 404, 409, 500 |
| POST | `/schedule` | Create a booking; honors vehicle emergency priority, connector compatibility, greedy charger selection, grid limits, and overlap checks. | `{"vehicle_id":3,"station_id":3,"booking_date":"YYYY-MM-DD","start_time":"14:00","end_time":"15:00","battery_percentage":45,"charging_type":"Type2_AC"}`. Optional: `charger_id`, `energy_demanded_kwh`, `battery_percentage`, `charging_type`. | `{"status":"success","booking":{...},"notifications":{"status":"PROCESSED","channels":[...]}}` (201) | 400, 401, 403, 404, 409, 415, 500, 503 |
| POST | `/api/schedule` | Admin dispatches the next eligible waiting-queue request using priority/FIFO order and greedy allocation. | Optional JSON `{"station_id":1,"queue_id":5}` or query `station_id` | `{"status":"success","allocation":{...,"notifications":{...}}}` or `{"status":"unallocated","details":{...}}` (200) | 401, 403, 500 |
| GET | `/api/allocation/available-chargers` | Preview eligible chargers and greedy scores. | Query: required `station_id`; optional `vehicle_id`, `charging_type` | `{"status":"success","count":0,"feasible_chargers":[]}` (200) | 400, 500 |
| POST | `/api/bookings` | Create a booking using the existing booking service. | `{"vehicle_id":3,"station_id":3,"booking_date":"YYYY-MM-DD","start_time":"14:00","end_time":"15:00"}`; optional `charger_id`, `energy_demanded_kwh` | `{"status":"success","booking":{...},"notifications":{"status":"PROCESSED","channels":[...]}}` (201) | 400, 401, 403, 409, 500 |
| GET | `/api/bookings` | List the current user's bookings; admin can list all. | Optional query: `station_id`, `charger_id`, `booking_date`, `status` | `{"status":"success","count":0,"bookings":[]}` (200) | 401, 500 |
| GET | `/api/bookings/{booking_id}` | Retrieve a booking. | Path: positive `booking_id` | `{"status":"success","booking":{...}}` (200) | 401, 403, 404, 500 |
| PUT, PATCH | `/api/bookings/{booking_id}/status` | Transition booking to `CHARGING`, `COMPLETED`, or `CANCELLED`. | `{"status":"CHARGING","notes":"..."}` (`notes` optional) | `{"status":"success","booking":{...}}` (200) | 400, 401, 403, 500 |
| DELETE | `/api/bookings/{booking_id}` | Cancel a booking. | Optional `{"reason":"..."}` | `{"status":"success","booking":{...}}` (200) | 400, 401, 403, 500 |
| POST | `/api/bookings/{booking_id}/cancel` | Alias to cancel a booking. | Optional `{"reason":"..."}` | `{"status":"success","booking":{...}}` (200) | 400, 401, 403, 500 |
| POST | `/api/bookings/check-overlap` | Check whether a charger slot overlaps a confirmed or charging booking. | `{"charger_id":1,"booking_date":"YYYY-MM-DD","start_time":"14:00","end_time":"15:00"}` | `{"status":"free","has_conflict":false,...}` or conflict details (200) | 400, 401 |
| POST | `/api/queue` | Add an EV request to the emergency-priority/FIFO waiting queue; vehicle must belong to caller. | `{"vehicle_id":3,"station_id":1,"energy_demanded_kwh":20}` (`energy_demanded_kwh` optional) | `{"status":"success","queue_entry":{...}}` (201) | 400, 401, 403, 409, 500 |
| GET | `/api/queue` | List queue entries in priority/FIFO order; drivers see their own entries and admins can see all. | Optional query: `station_id`, `status` (default `WAITING`) | `{"status":"success","count":0,"queue":[]}` (200) | 401, 500 |
| GET | `/api/queue/{queue_id}` | Get own queue entry (admin may access any). | Path: positive `queue_id` | `{"status":"success","queue_entry":{...}}` (200) | 401, 404, 500 |
| DELETE | `/api/queue/{queue_id}` | Cancel a waiting entry (owner or admin). | Path: positive `queue_id` | `{"status":"success","queue_id":1,...}` (200) | 400, 401, 403, 500 |
| GET | `/api/queue/position/{queue_id}` | Get own queue position and wait estimate (admin may access any). | Path: positive `queue_id` | `{"status":"success","metrics":{...}}` (200) | 401, 404, 500 |
| POST | `/api/queue/process-next` | Process the next priority/FIFO request (admin only). | Optional JSON/query `station_id` | `{"status":"success","processed":{...},"notifications":{"status":"PROCESSED","channels":[...]}}` or `processed:null` (200) | 401, 403, 500 |
| GET | `/api/conflicts` | Admin-only scan for charger faults, grid overloads, and double bookings. | Session cookie | `{"status":"success","data":{"summary":{...},"conflicts":[...]}}` (200) | 401, 403, 500 |
| GET | `/conflicts` | Admin-only alias; browser HTML is returned when HTML is preferred. | Use `?format=json` to force JSON; admin session cookie | Same shape as `/api/conflicts` (200) | 401, 403, 500 |
| GET | `/api/conflicts/summary` | Return conflict counts and system status (admin only). | Admin session cookie | `{"status":"success","system_status":"...","summary":{...}}` (200) | 401, 403, 500 |
| GET | `/api/conflicts/audit-logs` | List recent conflict/fault audit events (admin only). | Admin session; optional query `limit` (default 20) | `{"status":"success","count":0,"logs":[]}` (200) | 401, 403, 500 |
| POST | `/api/conflicts/simulate-fault` | Mark a charger faulty (admin only). | `{"charger_id":1,"fault_code":"ERR_CONN_TIMEOUT","notes":"..."}` (`fault_code`, `notes` optional) | Service result with impacted bookings (200) | 400, 401, 403, 404, 500 |
| POST | `/api/conflicts/resolve-fault` | Restore a charger to available (admin only). | `{"charger_id":1}` | Service result (200) | 400, 401, 403, 404, 500 |
| POST | `/api/conflicts/simulate-overload` | Set a station load above grid capacity (admin only). | `{"station_id":1,"overload_kw":25}` (`overload_kw` optional) | Service result (200) | 400, 401, 403, 404, 500 |
| POST | `/api/conflicts/resolve-overload` | Set a station load to the requested level (admin only). | `{"station_id":1,"target_load_kw":0}` (`target_load_kw` optional) | Service result (200) | 400, 401, 403, 404, 500 |
| GET | `/api/recovery/candidates` | List bookings needing recovery. | Optional query: `station_id`, `charger_id` | `{"status":"success","count":0,"candidates":[]}` (200) | 401, 500 |
| POST | `/api/recovery/run` | Run recovery for matching disrupted bookings. | Optional JSON: `station_id`, `charger_id`, `booking_id` | Recovery report (200) | 401, 500 |
| POST | `/api/recovery/reschedule/{booking_id}` | Recover one booking. | Path: positive `booking_id` | `{"status":"success","recovery":{...}}` (200) | 401, 500 |
| GET | `/api/recovery/history` | List recovery audit history. | Optional query: `limit` (default 20) | `{"status":"success","count":0,"history":[]}` (200) | 401, 500 |
| GET | `/api/dashboard/admin` | Get operational dashboard metrics (admin only). | Session cookie | `{"status":"success","data":{...}}` (200) | 401, 403, 500 |
| GET | `/api/dashboard/user` | Get the current driver's dashboard metrics. | Session cookie | `{"status":"success","data":{...}}` (200) | 401, 500 |
| GET | `/api/audit-logs` | List audit records (admin only). | Admin session; optional query: `event_type`, `severity`, `station_id`, `limit` (default 50) | `{"status":"success","count":0,"logs":[]}` (200) | 401, 403, 500 |
| GET | `/api/docs` | Render the existing browser API explorer (HTML, not a JSON API). | None | HTML documentation page (200) | — |
| GET | `/api/openapi.json` | Return the OpenAPI specification as JSON. | None | OpenAPI 3.0 document (200) | — |
| GET | `/api/openapi.yaml` | Download the OpenAPI specification file. | None | OpenAPI 3.0 YAML document (200) | — |

For exact schemas and examples, see [openapi.yaml](./openapi.yaml).

Booking creation responses may include a `notifications` object. Its per-channel
status is `SENT`, `FAILED`, or `SKIPPED` (or `PROCESSING` if another dispatcher
has claimed delivery); a successful booking does not imply a provider accepted
the notification.
