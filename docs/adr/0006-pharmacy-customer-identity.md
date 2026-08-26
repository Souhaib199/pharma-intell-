# ADR 0006: Pharmacy Customer Identity and Lifecycle

## Status

Accepted

## Context

The first pharmaceutical business domain needs a stable operational identity for professional customers while remaining tenant-safe and adaptable across countries. A generated display name or database sequence would not provide a reliable reference for imports, ordering, delivery, or support workflows.

## Decision

Each tenant supplies a customer code when creating a pharmacy. The code is normalized to uppercase, unique within the tenant, and immutable after creation. The pharmacy is a tenant-owned business record with configurable country, region, locality, contact, and address fields.

Pharmacy lifecycle is represented by `active`, `inactive`, or `suspended`. The API does not delete pharmacies; lifecycle changes are audited and preserve the record for future operational history.

## Consequences

Customer codes are explicit and portable across future integrations, but operators must establish a local numbering convention. The database enforces tenant-scoped uniqueness and the service layer repeats tenant checks. Personal data, ordering, credit, and other pharmaceutical workflows remain separate domain decisions.
