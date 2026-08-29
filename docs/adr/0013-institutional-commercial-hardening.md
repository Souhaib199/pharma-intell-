# ADR 0013: Institutional Commercial Hardening

Status: Accepted

## Context

Institutional customers need a controlled commercial lifecycle for hospital, clinic, and medical-practice orders. The distributor also needs owner-authorized controls for accounts, pricing, credit, returns, discrepancies, and operational visibility without exposing clinical records.

## Decision

- Extend the existing institutional commercial service and Returns domain instead of introducing a second order or return engine.
- Scope every institutional read and mutation by tenant and customer workspace. Internal commercial administration is a separate route boundary protected by global RBAC permissions.
- Permit medicine returns only from delivered lines and enforce the remaining delivered quantity while holding the order row. Require idempotency keys for institutional return requests and receipts.
- Decrement institutional usable stock when a return is requested. Receive returned stock into distributor return quarantine with `sellable_quantity = 0`; only quality-approved restock creates new sellable stock movements. Equipment returns remain a separate future workflow.
- Represent commercial adjustments as immutable credit notes with `DRAFT`, `ISSUED`, and `VOID` states. Issued notes reduce exposure server-side but never mutate invoice or payment history. A credit note is not a cash refund.
- Record stable commercial audit events with request correlation and safe target identifiers only. Use deduplicated customer-safe notifications and permission-gated internal notifications; notifications never grant access.
- Provide owner and institution analytics as server-derived, tenant/workspace-scoped aggregates without clinical data.

## Consequences

The design keeps the modular monolith and current PostgreSQL transaction boundaries intact. It adds additive migrations and stronger lifecycle checks while leaving equipment returns, cash refunds, complex claims, and automated disposition workflows for later phases. Internal users still require explicit RBAC assignments; there is no hidden administrator bypass.
