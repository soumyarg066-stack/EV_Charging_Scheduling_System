# Booking Notification Setup

The application has optional email and SMS notification providers. It does not
send a message unless that provider is configured, and no provider account or
external message delivery has been set up by this project.

## Delivery and booking integrity

For a confirmed booking, email and SMS outbox rows are added in the same MySQL
transaction as the booking. Delivery is attempted only after the transaction
commits, so a provider outage does not undo a successful booking. The unique
booking/channel key prevents duplicate outbox rows, and an atomic claim limits
each row to one automatic send attempt.

The migration `database/migrations/001_notification_outbox.sql` must be applied
to an existing database before notifications can be tracked. If the outbox
table is absent, booking creation is allowed to commit and the API reports
notification tracking as unavailable; apply the migration and check the
application logs.

Only confirmed bookings with an assigned charger are eligible for confirmation
messages. The separate queue-processing operation can leave a booking without
a charger assignment; in that existing workflow the notification is marked
`SKIPPED` rather than claiming it was sent. The greedy allocation route
dispatches after assigning the charger.

## Email (SMTP)

Set these environment variables in the host's secret/configuration settings:

```text
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_TIMEOUT_SECONDS=10
```

Use either implicit SSL (`SMTP_USE_SSL=true`) or STARTTLS
(`SMTP_USE_TLS=true`), not both. `SMTP_USERNAME` requires `SMTP_PASSWORD`.
Use an SMTP credential or provider app password rather than a personal mailbox
password. The email includes driver name, booking reference, station and address,
charger identifier, date, start/end time, and booking status.

## SMS (generic HTTP JSON)

The built-in adapter avoids a vendor SDK and uses Python's standard library.
Configure a provider endpoint that accepts a JSON `POST` with a bearer token:

```text
SMS_PROVIDER=http_json
SMS_API_URL=https://provider.example/api/messages
SMS_API_TOKEN=<secret>
SMS_FROM_NUMBER=<provider-approved sender>
SMS_TIMEOUT_SECONDS=10
```

The JSON body has `to`, `from`, and `message` fields. A successful provider
response may contain `message_id` or `id`; the adapter records that identifier.
Confirm the exact request, authentication, and response contract with the SMS
provider before using it. Do not expose the token in source code or logs.

## Status, failures, and operations

Each booking/channel has a status in `notification_outbox`:

- `PENDING`: committed and ready to be claimed.
- `PROCESSING`: one dispatcher claimed the message.
- `SENT`: the configured SMTP server or SMS endpoint accepted the request.
- `FAILED`: the provider/network request failed; the error is stored.
- `SKIPPED`: no provider/recipient/assigned charger is available.

Booking API responses include a `notifications` result. A successful booking
does not mean its notifications were delivered. Provider calls are not made
when the provider is unconfigured; the status is reported as `SKIPPED`.

The one-shot pending dispatcher can be run with:

```powershell
.\venv\Scripts\python.exe -m backend.services.notification_service
```

It processes only `PENDING` rows. The system intentionally does not automatically
retry `FAILED` or stale `PROCESSING` rows, because a provider may have accepted
a message before the connection failed and blind retry could send a duplicate.
Review the provider's delivery logs and the outbox row before deciding on any
manual retry. No automatic retry scheduler is configured.

Tests mock the provider calls; they verify request construction, post-commit
ordering, and duplicate prevention without sending real email or SMS.
