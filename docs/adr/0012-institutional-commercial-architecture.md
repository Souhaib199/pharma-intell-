# ADR 0012: Institutional Commercial Architecture

## Status

Accepted for Phase 37.

## Decision

Extend the shared pharmacy-shaped commercial primitives additively for hospital and clinic customer workspaces. Sales orders, deliveries, invoices, and payments support either a pharmacy owner or an institutional workspace owner, never both. Institutional procurement conversion, pricing, fulfillment, receipt, and finance behavior remains behind `domains/institutional/` services and routes.

The lifecycle is:

```text
approved procurement
  -> commercial order
  -> confirmation
  -> partial or complete fulfillment
  -> delivery
  -> institutional receipt
  -> institution inventory
  -> invoice
  -> payment
```

## Guardrails

- Customer-specific price, then assigned effective-dated price list, then standard tenant price is the only price precedence order. Order and invoice lines snapshot the server result.
- Credit exposure is outstanding issued receivables plus confirmed/fulfilled uninvoiced institutional orders. Account hold, payment terms, and credit limit require explicit commercial finance capability.
- Procurement conversion is unique per source request. Receipt creation is unique per fulfillment line. Both are tenant and workspace scoped.
- Distributor stock is decremented during fulfillment only. Institutional receipt adds to institution-owned inventory and never decrements distributor stock again. Damaged or non-released stock enters quarantine.
- Institutional notifications use the existing application event/notification foundation, add a workspace scope, and filter by the member's institutional capability before reading or marking a notification. Notification links must re-authorize the destination resource.
- Clinical records, supplier cost, margin, and sensitive credit details are excluded from institutional customer APIs, notifications, and normal request logs.
- Equipment quote/install/asset workflows remain separate from medicine and consumable commercial orders.

## Consequences

This preserves existing pharmacy APIs and historical ownership while allowing future medical-practice commercial ordering to reuse the workspace owner boundary. The shared tables now require additive migrations and careful owner checks. Internal distributor confirmation and broader return workflows remain follow-up work rather than being inferred from the customer portal.
