# Smtp Push Notification Service Provider

A provider-agnostic FastAPI service for asynchronous transactional communication. This consolidated edition combines the cleaner layered foundation from Phase 2 with the delivery features from the Web Push project.

## Included capabilities

- Provider registry and adapter contract (`smtp`, `webpush`); add providers without changing API or worker dispatch code.
- Integration CRUD, validation, connection tests, enable/disable, and secret-safe responses.
- Fernet encryption for provider credentials and browser push subscription material.
- Optional shared API-key middleware for service-to-service protection; required automatically when `APP_ENV=production`.
- Asynchronous delivery queue with priorities, scheduling, idempotency keys, attempt history, exponential retry delay, and manual/bulk retry.
- SMTP text and HTML email, single and bulk email queueing.
- Web Push VAPID key generation, subscription upsert/list/delete, user/device fan-out, and expired endpoint cleanup on 404/410.
- Job and message inspection APIs, pagination and filters.
- Health liveness/readiness endpoints, Alembic migration foundation, tests, and browser demo.

## Architecture

```text
app/
  api/v1/          # HTTP routers and request/response boundaries
  core/            # Settings, database engine and session lifecycle
  models/          # SQLAlchemy entities
  schemas/         # Pydantic request/response contracts
  providers/       # Provider interface, registry, SMTP and Web Push adapters
  services/        # Integration and message orchestration
  repositories/    # Reserved for persistence-specific query abstractions
  security/        # Encryption/decryption of credentials and subscriptions
  workers/         # Background queue consumer
  static/          # Web Push demo and service worker
migrations/        # Alembic schema versioning
```

The `Integration` entity is the canonical provider configuration model. Both channels use the same `Job` and `JobAttempt` lifecycle; channel-specific payloads live in `EmailMessage` and `PushMessage`. The older Phase 2 `ProviderInstance`/`Message`/`MessageAttempt` schema is intentionally not duplicated because it would create two competing sources of truth.

## Quick start

Python 3.11+ recommended.

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
```

Generate a Fernet key and place it in `.env` as `FERNET_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Do not rotate this key without a credential re-encryption plan: existing integrations and subscriptions will become unreadable.

For local development, the default SQLite database is created on application startup:

```bash
uvicorn app.main:app --reload
```

API documentation: http://127.0.0.1:8000/docs

For managed environments, configure `DATABASE_URL`, then run:

```bash
alembic upgrade head
```

Run the worker in a separate process, using the same environment and database:

```bash
python -m app.workers.worker
```

## Configure SMTP

`GET /api/v1/providers` lists provider fields. Create an integration:

```json
{
  "name": "primary-smtp",
  "provider_key": "smtp",
  "config": {
    "host": "smtp.example.com",
    "port": 587,
    "from_email": "notifications@example.com",
    "from_name": "Notifications",
    "username": "notifications@example.com",
    "use_tls": true,
    "use_ssl": false
  },
  "secrets": {"password": "YOUR_SMTP_PASSWORD"},
  "enabled": true
}
```

Send a message with `POST /api/v1/messages`:

```json
{
  "integration_id": 1,
  "recipient": "customer@example.com",
  "subject": "Order update",
  "body": "Your order has shipped.",
  "content_type": "text"
}
```

The endpoint returns `202 Accepted` and a `job_id`. Poll `GET /api/v1/jobs/{job_id}` for state and attempt history. Use `POST /api/v1/messages/bulk` for up to 500 recipients.

## Configure Web Push

1. Generate keys using `POST /api/v1/push/vapid-keypair`. Store the private key securely; it is returned only in that response.
2. Create a `webpush` integration with `vapid_public_key`, `vapid_subject` (`mailto:` or HTTPS URL), and secret `vapid_private_key`.
3. Register a browser subscription with `POST /api/v1/push/subscriptions`.
4. Queue a push using `POST /api/v1/push/messages`, selecting either `subscription_ids` or `user_ref` (exactly one).
5. Inspect delivery with `GET /api/v1/jobs/{job_id}`.

A minimal browser demo is available at `/static/push-demo.html` when static assets are present. Browser Push and service workers require HTTPS in deployment; localhost is treated as a secure context by modern browsers.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/providers` | Provider catalog and field metadata |
| POST/GET | `/api/v1/integrations` | Create/list integrations |
| GET/PATCH/DELETE | `/api/v1/integrations/{id}` | Retrieve/update/delete integration |
| POST | `/api/v1/integrations/{id}/test` | Test provider configuration |
| POST | `/api/v1/integrations/{id}/enable` | Enable integration |
| POST | `/api/v1/integrations/{id}/disable` | Disable integration |
| POST | `/api/v1/messages` | Queue email |
| POST | `/api/v1/messages/bulk` | Queue bulk email |
| GET | `/api/v1/messages` | List/filter email messages |
| GET | `/api/v1/jobs` | List/filter jobs |
| GET | `/api/v1/jobs/{id}` | Job and attempt history |
| POST | `/api/v1/jobs/{id}/retry` | Retry failed job |
| POST | `/api/v1/jobs/retry-bulk` | Bulk retry failed jobs |
| POST | `/api/v1/push/vapid-keypair` | Generate VAPID keys |
| GET | `/api/v1/push/integrations/{id}/public-key` | Get public VAPID key |
| POST/GET | `/api/v1/push/subscriptions` | Register/list subscriptions |
| DELETE | `/api/v1/push/subscriptions/{id}` | Unregister subscription |
| POST | `/api/v1/push/messages` | Queue Web Push delivery |
| GET | `/health/live` | Liveness probe |
| GET | `/health/ready` | Database readiness probe |

## Production hardening checklist

**Important: this archive is an application foundation, not a fully secured public deployment.** Before exposing it to an untrusted network:

- Configure a long random `API_KEY` and send it as the `X-API-Key` header. The included key is a shared service credential only; add user identity, role-based authorization, and tenant scoping for multi-user or public products.
- Add tenant scoping and enforce subscription ownership for user-facing push registration and send operations.
- Add rate limiting, request-size limits, CORS allowlists, TLS termination, and trusted-host configuration.
- Store `FERNET_KEY` in a secrets manager; back it up securely and plan key rotation.
- Restrict who can call VAPID key generation and integration test endpoints.
- Add structured/centralized logs, metrics, tracing, alerting, and dead-letter operational procedures.
- Run multiple workers only on databases supporting row-level locking/`SKIP LOCKED` (for example PostgreSQL or MySQL). SQLite is for development/testing, not concurrent production workers.
- Add stale `processing` job recovery/lease expiry before operating workers under crash/failover conditions.
- Configure retention and privacy policies for message bodies, recipients, delivery logs, and subscriptions.
- Use Alembic migrations for every production schema change; do not rely on `create_all()` in production.

## Tests and quality

```bash
pytest -q
ruff check .
```

The included tests are smoke tests and should be expanded with isolated database fixtures, provider mocks, worker retry tests, expired-subscription tests, idempotency tests, and API authorization tests before production use.

## Compatibility note

The two supplied projects used incompatible schemas (`provider_instances` versus `integrations`, and `messages/message_attempts` versus `jobs/job_attempts`). This merged project selects the latter job-based model because it supports both asynchronous email and push delivery, scheduling, retry history, and worker execution. Existing data from either database is not automatically migrated; create a reviewed data migration before reusing a production database.
