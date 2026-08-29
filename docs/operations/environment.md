# Production Environment Checklist

Only variable names belong in tracked files. Values must come from the deployment
secret manager or environment.

## Required Core

- `APP_ENV=production`
- `APP_NAME`
- `APP_VERSION`
- `BUILD_VERSION`
- `DATABASE_URL`
- `REDIS_URL`
- `AUTH_THROTTLE_KEY_SECRET`
- `AUTH_THROTTLE_FAIL_CLOSED=true`
- `SESSION_COOKIE_SECURE=true`
- `CORS_ALLOWED_ORIGINS`
- `API_DOCS_ENABLED=false` unless explicitly approved

## Optional Email

- `EMAIL_PROVIDER=smtp`
- `EMAIL_FROM_ADDRESS`
- `EMAIL_FROM_NAME`
- `EMAIL_SMTP_HOST`
- `EMAIL_SMTP_PORT`
- `EMAIL_SMTP_USERNAME`
- `EMAIL_SMTP_PASSWORD`
- `EMAIL_SMTP_STARTTLS`
- `EMAIL_SMTP_TIMEOUT_SECONDS`
- `COMMUNICATION_PAYLOAD_ENCRYPTION_KEY`
- `COMMUNICATION_MAX_ATTEMPTS`
- `COMMUNICATION_RETRY_BASE_SECONDS`
- `COMMUNICATION_RETRY_MAX_SECONDS`
- `COMMUNICATION_PROCESSING_LEASE_SECONDS`
- `COMMUNICATION_WORKER_INTERVAL_SECONDS`
- `COMMUNICATION_WORKER_BATCH_SIZE`

SMTP is not required for API startup. If enabled, the encryption key is
required because deferred one-time links must remain protected at rest.

## Optional Storage

- `DOCUMENT_STORAGE_BACKEND=s3`
- `DOCUMENT_STORAGE_S3_BUCKET`
- `DOCUMENT_STORAGE_S3_ENDPOINT`
- `DOCUMENT_STORAGE_S3_REGION`
- `DOCUMENT_STORAGE_S3_ACCESS_KEY`
- `DOCUMENT_STORAGE_S3_SECRET_KEY`
- `DOCUMENT_STORAGE_MAX_BYTES`

S3, Cloudflare R2, and MinIO-compatible endpoints are supported by the same
adapter. Without these values, binary document workflows remain disabled.

## Development Only

- `DOCUMENT_STORAGE_BACKEND=local`
- `DOCUMENT_STORAGE_PATH`
- `EMAIL_PROVIDER=test`
- `APP_ENV=development`
- local host ports in `.env.example`

Local filesystem storage is rejected by selection logic in production and is not
a backup. The optional worker uses the same repository, environment, database,
and Redis configuration with command:

```bash
cd apps/api
python -m app.workers.communications
```

Run `--once` for a bounded operator or test batch. A Render worker remains an
optional deployment resource until SMTP is configured and its operational
ownership is approved; the API does not start it implicitly.
