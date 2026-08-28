# ADR 0009: Separate Pharmacy Portal Identity and Isolation

## Status

Accepted for the first customer portal foundation.

## Decision

The internal Owner/Staff Console and the pharmacy customer portal use separate identity surfaces. Portal accounts live in `portal_users`, portal sessions use `portal_sessions` and the `pharma_portal_session` cookie, and portal access is granted through an explicit `pharmacy_memberships` record. Portal users never receive internal `User`, `Role`, or permission records.

The initial membership rule allows one active pharmacy membership per portal identity within a tenant. The schema retains explicit tenant and pharmacy ownership so a future multi-pharmacy model can be introduced deliberately without trusting client-provided scope.

Portal capabilities are a small server-side mapping for `pharmacy_admin`, `buyer`, and `viewer`. Every portal service derives tenant, pharmacy, and capabilities from the authenticated `PortalContext`; `tenant_id`, `pharmacy_id`, and customer identifiers from the browser are never authorization inputs.

## Invitation and session security

Owner-authorized staff create one-time, expiring invitations. Only a SHA-256 token digest is stored; the raw token is returned once as an activation URL and is never logged. Activation uses the existing Argon2id password policy and throttling boundary. Portal sessions are opaque, hashed server-side, HttpOnly, separately named, revocable, and protected by a separate double-submit CSRF cookie.

## Surface isolation

Customer APIs live below `/api/v1/portal/*` and return dedicated customer-safe DTOs. Internal routes remain behind internal authentication and RBAC. Portal catalog availability is limited to active products and released, active, non-expired stock after active reservations; batch, supplier, warehouse, quarantine, and internal allocation details are never exposed. Suspended pharmacies may view existing history but cannot create orders; inactive pharmacies cannot establish portal sessions.

Notifications include an explicit audience and relational portal ownership. Existing internal notification queries filter to the internal audience, so internal alerts cannot become portal data by accident. Portal orders use server-authoritative pricing and availability plus a tenant/pharmacy/user-scoped idempotency key.

## Consequences

This keeps the two user experiences and authorization systems independent while reusing low-level infrastructure and domain services. It adds a small schema and migration now, but avoids an unsafe `is_admin` or shared-session shortcut. Email delivery, password recovery, multi-pharmacy memberships, portal member self-management, and portal order lifecycle actions remain future work.
