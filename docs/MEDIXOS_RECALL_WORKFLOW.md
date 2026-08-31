# MedixOS Recall Workflow

## Scope

This workflow supports controlled medicine recall coordination for distributor-managed stock. It is an operational foundation for team demonstration and does not claim regulatory compliance.

## Lifecycle

1. Create a case with the authority, official reference, notice time, reason, and instructions.
2. Scope one or more exact product batches. Lot and expiry values are snapshotted for the case.
3. Review the scope. Activation is the deliberate approval point.
4. Activate the case. Affected batches become blocked for new allocation and delivered recipients are derived from exact fulfillment and delivery history.
5. Contact each recipient. Record remaining quantity through staff, pharmacy portal, or institutional workspace acknowledgement.
6. Receive returned units only into an active quarantine location. The return is recorded against the recipient and batch and never becomes sellable automatically.
7. Link any credit note or external financial reconciliation reference without automatically settling money.
8. Close only after acknowledgement, remaining quantity, and return reconciliation are complete. An authorized override requires an explicit reason.

## Traceability Views

The internal batch trace view reports current physical and quarantine quantities, supplier receipt movements, active allocations, delivered customer rows, and recall returns. The customer view shows only recall recipients belonging to the authenticated pharmacy or institutional workspace.

## Controls

- All records are tenant-scoped and use opaque UUID identifiers.
- Staff actions require dedicated `quality.recall.*` permissions.
- Customer acknowledgement is checked against the authenticated customer scope before any mutation.
- Activation, acknowledgement, returns, and closure use row locks where state or quantity can race.
- Acknowledgement, return, and financial-link requests accept idempotency keys.
- Normal request logs do not include recall bodies, customer data, tokens, or financial payloads.

## Known Boundaries

Recipients are provable when the distributor retains an exact batch identifier on fulfillment lines and a delivered delivery joins that fulfillment to a pharmacy or institutional workspace. Private pharmacy inventory received or moved outside that chain is not silently inferred. External email/SMS, regulatory reporting, AI recommendations, automatic credit-note issuance, and production compliance sign-off remain deferred.
