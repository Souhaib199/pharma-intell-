# ADR 0001: Monorepo Architecture

## Status

Accepted

## Context

Pharma Intelligence needs a backend, frontend, shared contracts, infrastructure configuration, and architecture documentation. Early development benefits from one repository because cross-layer changes are expected while the product shape is still forming.

## Decision

Use a monorepo with this structure:

```text
apps/api
apps/web
packages/shared
infrastructure
docs
```

The platform starts as a modular monolith. Microservices should be introduced only when scaling, deployment, or domain isolation creates a real need.

## Rules

- `apps/api` owns backend application code and backend business rules.
- `apps/web` owns frontend application code.
- `packages/shared` is for narrow shared contracts or generated types. It must not become a dumping ground for unrelated utilities or business logic.
- `infrastructure` is for local and deployment infrastructure assets.
- `docs` records architecture decisions and project guidance.
- Backend domain behavior belongs in the backend, not in shared frontend packages.

## Consequences

This keeps early development simple while preserving clear ownership boundaries. Later extraction remains possible if a module earns independent deployment.
