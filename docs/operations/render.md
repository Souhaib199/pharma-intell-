# Deploying on Render

The web site is already a Blueprint in `render.yaml`. The API service
(`pharma-intelligence-api`) was created by hand in Render and stays that way:
adding it to the Blueprint could create a second, duplicate service on the
next sync, and its address is what the web site's `/api/*` rewrite points at.

On start the API runs `python -m scripts.serve`, which:

1. waits for the database,
2. runs the migrations as the database owner,
3. creates or updates the `medixos_app` role,
4. refuses to start unless the application connects as `medixos_app`
   without SUPERUSER or BYPASSRLS,
5. optionally creates the first company and administrator,
6. serves on `$PORT`.

## Before you start

The new migrations start from a fresh baseline, so they need an empty
database. An older Render database with the previous migration history will
not take them. Create a new one; delete the old one only once the new
deployment works and nothing in it is needed.

## Steps

1. **Database.** New > PostgreSQL. Pick the region the API runs in. Once it
   is ready, copy its **Internal Database URL**.
2. **Redis.** New > Key Value, same region. Copy its **internal URL**.
3. **API settings.** Open `pharma-intelligence-api` > Settings.
   - Root Directory: `apps/api`
   - If the runtime is **Docker**: Dockerfile path `./Dockerfile`. Nothing
     else to set; the image starts `scripts/entrypoint.sh`.
   - If the runtime is **Python**: Build Command `pip install .`,
     Start Command `python -m scripts.serve`, and add the environment
     variable `PYTHON_VERSION=3.12`.
   - Health Check Path: `/api/v1/health`
4. **Environment.** Set the variables in the table below. Delete any old
   `DATABASE_URL`: left pointing at the owner, the API refuses to start.
5. **Deploy.** Manual Deploy > Deploy latest commit. When it is live, open
   `https://<api address>/api/v1/health`; it should say ok.
6. **Sign in** on the web site with the administrator email and password you
   set. Then delete `BOOTSTRAP_ADMIN_PASSWORD` from the environment.

## Environment variables

| Variable | Value | Where it comes from |
| --- | --- | --- |
| `ADMIN_DATABASE_URL` | Internal Database URL from step 1 | Render (secret) |
| `APP_DB_PASSWORD` | a long random string | you generate it (secret) |
| `REDIS_URL` | internal Key Value URL from step 2 | Render (secret) |
| `AUTH_THROTTLE_KEY_SECRET` | a long random string | you generate it (secret) |
| `APP_ENV` | `production` | fixed |
| `SESSION_COOKIE_SECURE` | `true` | fixed |
| `AUTH_THROTTLE_FAIL_CLOSED` | `true` | fixed |
| `API_DOCS_ENABLED` | `false` | fixed |
| `CORS_ALLOWED_ORIGINS` | the web site's address, e.g. `https://<web address>` | Render shows it on the web site |

A long random string can come from `python -c "import secrets; print(secrets.token_urlsafe(48))"`
or any password manager. Use a different one for each variable.

### First company and administrator (once)

A host without a shell cannot run `app.cli`, so the start-up can create
the first company and its administrator. Set all seven or none. Every value
is yours to type; nothing is filled in for you.

| Variable | Value |
| --- | --- |
| `BOOTSTRAP_TENANT_SLUG` | short id, lowercase, e.g. your company's short name |
| `BOOTSTRAP_LEGAL_NAME` | the company's legal name |
| `BOOTSTRAP_DISPLAY_NAME` | the name shown in the app |
| `BOOTSTRAP_ADMIN_EMAIL` | your sign-in email |
| `BOOTSTRAP_ADMIN_FIRST_NAME` | your first name |
| `BOOTSTRAP_ADMIN_LAST_NAME` | your last name |
| `BOOTSTRAP_ADMIN_PASSWORD` | your password (secret; delete after signing in) |

If the company already exists, start-up skips this step, so leaving the other
six set does no harm.

`SEED_DEMO=1` loads the demo depot instead, with obviously fake data. Leave it
off on anything real.

## Known limits

- **Scanned licences and quality certificates** need S3-compatible storage in
  production (`DOCUMENT_STORAGE_BACKEND=s3` and the `DOCUMENT_STORAGE_S3_*`
  variables in `environment.md`). Without it, uploads answer
  `storage_unavailable`; everything else works.
- **Sign-in throttling** counts attempts by `request.client.host`. Behind
  Render's proxy that may be the proxy's address, so one person's failed
  attempts could slow sign-in for others. Not changed here.
- **Role creation.** Start-up creates `medixos_app` as the database owner.
  If Render's owner may not create roles, the deploy log will say
  `permission denied to create role`.
