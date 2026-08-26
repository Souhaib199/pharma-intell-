# Pharma Intelligence

Pharma Intelligence is an early-stage pharmaceutical distribution platform for Algeria, designed with room to expand across Africa.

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

## Development Status

Early foundation. No application modules or business features have been implemented yet.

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

Use `make format` to apply backend Ruff formatting explicitly; `make check` does not mutate source files.

Continuous integration runs backend tests, Python compile checks, frontend production build, Docker Compose configuration validation, and basic repository hygiene checks on pushes and pull requests to `main`. Secret scanning should still be enforced through GitHub security features; CI only blocks obvious tracked env/key files.

Local URLs:

- API: `http://localhost:18001`
- API docs: `http://localhost:18001/docs`
- Health: `http://localhost:18001/api/v1/health`
- Frontend: `http://localhost:5174`
- PostgreSQL: `localhost:5433`
- Redis: `localhost:6380`

Configuration:

- Root `.env` configures Docker Compose and backend runtime values.
- `apps/web/.env` configures Vite variables such as `VITE_API_BASE_URL`.
- Cookie-based authentication uses the API session and CSRF cookies; production HTTPS must enable `SESSION_COOKIE_SECURE=true`.
- Docker Compose uses the `pharma-intelligence` project namespace for isolated local containers, networks, and volumes.
- Never commit real `.env` files or production secrets.
