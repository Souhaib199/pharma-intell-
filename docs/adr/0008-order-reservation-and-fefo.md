# ADR 0008: Orders, Reservations, and FEFO Allocation

## Status

Accepted

## Decision

Sales orders are tenant-owned commercial records. A four-state lifecycle is used: `draft`, `submitted`, `confirmed`, and `cancelled`. Allocation is a separate status because a commercial confirmation and a warehouse reservation are different operational facts.

Product prices are tenant-owned, effective-dated PostgreSQL `NUMERIC` values. Orders copy the authoritative server-side unit price and calculated line subtotal onto each order line. Historical orders never recalculate from the current product price. The tenant's configured ISO currency is the default order currency.

Physical stock remains in `inventory_balances`. Orders never mutate that table and reservation creation never writes stock movements. `inventory_reservations` records active commercial commitments by order line, batch, and location. Available stock is `on_hand - active_reservations` for eligible, non-expired, active batches.

Allocation locks eligible balance rows before reading active reservations, orders candidates by expiry date, then received date, created timestamp, and UUID, and creates one reservation row per batch/location allocation. The entire order allocation is atomic: insufficient stock rolls back all reservations and returns a controlled conflict. Cancellation releases active reservations in the same transaction.

Order numbers use a tenant/year counter row with PostgreSQL upsert and `RETURNING`, producing values such as `ORD-2026-000001` without `MAX(...) + 1` races. Counters are transactional and may reuse a number after a rolled-back draft creation.

## Consequences

- Confirmed orders can reduce available stock without changing physical on-hand stock.
- Fulfillment can later convert reservations into real inventory movements with explicit dispatch rules.
- FEFO allocation is deterministic and concurrency-safe within PostgreSQL row locking.
- Partial allocation and backorders are intentionally deferred.
- Pricing, invoicing, tax, payment, delivery, and shipment concerns remain separate modules.
