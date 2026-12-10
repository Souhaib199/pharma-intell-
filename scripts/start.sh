#!/usr/bin/env bash
#
# Stand MedixOS up on a laptop, with no Docker.
#
#   ./scripts/start.sh
#
# Everything it does is safe to repeat: it creates the database only if it
# is absent, runs the migrations that have not run, and seeds only what is
# missing. Running it a second time changes nothing.
#
# It will not start PostgreSQL for you. Starting and stopping a database
# service is the machine owner's business, and a script that does it
# silently is a script that leaves one running after you think you stopped
# it. If PostgreSQL is not up, this prints the one command for your system
# and stops.

set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

PGHOST="${PGHOST:-127.0.0.1}"
PGPORT="${PGPORT:-5432}"
DB_OWNER="${DB_OWNER:-$(whoami)}"
DB_OWNER_PASSWORD="${DB_OWNER_PASSWORD:-}"
DB_NAME="${DB_NAME:-medixos}"
# The role the application connects as. Never the owner: a superuser
# connection bypasses every tenant-isolation policy while looking entirely
# healthy, and that is the one failure that does not announce itself.
APP_DB_PASSWORD="${APP_DB_PASSWORD:-medixos_app_pass}"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"

ADMIN_URL="postgresql+asyncpg://${DB_OWNER}:${DB_OWNER_PASSWORD}@${PGHOST}:${PGPORT}/${DB_NAME}"
APP_URL="postgresql+asyncpg://medixos_app:${APP_DB_PASSWORD}@${PGHOST}:${PGPORT}/${DB_NAME}"

say() { printf '\n\033[1m%s\033[0m\n' "$1"; }
note() { printf '  %s\n' "$1"; }
die() { printf '\n\033[1;31m%s\033[0m\n' "$1" >&2; shift; for l in "$@"; do printf '  %s\n' "$l" >&2; done; exit 1; }

brew_hint() {
  if [ "$(uname -s)" = "Darwin" ]; then printf '%s' "brew install $1"; else printf '%s' "your package manager's $1"; fi
}

# ---------------------------------------------------------------- what is here

say "Checking what this machine has"

PYTHON=""
for candidate in python3.13 python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)'; then
      PYTHON="$candidate"; break
    fi
  fi
done
[ -n "$PYTHON" ] || die "Python 3.12 or newer is not here." "$(brew_hint 'python@3.12')"
note "python      $($PYTHON --version)"

command -v node >/dev/null 2>&1 || die "Node is not here." "$(brew_hint 'node')"
NODE_MAJOR="$(node --version | sed 's/^v\([0-9]*\).*/\1/')"
[ "$NODE_MAJOR" -ge 20 ] || die "Node 20 or newer is needed; this is $(node --version)." "$(brew_hint 'node')"
note "node        $(node --version)"

command -v psql >/dev/null 2>&1 || die "The psql client is not here." "$(brew_hint 'postgresql@16')"
note "psql        $(psql --version | awk '{print $3}')"

export PGPASSWORD="$DB_OWNER_PASSWORD"
if ! psql -h "$PGHOST" -p "$PGPORT" -U "$DB_OWNER" -d postgres -c 'select 1' >/dev/null 2>&1; then
  if [ "$(uname -s)" = "Darwin" ]; then
    die "PostgreSQL is not answering on ${PGHOST}:${PGPORT} as ${DB_OWNER}." \
      "Start it:        brew services start postgresql@16" \
      "Another port?    PGPORT=5433 ./scripts/start.sh" \
      "Another user?    DB_OWNER=postgres DB_OWNER_PASSWORD=... ./scripts/start.sh"
  fi
  die "PostgreSQL is not answering on ${PGHOST}:${PGPORT} as ${DB_OWNER}." \
    "Start your postgresql service, then run this again."
fi
note "postgres    answering on ${PGHOST}:${PGPORT} as ${DB_OWNER}"

# ------------------------------------------------------------------- the database

say "Database"

if psql -h "$PGHOST" -p "$PGPORT" -U "$DB_OWNER" -d postgres -Atc \
     "select 1 from pg_database where datname = '${DB_NAME}'" | grep -q 1; then
  note "${DB_NAME} is already there"
else
  createdb -h "$PGHOST" -p "$PGPORT" -U "$DB_OWNER" "$DB_NAME"
  note "created ${DB_NAME}"
fi

# --------------------------------------------------------------------- the api

say "Backend"

cd "$ROOT/apps/api"
if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
  note "created apps/api/.venv"
fi
VENV_PY="$ROOT/apps/api/.venv/bin/python"
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet -e '.[dev]'
note "python packages installed"

# Migrations run as the owner; serving does not.
DATABASE_URL="$ADMIN_URL" "$VENV_PY" -m alembic upgrade head >/dev/null
note "migrations at head"

psql -q -h "$PGHOST" -p "$PGPORT" -U "$DB_OWNER" -d "$DB_NAME" \
  -v app_password="'${APP_DB_PASSWORD}'" -f scripts/bootstrap_app_role.sql >/dev/null
note "role medixos_app ready (NOSUPERUSER, NOBYPASSRLS)"

DATABASE_URL="$APP_URL" "$VENV_PY" scripts/seed_demo.py --ensure-tenant 2>/dev/null \
  | sed 's/^/  /' || true

# --------------------------------------------------------------------- the web

say "Frontend"

cd "$ROOT/apps/web"
if [ ! -d node_modules ]; then
  npm install --silent
  note "npm packages installed"
else
  note "npm packages already installed"
fi

# ------------------------------------------------------------------- run them

say "Starting"

mkdir -p "$ROOT/.run"
cd "$ROOT/apps/api"
DATABASE_URL="$APP_URL" "$ROOT/apps/api/.venv/bin/uvicorn" app.main:app \
  --host 127.0.0.1 --port "$API_PORT" --log-level warning \
  > "$ROOT/.run/api.log" 2>&1 &
echo $! > "$ROOT/.run/api.pid"

cd "$ROOT/apps/web"
# Point the dev proxy at the API this script just started. Without this it
# falls back to port 8000, and on a machine where something else answers
# there the screens quietly read somebody else's data — which is exactly
# what happened the first time this script was run on a second port.
VITE_API_PROXY="http://127.0.0.1:${API_PORT}" \
  npm run dev -- --port "$WEB_PORT" > "$ROOT/.run/web.log" 2>&1 &
echo $! > "$ROOT/.run/web.pid"

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/api/v1/health" >/dev/null 2>&1; then break; fi
  sleep 1
done

if ! curl -fsS "http://127.0.0.1:${API_PORT}/api/v1/health" >/dev/null 2>&1; then
  die "The API did not come up." "Look at .run/api.log"
fi
note "api  http://127.0.0.1:${API_PORT}"
note "web  http://localhost:${WEB_PORT}"

cat <<BANNER

  MedixOS is up:  http://localhost:${WEB_PORT}

    depot      admin@atpharm.dz      Demo!Passw0rd2026
    pharmacy   pharmacie@elnour.dz   Demo!Passw0rd2026
               pharmacie@ibnsina.dz  Demo!Passw0rd2026
               pharmacie@essalam.dz  Demo!Passw0rd2026

  These are throwaway logins for a laptop. They are not production
  credentials and the identifiers on the invoices are deliberately fake.

  Stop it with:   ./scripts/stop.sh
  Logs:           .run/api.log  .run/web.log

BANNER
