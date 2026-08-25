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

## Current Scope

The backend currently contains only application startup, health routing, configuration, database session foundation, SQLAlchemy metadata, and Alembic migration wiring.

No business modules are implemented yet.
