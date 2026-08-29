# ADR 0005: PostgreSQL Row-Level Security Assessment

## Status

Assessed and deferred until the tenant transaction context is ready.

## Decision

The application continues to enforce tenant scope through authenticated actor context and explicit service queries. PostgreSQL remains the system of record, but row-level security (RLS) is not enabled by this phase.

## Rationale

RLS is valuable defense in depth, but safe activation requires more than adding policies. The application must set a transaction-local tenant context for every database transaction, reset it reliably with pooled async connections, define policies for every tenant-owned table, and provide a controlled operator path. Partial policy coverage could create false confidence or break maintenance workflows.

## Activation requirements

- **Phase A, pilot:** select a high-risk table family such as clinical patient data,
  define a transaction-local tenant setting, and test cross-tenant reads/writes
  against real PostgreSQL with pooled connection reuse.
- **Phase B, session context:** set and reset tenant context for every request,
  migration, worker, and CLI transaction; add an audited least-privilege operator
  bypass and prove rollback cannot leak context.
- **Phase C, rollout:** cover clinical, consumer marketplace, finance, and private
  pharmacy inventory tables, then expand to all tenant-owned tables with migration
  checks, performance review, and regression tests.
- Every phase must verify policies, indexes, background jobs, migrations, and CLI
  behavior. Service-layer tenant checks remain mandatory after RLS is enabled.

Until these requirements are met, tenant isolation is a service and database-constraint responsibility, with RLS tracked as a reviewed follow-up rather than a partial implementation.
