# ADR 0005: Customer Segments, Entitlements, and Returns

## Status

Accepted

## Decision

Introduce an additive `CustomerWorkspace` foundation for `pharmacy`, `medical_practice`, `clinic`, and `hospital` segments. Keep existing pharmacy-owned foreign keys and `PharmacyMembership` unchanged. Store future person-to-workspace access through generic memberships while retaining `PortalUser` as a separate person identity.

Feature access is a server-side entitlement decision. Pharmacy feature rules may unlock from fulfilled order count or fulfilled order value, and tenant owners may manually grant or revoke access. Submitted, cancelled, and merely drafted orders do not count. Frontend controls are advisory only.

Returns are a controlled operational workflow. Medicine return receipts are placed in a returns/quarantine location with zero sellable quantity. Restock requires an explicit quality decision plus an active, released, non-expired batch and a commercial destination. Stock movements are appended to the existing ledger; invoice and payment history is not rewritten.

## Consequences

This gives the platform a controlled path toward doctor, clinic, hospital, virtual pharmacy, and rare-medicine customer experiences without pretending those clinical workflows exist yet. Future medical features must define licensing, clinical responsibility, regulated data handling, and country-specific rules before adding models or integrations.
