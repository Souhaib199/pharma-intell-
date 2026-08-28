# ADR 0011: Institutional Workspace Boundary

## Status

Accepted

## Decision

Use one `institutional` modular-monolith domain for clinic and hospital workspaces. Reuse `CustomerWorkspace`, `WorkspaceMembership`, `PortalUser`, `PortalSession`, and the Phase 35 `Patient`, `Encounter`, `Prescription`, and equipment records.

Institutional roles map to explicit capabilities. Facility administration is operational and does not grant patient history, clinical notes, or prescribing. Patient access is centrally constrained by active member assignment, active department membership for an open episode, or medical-director oversight. There is no break-glass path in this phase.

Institution-owned inventory uses independent items, locations, batches, balances, and immutable movements. It does not reuse or mutate distributor inventory or pharmacy-private inventory. Procurement remains an internal request and approval workflow; conversion to the external pharmacy `Order` is deliberately deferred.

Organization-level entitlements (`institution.*`) and individual permissions are separate controls. Country, currency, language, address, and tax behavior remain configuration/reference data rather than core institutional model assumptions.

## Consequences

- Clinic and hospital behavior shares one extensible boundary without duplicated domain tables.
- Explicit care scope is more restrictive than role-only access and is testable.
- External-order integration and richer audit read views remain future work.
