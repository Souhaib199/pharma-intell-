# Backend Architecture

Pharma Intelligence starts as a modular monolith. Modules should be separated by clear package boundaries inside the API application before any move toward distributed services.

## Dependency Direction

```text
API / Routes
    ↓
Application / Services
    ↓
Domain
    ↓
Infrastructure
```

Dependencies should flow downward. Lower layers must not import higher layers.

## Rules

- Routes stay thin: parse requests, call services, and return responses.
- Business logic must not live in FastAPI route handlers.
- Domain logic must not import FastAPI, request objects, response objects, or HTTP concerns.
- Database access must be isolated from HTTP concerns.
- Models, schemas, and services must have clear responsibilities.
- Infrastructure dependencies such as databases, caches, AI providers, and external APIs should remain replaceable behind controlled interfaces.
- Avoid circular dependencies.
- Avoid premature microservices; split services only when operational scale or domain isolation justifies it.

## API Conventions

- Every response should include an `X-Request-ID` header.
- Valid incoming `X-Request-ID` values should be propagated; otherwise the API generates a new request ID.
- Successful REST responses remain resource-oriented and are not wrapped in a mandatory envelope.
- Error responses use the standard `{"error": {"code", "message", "request_id"}}` shape.
- Internal exceptions must not leak stack traces, SQL errors, sensitive values, or implementation details to clients.

## Package Responsibilities

- `domains/` contains domain-specific business modules.
- `models/` contains persistence models where a central model package is appropriate.
- `schemas/` contains API, input, and output data contracts.
- `services/` contains application orchestration and use cases.

Domain modules may later own their own models, schemas, and services if that structure becomes cleaner for a specific business area.

## Current Scope

The backend currently contains only application startup, health routing, configuration, database session foundation, SQLAlchemy metadata, and Alembic migration wiring.

No business modules are implemented yet.
