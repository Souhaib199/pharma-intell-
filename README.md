# MedixOS

MedixOS is an early-stage pharmaceutical distribution platform for Algeria, designed with room to expand across Africa.

## Stack

- Backend: FastAPI
- Frontend: React + Vite
- Database: PostgreSQL
- Cache: Redis

## Monorepo Layout

```text
apps/
  api/
  web/
packages/
  shared/
infrastructure/
docs/
  architecture/
  adr/
.github/
  workflows/
```

## Architecture Principle

AI providers must remain replaceable. Business logic should depend on an internal AI gateway, not directly on OpenAI, Gemini, Anthropic, or local model runtimes.

Architecture docs and ADRs live in `docs/architecture/` and `docs/adr/`.

The public MedixOS website is available at `/` with workspace access at `/login`. The current product map and policy audit are documented in `docs/MEDIXOS_PLATFORM_RECON_REPORT.md` and `docs/MEDIXOS_LEGACY_POLICY_GAP_ANALYSIS.md`.

## Development Status

Early product foundation. The authenticated Administration Console, pharmacy/customer network, product catalog, warehouse inventory, ordering, fulfillment, delivery planning, vehicle foundation, core finance workflows, and a separate pharmacy customer portal with private inventory management are available. Supplier purchasing and AI remain future phases.

## Running it

One command, from a clone of this repository, with Docker Desktop open:

```sh
docker compose up --build
```

Then open **http://localhost:8080**.

The first run takes a few minutes: it builds the two images, applies the
migrations, creates the restricted application role and fills a demo depot
with nine lots, a pharmacy and five open actions. A second run changes
nothing and starts in seconds.

### Signing in

Two separate doors, because staff and pharmacies are different realms and
not different roles. The links between them are on each login page.

| Who | Where | Email | Password |
|---|---|---|---|
| Depot staff | http://localhost:8080/login | `admin@atpharm.dz` | `Demo!Passw0rd2026` |
| A pharmacy | http://localhost:8080/portal/login | `pharmacie@elnour.dz` | `Demo!Passw0rd2026` |

Demo passwords, for a laptop. Change them before this is reachable from
anywhere else.

### What to try first

The three gates are the thing worth seeing, and they are easiest to follow
in this order:

1. **Receiving** shows nine lots. Three are released, the rest are not.
2. **Quality control** — open *Doliprane 1000 mg*. Above the release button
   it says 320 units stay held in `QUAR-01`, because releasing a lot that
   is standing in the quarantine bay frees nothing. Signing it would not
   put a single box on sale, and the screen says so before you sign.
3. **Warehouse** shows what is waiting to be put away, and which locations
   each lot may go to. The cold room is not offered for an ambient line,
   and the open shelf is not offered for the diazepam.
4. **Management** shows the whole of it as one number: 960 of 2 236 units
   can actually be sold.
5. **The pharmacy portal**, in a second browser or a private window, shows
   that same 960 — three products in stock, with an add button, and the
   rest marked out of stock with no way to order them.

### Stopping, and starting over

```sh
docker compose down            # stop, keep the data
docker compose down -v         # stop and wipe the database
```

### Turning the demo data off

Set `SEED_DEMO=0` in a `.env` file beside `docker-compose.yml` and the
instance comes up empty, with only the tenant and its administrator.

### Before this leaves the laptop

- Change both demo passwords, and `APP_DB_PASSWORD` and `POSTGRES_PASSWORD`.
- Set `SESSION_COOKIE_SECURE=true`. The session cookie must not travel
  over plain HTTP.
- Keep the application connecting as `medixos_app`. It is
  `NOSUPERUSER NOBYPASSRLS` on purpose: a superuser connection ignores
  every tenant-isolation policy in the database while the product carries
  on looking perfectly healthy. `tests/test_rls.py` fails loudly if a
  deployment gets this wrong.

## Local Development

Prerequisites: Python 3.12+, Node.js 20+, npm, Docker, and Docker Compose.

Environment setup:

```bash
cp .env.example .env
cp apps/web/.env.example apps/web/.env
```

Backend setup:

```bash
cd apps/api
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Frontend setup:

```bash
cd apps/web
npm install
```

Frontend tests and the authenticated app shell are run with `npm test` and `npm run build`.
The Vite API base URL is configured with `VITE_API_BASE_URL` in `apps/web/.env`.

Run from the repository root:

```bash
make infra-up
make api
make web
```

Use separate terminals for `make api` and `make web`.

Validation:

```bash
make lint
make format-check
make test
make check
```

Operational maintenance uses the operator-only commands `cleanup-sessions`, `cleanup-tokens`, and `cleanup-communications`; backup/restore, environment, deployment, and migration procedures are documented under `docs/operations/`. The optional communications worker runs with `python -m app.workers.communications` from `apps/api`.

Use `make format` to apply backend Ruff formatting explicitly; `make check` does not mutate source files.

Continuous integration runs backend tests, Python compile checks, frontend production build, Docker Compose configuration validation, and basic repository hygiene checks on pushes and pull requests to `main`. Secret scanning should still be enforced through GitHub security features; CI only blocks obvious tracked env/key files.

Portal onboarding supports one-time manual invitation links by default. In production, keep `VITE_API_BASE_URL` empty and apply the versioned `render.yaml` rewrite so `/api/*` reaches the API service while browser authentication remains same-origin. Email delivery is an optional provider-neutral extension.

Local URLs:

- API: `http://localhost:18001`
- API docs: `http://localhost:18001/docs`
- Health: `http://localhost:18001/api/v1/health`
- Frontend: `http://localhost:5174`
- PostgreSQL: `localhost:55433`
- Redis: `localhost:6380`

Configuration:

- Root `.env` configures Docker Compose and backend runtime values.
- `apps/web/.env` configures Vite variables such as `VITE_API_BASE_URL`.
- Cookie-based authentication uses the API session and CSRF cookies; production HTTPS must enable `SESSION_COOKIE_SECURE=true`.
- Login abuse protection uses Redis-backed, privacy-safe throttling. Production must configure `AUTH_THROTTLE_KEY_SECRET`; security-sensitive throttling fails closed during Redis outages while optional cache-style features may degrade.
- Administrative bootstrap is operator-only: from the repository root, use `PYTHONPATH=apps/api python -m app.cli create-tenant-admin` with an interactive password prompt. There is no public registration or default administrator credential.
- Docker Compose uses the `pharma-intelligence` project namespace for isolated local containers, networks, and volumes.
- Quality control is available at `/app/quality`; newly received lots remain quarantined until an authorized release decision.
- Management intelligence is available at `/app/intelligence` and is the authenticated workspace home; notifications are available at `/app/notifications`.
- Customer segment feature access and controlled medicine returns are now foundational; see `docs/architecture/backend-architecture.md` and ADR 0005 for the boundaries.
- Pharmacy management is available under `/portal/manage`; it uses separate pharmacy-owned stock records and server-side entitlements. See the backend architecture document for ownership and privacy rules.
- The professional workspace is available under `/professional`; medical-practice clinical records and equipment procurement are isolated from `/app` and `/portal`. See `docs/architecture/backend-architecture.md` for the clinical privacy and role boundaries.
- Hospital and clinic institutional workspaces are available under `/institution`; access uses separate facility capabilities and explicit care scope while reusing the professional clinical record boundary.
- The consumer virtual pharmacy and rare-medicine marketplace is available under `/market`; pharmacy participation is opt-in and managed from `/portal/marketplace`, with internal oversight at `/app/admin/marketplace`.
- Pharmacy-private retail POS is available under `/portal/pos` for authorized pharmacy users; sales, closing, reports, and receipts remain separate from distributor wholesale finance.
- Pharmacy retail intelligence, quarantine-first returns, and controlled physical counts are available under `/portal/manage/intelligence`, `/portal/manage/returns`, and `/portal/manage/counts` for authorized pharmacy users.
- Institutional commercial operations cover scoped orders, receipts, returns, credit notes, and owner-controlled account/pricing administration; see `docs/adr/0013-institutional-commercial-hardening.md`.
- Intelligence metrics are read-only, tenant-scoped, date-bounded, and use explicit operational semantics rather than inferred revenue or forecasts.
- Production browser API calls use the deployed frontend's same-origin `/api` path; local development keeps `VITE_API_BASE_URL` configurable.
- Never commit real `.env` files or production secrets.
