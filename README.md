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

## Development Status

Early foundation. No application modules or business features have been implemented yet.
