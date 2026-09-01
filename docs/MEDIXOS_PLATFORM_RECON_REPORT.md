# MedixOS Platform Recon Report

Baseline: `8c3820858c51f539f70a12c5f78fa50d8295553e`
Scope: product, route, identity, workspace, and UX audit for the team-demo codebase.

## 1. Product Summary

MedixOS is a modular pharmaceutical operations platform with a distributor workspace, separate pharmacy workspace, professional and institutional workspaces, and an opt-in consumer medicine marketplace. Algeria is the first operating context; country, currency, timezone, and regional fields are already configuration data on tenant and business records.

## 2. Deployment Surfaces

- `apps/api`: FastAPI service, PostgreSQL system of record, Redis-backed optional/security services.
- `apps/web`: React/Vite single-page application.
- `/app`: internal distributor workspace.
- `/portal`: pharmacy customer workspace.
- `/professional`: medical-practice workspace.
- `/institution`: hospital/clinic workspace.
- `/market`: public and authenticated consumer marketplace.
- `/`: public MedixOS website; `/login`: workspace access gateway.

## 3. Identity & Account Model

Internal staff are `users` owned by a `tenant`, with credentials in `user_credentials` and sessions in `auth_sessions`. Pharmacy portal users are separate `portal_users` and authenticate through portal sessions. Professional access uses professional identity/session records and an assigned workspace. Institutional access uses a distinct institutional identity/session boundary. Marketplace consumers are `marketplace_consumers` with separate `marketplace_consumer_sessions`; they are not internal users, portal users, or pharmacy records.

## 4. Tenant / Organization / Workspace Model

`Tenant` is the distributor/company organization and owns internal business records. `CustomerWorkspace` is a tenant-scoped workspace typed as `pharmacy`, `medical_practice`, `clinic`, or `hospital`. `WorkspaceMembership` connects portal users to customer workspaces, while `WorkspaceEntitlement` and `EntitlementRule` control feature access. A pharmacy record is a business/customer record; a pharmacy workspace is its private operational surface.

## 5. Roles & Permissions

Internal authorization is permission-code based and tenant-scoped, including users, roles, catalog, inventory, orders, finance, quality, returns, intelligence, notifications, and workspace administration. Customer and clinical authorization is enforced by separate context services, membership, workspace type, capability, and care-scope checks. The UI must not be treated as the authorization boundary.

## 6. Account Creation Matrix

| Account/surface | Creation path | Public self-signup |
| --- | --- | --- |
| Internal tenant admin/user | Operator bootstrap or authorized internal admin | No |
| Pharmacy portal user | Distributor invitation and activation | No |
| Professional user | Distributor-managed workspace invitation and activation | No |
| Hospital/clinic user | Institution access/invitation flow | No |
| Marketplace consumer | `/market/register`, email verification flow | Yes |

The public `/login` page only selects an existing access surface. It does not create organizations or privileged accounts.

## 7. Internal Distributor Workspace

`/app` covers management intelligence, pharmacies, catalog/products/suppliers, inventory/batches/warehouses, orders, pricing, fulfillment, deliveries, vehicles, finance, purchasing, receiving, quality, notifications, administration, and marketplace oversight. Business operations are permission-gated and tenant-scoped.

## 8. Pharmacy Workspace

`/portal` provides pharmacy supply catalog/cart/orders/deliveries/invoices, account/security, pharmacy management, inventory, expiry, reorder, movements, intelligence, physical counts, returns, marketplace participation, POS, sales, daily closing, reports, and POS settings. It is a separate customer context; internal distributor stock is not silently exposed as pharmacy-owned stock.

## 9. Professional Workspace

`/professional` provides dashboard, patients, patient history/encounters/prescriptions, medicines, equipment, support, account, and workspace selection. Clinical data is isolated from distributor and pharmacy commercial access through professional authorization and care scope.

## 10. Hospital / Clinic Workspace

`/institution` provides dashboard, analytics, departments, patients, inventory, catalog, procurement, orders, returns, finance, and institutional commercial workflows. Institution type and capabilities determine the visible and permitted surface.

## 11. Consumer Marketplace

`/market` exposes public medicine search/detail and authenticated requests, reservations, notifications, and account features. `/market/register` creates only a `MarketplaceConsumer`. Participating pharmacies are configured through the pharmacy portal and internal marketplace administration; participation is opt-in.

## 12. Order Lifecycle

Distributor orders support draft, submitted, confirmed, allocation, fulfillment, delivery, invoice/payment, and cancellation/release states as applicable. Portal orders show a customer-safe lifecycle. Marketplace requests can receive offers and reservations. Institutional commercial orders and receipts are separately scoped. State transitions are server-authoritative and should not be inferred from UI labels.

## 13. Inventory Ownership Model

Distributor inventory is tenant-owned and represented by warehouses, locations, batches, balances, and movements. Pharmacy management uses pharmacy/workspace-owned inventory records. Institutional inventory is workspace-owned. POS allocations and returns remain within the pharmacy retail boundary. Batch quality and quarantine state control availability.

## 14. Pharmacy POS & Retail Intelligence

`/portal/pos` supports search, sale lines, sale completion, payments, sale history/details, closing, reports, settings, and retail returns. `/portal/manage/intelligence` provides deterministic retail metrics and stock signals. Retail data is distinct from distributor wholesale finance and is not treated as general-ledger truth.

## 15. Finance

Distributor finance includes invoices, payments, allocations, receivables, balances, and credit notes where implemented. Institutional commercial finance includes scoped accounts, credit, receipts, and credit notes. Pharmacy POS records retail sale/payment data. A general-ledger/accounting integration is not present and must not be implied by operational finance screens.

## 16. Purchasing

Distributor purchasing includes purchase orders, approval, receiving, and inbound stock. Institutional procurement includes scoped requests, approvals, catalog, and receipts. Supplier quality return controls are present in parts of the quality/receiving surface; a complete supplier claims workflow remains a product gap.

## 17. Logistics / Deliveries

Distributor deliveries, fulfillment, vehicles, destinations, and status are present. Pharmacy and institutional delivery views expose customer-safe delivery information. Full route optimization, driver mobile workflows, carrier integration, and proof-of-delivery depth are deferred.

## 18. Quality

Quality inspections, certificates, batch release/rejection, quarantine-first receipt behavior, and quality views exist. A complete medicine recall command center and end-to-end recall execution workflow is not present and must not be called compliant.

## 19. Notifications

Tenant/application events, notifications, unread counts, customer notifications, and communication delivery/outbox foundations exist. External delivery and a durable production worker/provider are environment-dependent. Notifications do not replace a recall workflow or audit record.

## 20. Authentication & Sessions

Auth contexts are intentionally separate: internal `/auth`, pharmacy `/portal`, professional `/professional`, institutional `/institution`, and marketplace `/market/auth`. Sessions are cookie-based with CSRF controls where applicable. The browser route is only a presentation boundary; APIs perform the actual checks.

## 21. Public Registration Policy

The only public self-registration route is `/market/register` for a consumer marketplace account, followed by verification behavior. Internal, pharmacy, professional, and institutional accounts are provisioned or invited by authorized operators. The public website must never suggest privileged self-service signup.

## 22. Onboarding Flows

Internal administration is operator-bootstrapped. Pharmacy, professional, and institutional users use invitation/activation flows and may have password reset routes. Marketplace consumers self-register and verify email. Organization, workspace, role, entitlement, and capability setup remain administrative workflows.

## 23. Route Map

| Surface | Routes |
| --- | --- |
| Public | `/`, `/contact`, `/login` |
| Internal auth/app | `/app/login`, `/app/*` |
| Pharmacy | `/portal/login`, `/portal/activate`, `/portal/reset-password`, `/portal/*` |
| Professional | `/professional/login`, `/professional/activate`, `/professional/select-workspace`, `/professional/*` |
| Institution | `/institution/login`, `/institution/*` |
| Marketplace | `/market`, `/market/login`, `/market/register`, `/market/verify`, `/market/search`, `/market/medicines/:id`, `/market/requests*`, `/market/reservations*`, `/market/notifications`, `/market/account` |

Unknown paths currently fall back to the internal app route; this is a known UX limitation for authenticated deep links and should be revisited with a route-aware not-found page.

## 24. Navigation Map

The public header links Product, Solutions, pharmacy and healthcare anchors, Marketplace, About, Contact, Sign in, and Get started. The access gateway links to existing login surfaces. Authenticated sidebars use React Router `Link`/`NavLink`. The “Top pharmacies” intelligence action was corrected from a document-reloading anchor to a router link targeting `/app/pharmacies`.

## 25. Working / Broken / Deferred Feature Matrix

| Area | Status | Note |
| --- | --- | --- |
| Health/API foundation | Working | `/api/v1/health` and app boot path exist |
| Internal operations | Working with authorization | Requires configured account/data |
| Pharmacy portal | Working with authorization | Separate portal context |
| Professional/institution surfaces | Working with authorization | Invitation and scope dependent |
| Consumer marketplace | Working with verification/data | Separate consumer identity |
| Top pharmacies navigation | Fixed | React Router navigation now preserves SPA state |
| Public website/login gateway | Added | Presentation only; no privilege changes |
| Contact delivery | Deferred | Form explicitly does not claim delivery |
| Complete medicine recall | Not implemented | High-priority safety/product gap |
| Supplier quality returns | Added in Phase 53 | Bounded dispositions, partial supplier returns, shipment history, claims, and replacement linkage are available; finance settlement remains external/reviewed |
| Route optimization | Deferred | Delivery foundation exists |
| General ledger/accounting | Deferred | Operational finance is not a ledger |

## 26. Known UX Confusion

Previous `/login` was the internal staff login despite being a generic public URL. It is now a gateway, with staff login at `/app/login`. “Customer” can mean a pharmacy business record, while a “consumer” means a marketplace person. “Workspace” is the authenticated surface and not a synonym for a user or tenant. These terms should remain explicit in future copy.

## 27. Known Technical / Deployment Limitations

Local API/database availability depends on environment configuration. The frontend can load without API availability, but authenticated screens require their service and data. External communication delivery, durable object storage, managed backups/PITR, monitoring, and production secret ownership are staging/demo limitations unless separately provisioned. A complete responsive visual sweep and deployed Render verification remain environment tasks.

## 28. Deferred Production Requirements

Before real customers: complete recall controls, supplier claims, durable communications, storage/backups, monitoring/alerting, secret rotation ownership, authenticated E2E validation, accounting boundaries/integration decisions, legal/privacy review, and operational runbooks. No demo status should be represented as production compliance.

## 29. Glossary

- **Tenant**: distributor/company organization owning internal records.
- **User**: internal tenant staff identity.
- **Pharmacy**: business/customer record supplied by a distributor.
- **Portal user**: identity for pharmacy customer access.
- **Consumer**: marketplace person identity, separate from pharmacy accounts.
- **Workspace**: scoped operational surface for a pharmacy, practice, clinic, or hospital.
- **Membership**: user-to-workspace association with a role/status.
- **Entitlement**: controlled feature access for a workspace.
- **Operational finance**: invoices, payments, receivables, and balances; not a general ledger.

## 30. Recommended Operator Workflow

1. Confirm the tenant, account, workspace, and permissions before inviting anyone.
2. Configure catalog, suppliers, stock locations, quality rules, and pricing before accepting orders.
3. Use server-authoritative transitions for orders, allocation, fulfillment, delivery, and finance.
4. Keep pharmacy, professional, institutional, and consumer identities in their intended surfaces.
5. Treat quarantine, returns, recalls, payments, and restrictions as reviewed operational actions.
6. Review audit and notification signals, then record the human decision where the workflow requires it.
7. Before rollout, close the deferred production requirements and validate each route with an authenticated test account in a controlled environment.

## 31. Medicine Recall and Traceability

Phase 52 adds a tenant-scoped recall foundation without claiming regulatory compliance. A recall case moves through `draft`, `under_review`, `active`, `closing`, and `closed`; activation requires an explicit affected-batch scope and blocks those lots from new order allocation without changing historical reservations, fulfillments, deliveries, or ledger movements.

Exact customer traceability is reconstructed from the existing distributor chain: `batch -> fulfillment line -> delivered delivery -> pharmacy or institutional workspace`. Each recipient stores the delivered quantity and delivery/batch identifiers. This supports both batch-to-customer and customer-to-batch views for distributor-managed deliveries. Pharmacy-local stock that was received outside the distributor fulfillment chain remains a known limitation until a validated lot-linking workflow exists.

Customer acknowledgement is available through the pharmacy portal and institutional workspace routes. Staff can record phone/manual contact, customers report remaining quantity, returns require an active quarantine location, and returned units are represented by a return receipt movement plus quarantine balance. Financial reconciliation is a link to an existing credit note or external reference; the recall module does not invent settlement or general-ledger behavior.

Recall actions are protected by dedicated `quality.recall.*` permissions, repeated tenant/customer scope checks, row locks for activation/acknowledgement/return/closure, and idempotency keys for acknowledgement, return, and finance operations. Timeline and audit records preserve operational decisions while normal logs remain privacy-safe. External communications, AI decisions, and regulatory submissions are deliberately deferred.

## 33. Customer Credit Control and Receivables

Phase 54 adds bounded B2B credit governance for distributor invoices owned by pharmacy customer records. Tenant defaults are 45 payment-term days and 10 grace days, both configurable; pharmacy overrides are nullable and inherit centrally. At invoice issuance the effective payment term is snapshotted and the due date is derived from the tenant-local issue date. Existing invoices retain their historical due dates and receive a migration-safe snapshot where possible.

Receivable outstanding is `invoice grand total - valid payment allocations`, calculated with PostgreSQL `NUMERIC`/Python `Decimal`; the current pharmacy path has no separate customer credit-note source, so institutional credit notes remain in their existing domain rather than being conflated. Aging is derived at read time into current, 1–30, 31–60, 61–90, and 90+ buckets. An append-only contact attempt may support an explicitly granted grace period; repeated grace requires the elevated extension permission. Grace expiry is a review signal, not an automatic sanction.

Manual customer credit holds are tenant-scoped history records and do not suspend login or portal access. New pharmacy orders are blocked at central submission and confirmation with `customer_credit_hold`; an authorized per-order override is idempotent, audited, and does not release the global hold. Payments update invoice balances through existing allocation controls; a paid invoice does not automatically release a hold. The finance screen is internal only, and customer-facing surfaces receive neutral ordering messages without collection notes or internal balances beyond their existing invoice view.

## 32. Supplier Quality Returns and Claims

Phase 53 adds a separate inbound quality workflow. The existing chain remains `supplier -> purchase order -> purchase receipt -> receipt line -> product/batch -> warehouse/location`; no parallel receipt entity is introduced. A tenant-scoped disposition records exact received, accepted, and rejected quantities, structured rejection reason, optional inspection/evidence references, and a historical acquisition-cost snapshot.

Rejected quantities are not sellable. A supplier return is created from a rejected disposition, reviewed, approved before leaving the warehouse, and dispatched through immutable `supplier_quality_return` stock movements. Shipment lines support bounded partial dispatches such as 6 + 4 and idempotent retry; a further quantity beyond the rejected amount is rejected. Supplier acknowledgement is explicit and precedes claim reconciliation.

`SupplierClaim` is intentionally separate from customer/institutional credit notes. Claim value is `rejected quantity x historical acquisition unit cost`; missing cost is represented as incomplete rather than zero. Credit, refund, replacement, partial resolution, and other outcomes are recorded as reviewed supplier resolutions. Replacement receipts are linked only to an existing normal purchase receipt and remain subject to the standard quarantine and quality flow.

Routes are protected by dedicated `quality.supplier_return.*` and `quality.supplier_claim.*` permissions, tenant-scoped service checks, CSRF protection, row locks, idempotency keys, and audit actions. The workflow does not claim automated accounting settlement, supplier API integration, regulatory compliance, or external attachment storage.
