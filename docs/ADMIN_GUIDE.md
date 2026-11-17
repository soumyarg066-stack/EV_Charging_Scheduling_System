# Administrator Guide

## Initialize the first administrator

Public registration always creates a `DRIVER`; it cannot assign an administrator
role. The schema does not seed a shared administrator account.

1. Configure the database environment variables and import
   `database/schema.sql`.
2. Set `INITIAL_ADMIN_NAME`, `INITIAL_ADMIN_EMAIL`, and a private
   `INITIAL_ADMIN_PASSWORD` of at least 12 characters in the local environment
   or hosting provider's secret store. The project template supplies the
   intended administrator name and email, but no password is stored in this
   repository.
3. From the project root, run this once:

   ```powershell
   .\venv\Scripts\python.exe -m backend.bootstrap_admin
   ```

   On a Linux host use `python -m backend.bootstrap_admin`.
4. Sign in at `/login`. Successful admin login redirects to
   `/admin/dashboard`.

The bootstrap command stores a Werkzeug password hash. If the configured email
already exists, it updates that account and promotes it to `ADMIN`; it also
demotes the legacy seeded development administrator when present. Do not run
the bootstrap command automatically at every startup because it resets the
configured password each time.

## Protected administration

The backend reloads the account's role from MySQL for each authenticated
request. A client-side session value or manually typed page URL cannot grant
admin access. If the database role is downgraded or the account is removed,
admin authorization stops working.

Administrators can use the dashboard and protected routes to review operational
metrics, drivers/vehicles, stations/chargers, bookings, the queue, conflicts,
recovery history, and audit records. Station/charger management, conflict
simulation/resolution, queue dispatch, recovery, diagnostics, and audit
endpoints are admin-only. Public station and charger browsing remains available
to drivers and unauthenticated visitors.

## Password and session safety

Use the authenticated password-change facility; it requires the current
password, a new password of at least 12 characters, and confirmation. A
successful change clears the session, so sign in again. The session lifetime
is eight hours. Use the logout action on shared computers.

Never put an administrator password in Python, JavaScript, HTML, documentation,
or a committed `.env` file. In production, use HTTPS and a platform-managed
secret store. For database-side emergency access revocation, set the user's
`role` to `DRIVER` or disable/remove the account according to your institution's
retention requirements.

## Routes

- Admin page: `/admin/dashboard`
- Admin metrics: `GET /api/dashboard/admin`
- Database diagnostics: `GET /api/db-check`
- Conflicts and audit: `GET /api/conflicts`, `GET /api/audit-logs`
- Recovery: `/api/recovery/*`
- Charger/station writes: `POST /api/stations`, `PUT /api/stations/{id}`,
  `POST /api/chargers`, and `PUT /api/chargers/{id}`
- Queue dispatch: `POST /api/schedule` or `POST /api/queue/process-next`

All API routes, methods, bodies, and response/error shapes are listed in
[API Matrix](./API_MATRIX.md) and [OpenAPI](./openapi.yaml).
