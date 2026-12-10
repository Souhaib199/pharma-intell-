#!/bin/sh
# Bring the API up from nothing: wait, migrate, lock down, seed, serve.
#
# Idempotent throughout, so `docker compose up` a second time changes
# nothing and starts just as fast.
set -eu

: "${ADMIN_DATABASE_URL:?ADMIN_DATABASE_URL is required (the owner connection, used for migrations)}"
: "${DATABASE_URL:?DATABASE_URL is required (the application connection, used to serve)}"
: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required (the password for the medixos_app role)}"

SEED="${SEED_DEMO:-0}"
TENANT_SLUG="${DEMO_TENANT_SLUG:-at-pharm}"

# psql speaks the plain URL; SQLAlchemy wants the driver in it. One source,
# two spellings.
ADMIN_PSQL_URL=$(printf '%s' "$ADMIN_DATABASE_URL" | sed -e 's#+asyncpg##' -e 's#+psycopg##')

echo "→ waiting for PostgreSQL"
until psql "$ADMIN_PSQL_URL" -c 'select 1' >/dev/null 2>&1; do
    sleep 1
done
echo "  up"

echo "→ applying migrations (as the owner)"
ALEMBIC_DATABASE_URL="$ADMIN_DATABASE_URL" DATABASE_URL="$ADMIN_DATABASE_URL" \
    python -m alembic upgrade head

# The application role is created after the tables exist, so the grants
# cover them. Re-running it re-applies the grants, which is what you want
# after a migration adds a table.
echo "→ creating the application role (NOSUPERUSER NOBYPASSRLS)"
psql "$ADMIN_PSQL_URL" -v ON_ERROR_STOP=1 \
    -v app_password="'${APP_DB_PASSWORD}'" \
    -f /srv/scripts/bootstrap_app_role.sql >/dev/null
echo "  medixos_app ready"

if [ "$SEED" = "1" ]; then
    echo "→ seeding demo data"
    # Nothing here overwrites: every step checks before it writes.
    python -I scripts/seed_demo.py --tenant-slug "$TENANT_SLUG" --ensure-tenant || {
        echo "  seeding failed; the application will still start" >&2
    }
fi

echo "→ serving on :8000"
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
