# Deployment Boundary

The supported deployment remains a React/Vite static frontend, FastAPI service, PostgreSQL system of record, and Redis/Valkey infrastructure. Backend code targets Python 3.12+ and frontend builds with Node 20. Render configuration keeps browser calls same-origin through `/api/*` rewrites; production cookies must use `Secure=true`, an approved SameSite policy, and no broad cookie domain.

Pin runtime major versions and review dependency lock/update behavior before release. Set production `APP_ENV=production`, `DATABASE_URL`, `REDIS_URL`, `AUTH_THROTTLE_KEY_SECRET`, and approved CORS/security settings externally. Keep API docs disabled unless their exposure is explicitly approved. Configure durable object storage before enabling production document workflows, and use an approved external log collector for stdout/stderr.

The API target is pinned by `apps/api/runtime.txt` and the frontend target by
`apps/web/.nvmrc` plus `package.json` engines. The API release operation should
run `alembic upgrade head` before starting the web process; do not use concurrent
API instances to race schema migrations. The optional communications worker is
deployed separately with the same `apps/api` root and environment using
`python -m app.workers.communications`; it is not enabled by the current
`render.yaml` automatically.

This repository does not publish images, hold deployment credentials, or claim managed backup/secret-scanning coverage. Those controls belong to the deployment provider and repository security settings.
