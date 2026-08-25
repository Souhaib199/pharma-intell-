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

## Backend Development

The API targets Python 3.12 or newer.

```bash
cd apps/api
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Run tests:

```bash
cd apps/api
pytest
```

Health endpoint:

```text
GET /api/v1/health
```

## Frontend Development

```bash
cd apps/web
npm install
npm run dev
npm run build
```

Set `VITE_API_BASE_URL` in `apps/web/.env` when the API is not running at `http://localhost:8000`.
