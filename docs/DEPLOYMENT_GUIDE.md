# Deployment Guide

This project is prepared for deployment, but it has not been published and no
hosting accounts or paid services have been created.

## Recommended small deployment

For the first public version, deploy the Flask application and its existing
templates/static files together on one HTTPS origin. The Flask app already
serves both, so this avoids cross-origin cookies and avoids a separate
frontend build. Choose a Linux Python host that supports a persistent web
service and outbound connections to MySQL and SMTP/HTTP providers. A small
instance is sufficient for a student demonstration; check current free-tier
limits and sleep/usage policies before choosing a host.

Use a separately hosted MySQL-compatible database with backups. Do not expose
MySQL's port to the public internet; allow connections only from the web host
or a private network where available. Free database tiers can have storage,
connection, uptime, or backup limits.

## Database setup

1. Create a hosted MySQL/MariaDB database and a dedicated application user with
   access only to that database. Do not use the MySQL root account.
2. Import `database/schema.sql` for a new database. For an existing database,
   do not re-import the full schema; import only migrations that have not yet
   been applied.
3. Apply the notification outbox migration:
   `database/migrations/001_notification_outbox.sql`.
   It is safe to run more than once. Use the provider's SQL console or
   phpMyAdmin Import, or connect with the MySQL CLI and run `SOURCE` with the
   migration file's absolute path.
4. Configure database access using the platform's secret/environment-variable
   settings. In production, certificate verification is enabled by default.
   Set `DB_SSL_CA` if the database provider requires a CA bundle.

## Environment variables

Set these in the hosting provider's secret settings, not in source control:

| Variable | Required for production | Description |
|---|---:|---|
| `APP_ENV` | Yes | Set to `production`; Flask debug mode is disabled. |
| `SECRET_KEY` | Yes | Random secret of at least 32 characters. |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Yes | Hosted MySQL credentials. Production rejects loopback database hosts. |
| `DB_SSL_CA` | Provider-dependent | Database TLS CA certificate path, if required. Certificate and hostname verification are enabled by default in production. |
| `CORS_ALLOWED_ORIGINS` | Yes | Exact frontend origin(s), comma-separated; wildcards are rejected in production. For the recommended same-origin setup, set the deployed app origin. |
| `SESSION_COOKIE_SECURE` | Yes | Must be `true` in production. |
| `SESSION_COOKIE_SAMESITE` | Usually `Lax` | Use `None` only for a separately hosted cross-site frontend; that requires HTTPS and credentialed CORS. |
| `INITIAL_ADMIN_NAME`, `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD` | Initial setup | Used only when running the one-time administrator bootstrap command. Never place the password in code or commit it. |
| `SMTP_*` | Optional | Configure email delivery; see [Notification Setup](./NOTIFICATION_SETUP.md). |
| `SMS_*` | Optional | Configure the generic HTTP JSON SMS gateway; see [Notification Setup](./NOTIFICATION_SETUP.md). |

Use `.env.example` only as a local template. Do not upload `.env` to a public
repository or include secrets in build logs.

## Build, initialize, and start

On the Linux host, install dependencies from `requirements.txt`, then run the
database migration and initialize the first administrator once:

```sh
python -m pip install -r requirements.txt
python -m backend.bootstrap_admin
```

Set the start command to:

```sh
gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 wsgi:app
```

The one-worker command limits memory use. Do not run `backend.bootstrap_admin`
as every deployment's startup command: it intentionally resets the configured
administrator's password each time it runs. The hosting platform should pass
its port as `PORT`.

For local development on Windows, XAMPP remains supported:

```powershell
.\venv\Scripts\Activate.ps1
python backend\app.py
```

The Flask development server is for local development only, not public
production traffic.

## Domain, HTTPS, and frontend

1. Add the custom domain in the host's dashboard and set the DNS records it
   provides.
2. Enable the host's managed TLS/HTTPS certificate and redirect HTTP to HTTPS.
3. Test the public login, booking, and admin authorization paths after DNS and
   HTTPS are active.
4. The current frontend makes same-origin API requests and is served by Flask.
   A separate static frontend host needs a reverse proxy or frontend API-base
   configuration before it can call a different backend origin.
5. If using a separate origin, set `CORS_ALLOWED_ORIGINS` to the exact HTTPS
   frontend origin and set `SESSION_COOKIE_SAMESITE=None` and
   `SESSION_COOKIE_SECURE=true`. Do not use `*` with session credentials.

## Operations and verification

- Keep the database private and take backups before schema changes.
- Restrict environment-variable access to trusted maintainers. Rotate secrets
  if they are exposed.
- Inspect provider logs for startup/database errors without printing secret
  values.
- After deployment, check `/api/health`, sign in as a driver, and verify that
  `/api/db-check`, `/api/conflicts`, and the admin dashboard reject non-admin
  users.
- Run the engine suites against a configured test database before release:
  `python tests/run_all_engine_tests.py`. The runner creates and drops a
  disposable clone, so the MySQL account needs database create/drop privileges.
- Actual public reachability, hosted database connectivity, TLS, and provider
  delivery must be verified after deployment; they are not demonstrated by
  local tests.
