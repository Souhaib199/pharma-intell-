# ADR 0010: Professional Workspace Boundary

## Status

Accepted for Phase 35.

## Decision

Medical practices use the existing `PortalUser` person identity and the generic, tenant-scoped `WorkspaceMembership` boundary. A professional workspace is a `CustomerWorkspace` with `workspace_type=medical_practice`; it is not a new tenant or a shared internal staff account.

The browser receives a separate `/professional/*` experience and API namespace. Backend services resolve the active membership from the authenticated session and optional workspace selector, then apply tenant and workspace predicates to every clinical and commercial query. The role map is explicit: practice administrators manage workspace access, doctors may create and issue prescriptions, and assistants may not prescribe.

Clinical records and medical equipment procurement remain separate domains. Equipment is customer-safe commercial data and never reuses pharmaceutical products or private pharmacy stock. Issued prescriptions are immutable, clinical audit metadata is minimal, and patient content is excluded from logs and analytics.

## Consequences

- One person identity can be invited to more than one medical practice without duplicating authentication.
- Membership administration cannot be used as a shortcut to clinical access.
- Future clinic and hospital workspaces can reuse the boundary while adding explicit clinical/regulatory rules.
- External identity, email, AI, PDF, and document-storage providers remain replaceable.
