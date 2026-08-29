# ADR 0005: PostgreSQL Row-Level Security Assessment

## Status

Assessed and deferred until the tenant transaction context is ready.

## Decision

The application continues to enforce tenant scope through authenticated actor context and explicit service queries. PostgreSQL remains the system of record, but row-level security (RLS) is not enabled by this phase.

## Rationale

RLS is valuable defense in depth, but safe activation requires more than adding policies. The application must set a transaction-local tenant context for every database transaction, reset it reliably with pooled async connections, define policies for every tenant-owned table, and provide a controlled operator path. Partial policy coverage could create false confidence or break maintenance workflows.

## Activation requirements

- define a transaction-local tenant setting with no cross-request leakage;
- add policies and indexes for every tenant-owned table;
- define an audited, least-privilege operator bypass;
- test cross-tenant reads and writes against a real PostgreSQL instance;
- verify rollback, connection reuse, migrations, background jobs, and CLI behavior;
- keep service-layer tenant checks even after RLS is enabled.

Until these requirements are met, tenant isolation is a service and database-constraint responsibility, with RLS tracked as a reviewed follow-up rather than a partial implementation.
