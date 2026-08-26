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
- Authentication establishes identity; authorization decides what that identity may do. The application uses a transport-agnostic `CurrentActor` context containing only user ID, tenant ID, active state, and resolved permissions.
- `get_current_actor` is an authentication adapter boundary. Protected routes use `require_authenticated_actor` and `require_permission(...)`; the default provider denies access until a real authentication mechanism is configured.
- Authorization is deny-by-default: missing actor or tenant context returns 401, while inactive actors and missing permissions return 403 with generic messages.
- Permission dependencies accept only codes from the stable RBAC permission registry and evaluate the already-resolved actor context; they must not perform a database or network lookup for each permission check.
- Tenant context must come from trusted authenticated identity, never from `X-Tenant-ID`, query parameters, request bodies, or frontend selection alone. The backend must validate any future organization selection.
- Sensitive service functions must still receive explicit tenant context and enforce tenant scope; route dependencies are not a substitute for service-layer safety.
- API responses include lightweight security headers by default: content type sniffing protection, frame denial, no-referrer policy, and a restrictive permissions policy.
- HSTS is disabled for localhost HTTP development and must only be enabled when HTTPS is enforced by the deployment or reverse proxy.
- Content Security Policy is configurable but unset by default because API docs can require different browser resource policies than JSON endpoints.
- `/docs`, `/redoc`, and `/openapi.json` remain enabled in development and must be disabled through configuration where production exposure is not approved.
- Trusted host validation is deferred until deployment hostnames are known; production must not rely on wildcard host defaults.

## Logging

- Logs go to stdout/stderr so deployment environments can collect them.
- Request logs include only privacy-safe fields: request ID, method, normalized path or route, status, duration, and service name.
- Request bodies, response bodies, authorization headers, cookies, tokens, query-string values, personal data, health data, pharmacy/customer data, and financial data must not be logged by default.
- Logging is a data-processing surface; every new logged field requires explicit privacy and security review.
- Raw server access logs that include full URLs or headers should stay disabled unless they pass privacy review.
- Future production log aggregation can be added outside the application process without changing domain code.

## Package Responsibilities

- `domains/` contains domain-specific business modules.
- `models/` contains persistence models where a central model package is appropriate.
- `schemas/` contains API, input, and output data contracts.
- `services/` contains application orchestration and use cases.

Domain modules may later own their own models, schemas, and services if that structure becomes cleaner for a specific business area.

## Tenancy

- Tenant/company is the primary organizational ownership boundary.
- Future tenant-owned domain records must include explicit tenant ownership unless an ADR documents why they are global/reference data.
- Tenant filtering must eventually be enforced centrally once identity and authorization context exist.
- Tenant isolation is not complete yet; authentication, authorization, and central query scoping are future phases.
- Tenant is not the same concept as pharmacy/customer.

## User Identity

- Users are tenant-owned personal-data records representing individual platform accounts.
- Email is the initial account identity and is stored with a globally unique normalized email to avoid ambiguous login/account-recovery semantics.
- Future access across multiple organizations should be modeled deliberately, for example through tenant membership, rather than duplicate email identities.
- Authentication is deliberately separate from account identity; password hashes, sessions, tokens, MFA secrets, roles, and permissions are not part of the user foundation.
- Tenant-owned user retrieval must require tenant context unless a documented account-recovery flow explicitly needs global email lookup.
- User email and personal names must not be logged unnecessarily.
- Destructive deletion is deferred until retention, audit, export, and erasure policies are defined.

## RBAC

- Authorization is deny-by-default: users have no permission unless granted through active role membership.
- Roles are tenant-owned records; permissions are global application capability definitions with stable machine-readable codes.
- Tenants must not invent arbitrary executable permission policies.
- User-role assignments must preserve tenant integrity through database constraints where practical and service-layer validation.
- Inactive users and inactive roles do not contribute effective permissions.
- Frontend code must not be trusted as the authorization source; future backend authorization middleware must enforce permissions server-side.
- RBAC data is security-sensitive and should not be logged as full permission sets or with user email during normal authorization checks.

## Current Scope

The backend currently contains application startup, health routing, configuration, database session foundation, SQLAlchemy metadata, Alembic migration wiring, and tenant/user/RBAC domain foundations.

No public business CRUD APIs are implemented yet.
