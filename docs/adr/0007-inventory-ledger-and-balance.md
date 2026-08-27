# ADR 0007: Inventory Ledger and Balance Projection

## Status

Accepted

## Decision

Inventory is implemented as a tenant-scoped module in the modular monolith. The PostgreSQL `stock_movements` table is the immutable, append-only source of operational stock history. `inventory_balances` is a read-optimized projection keyed by tenant, location, product, and batch.

Receipts, adjustments, and transfers update the balance projection and append ledger rows in one application transaction. Positive balance changes use PostgreSQL upserts; decrements use an atomic non-negative predicate. Transfers lock both balance rows in deterministic location order and append paired `transfer_out` and `transfer_in` movements.

Stock quantities are non-negative integer units for this foundation. Reorder thresholds, unit conversions, reservation policy, and automatic allocation are deferred until ordering requirements are defined.

Batch expiry is stored as a calendar date and expiry status is derived at read time. Inventory reads sort by expiry date, leaving the system FEFO-ready without silently allocating stock or storing a redundant expiry flag.

Warehouse, location, batch, balance, and movement records are tenant-scoped and use composite tenant integrity constraints. Warehouse and location lifecycle changes are non-destructive state changes. Stock movement updates and deletes are rejected by both the application boundary and a PostgreSQL trigger.

## Consequences

- Operational reads are fast while the ledger remains available for reconciliation.
- A failed transaction leaves neither an accepted movement nor a changed balance.
- Future order allocation can consume the same balance/ledger service with explicit FEFO rules.
- Reconciliation and historical reporting can be added without treating the balance projection as authoritative.
