# MedixOS Supplier Quality Return Workflow

## Purpose

This workflow handles medicines rejected during inbound supplier receiving. It is separate from pharmacy/customer returns and medicine recalls.

## Traceability

The existing receipt is authoritative:

```text
Supplier -> Purchase Order -> Purchase Receipt -> Receipt Line
         -> Product + Batch -> Warehouse + Location
         -> Quality Inspection / Disposition
```

Every disposition stores the received quantity and an exact accepted/rejected split. It also keeps the inspection/evidence reference and the acquisition cost snapshot from the purchase order line.

## Quality Disposition

The required pharmaceutical path is physical receipt into quarantine, inspection, then either release or rejection. Partial rejection is supported: a receipt of 100 may record 90 accepted and 10 rejected. Rejection reasons are controlled: transport damage, storage damage, quality test failure, packaging damage, quantity nonconformity, wrong product, wrong batch, or other. `other` requires notes.

Rejected units remain non-sellable until an approved supplier return dispatch. They remain visible in the quality/return history, while the dispatch creates a distinct `supplier_quality_return` outbound movement from the recorded location.

## Return Lifecycle

```text
draft -> under_review -> approved -> dispatched
                              -> supplier_received -> reconciling -> closed
```

Approval is required before a unit leaves the warehouse. A return can contain multiple lines and can be dispatched in multiple bounded shipments. Idempotency keys make approval, each shipment, supplier acknowledgement, claim submission, resolution, and replacement linkage retry-safe. A third dispatch after 6 + 4 units for a rejected quantity of 10 is rejected.

## Supplier Claims

Claims are separate from customer and institutional credit notes. A claim is opened after supplier acknowledgement and may record credit note, replacement, external refund, partial credit, partial replacement, or another reviewed resolution. No money is automatically posted. Claim value uses historical acquisition cost and remains incomplete when any required cost snapshot is missing; tax/TVA is not invented.

Replacement quantities are expected and received separately. A replacement is linked to an existing normal supplier receipt, so the replacement still follows normal quarantine and quality inspection before release.

## Controls

- Dedicated tenant-scoped permissions separate reading, creation, review, approval, dispatch, claim management, and resolution.
- Row locks protect rejection, shipment quantities, claims, resolutions, and replacement links.
- Audit events record disposition, return, shipment, acknowledgement, claim, resolution, replacement, and closure actions.
- Approved/dispatched records are not hard-deleted; cancellation or closure preserves history.
- Evidence is represented by safe references for now; durable object storage is not required by this phase.
- Metrics may be derived deterministically from the return/claim records, but supplier performance policy is not automated.
