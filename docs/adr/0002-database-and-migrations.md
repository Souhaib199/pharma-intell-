# ADR 0002: Database And Migrations

## Status

Accepted

## Context

The platform will manage operational pharmaceutical distribution data. The database must support auditability, future multi-tenant design, and migration-safe evolution.

## Decision

PostgreSQL is the system of record. The backend uses SQLAlchemy 2.x for database access and Alembic for schema migrations.

## Rules

- Every schema change requires an Alembic migration.
- Production schema must not be edited manually.
- Migrations must be reviewable and reversible where practical.
- Destructive migrations require explicit review before being applied.
- No fake or placeholder business tables should be created before their domain is designed.
- IDs should be opaque and suitable for distributed or future multi-region operation. Tenant-scoped integer IDs must not be exposed as public identifiers.
- Timestamps should be timezone-aware.
- Money must not use floating-point types.
- Business records should support auditability.
- Database access must stay separate from HTTP concerns.

## Consequences

The first domain models must include migration files and follow these rules from the start. No domain models are introduced by this ADR.
