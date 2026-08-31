# Backend Architecture

Pharma Intelligence starts as a modular monolith. Modules should be separated by clear package boundaries inside the API application before any move toward distributed services.

## Dependency Direction

```text
API / Routes
    ↓
Application / Services
    ↓
Domain
    ↓
Infrastructure
```

Dependencies should flow downward. Lower layers must not import higher layers.

## Rules

- Routes stay thin: parse requests, call services, and return responses.
- Business logic must not live in FastAPI route handlers.
- Domain logic must not import FastAPI, request objects, response objects, or HTTP concerns.
- Database access must be isolated from HTTP concerns.
- Models, schemas, and services must have clear responsibilities.
- Infrastructure dependencies such as databases, caches, AI providers, and external APIs should remain replaceable behind controlled interfaces.
- Avoid circular dependencies.
- Avoid premature microservices; split services only when operational scale or domain isolation justifies it.

## API Conventions

- Every response should include an `X-Request-ID` header.
- Valid incoming `X-Request-ID` values should be propagated; otherwise the API generates a new request ID.
- Successful REST responses remain resource-oriented and are not wrapped in a mandatory envelope.
- Error responses use the standard `{"error": {"code", "message", "request_id"}}` shape.
- Internal exceptions must not leak stack traces, SQL errors, sensitive values, or implementation details to clients.
- Authentication establishes identity; authorization decides what that identity may do. The application uses a transport-agnostic `CurrentActor` context containing only user ID, tenant ID, active state, and resolved permissions.
- `get_current_actor` is an authentication adapter boundary. Protected routes use `require_authenticated_actor` and `require_permission(...)`; the default provider denies access until a real authentication mechanism is configured.
- Authorization is deny-by-default: missing actor or tenant context returns 401, while inactive actors and missing permissions return 403 with generic messages.
- Permission dependencies accept only codes from the stable RBAC permission registry and evaluate the already-resolved actor context; they must not perform a database or network lookup for each permission check.
- Tenant context must come from trusted authenticated identity, never from `X-Tenant-ID`, query parameters, request bodies, or frontend selection alone. The backend must validate any future organization selection.
- Sensitive service functions must still receive explicit tenant context and enforce tenant scope; route dependencies are not a substitute for service-layer safety.
- API responses include lightweight security headers by default: content type sniffing protection, frame denial, no-referrer policy, and a restrictive permissions policy.
- HSTS is disabled for localhost HTTP development and must only be enabled when HTTPS is enforced by the deployment or reverse proxy.
- Content Security Policy is configurable but unset by default because API docs can require different browser resource policies than JSON endpoints.
- `/docs`, `/redoc`, and `/openapi.json` remain enabled in development and must be disabled through configuration where production exposure is not approved.
- Trusted host validation is deferred until deployment hostnames are known; production must not rely on wildcard host defaults.

## Logging

- Logs go to stdout/stderr so deployment environments can collect them.
- Request logs include only privacy-safe fields: request ID, method, normalized path or route, status, duration, and service name.
- Request bodies, response bodies, authorization headers, cookies, tokens, query-string values, personal data, health data, pharmacy/customer data, and financial data must not be logged by default.
- Logging is a data-processing surface; every new logged field requires explicit privacy and security review.
- Raw server access logs that include full URLs or headers should stay disabled unless they pass privacy review.
- Future production log aggregation can be added outside the application process without changing domain code.

## Communications and Operations

- Transactional email is behind a provider-neutral interface. `disabled` is the safe default; SMTP and test providers are adapters, not business dependencies.
- Communication intents are persisted in `communication_deliveries` with a unique deduplication key, bounded retry metadata, and no message body or raw token. Delivery workers must be bounded and must not treat failed delivery as successful user action.
- Consumer verification and password recovery persist only token hashes. Public recovery responses remain generic, and email provider failures never expose provider details.
- Marketplace notifications to pharmacy portal members are safe, deduplicated, and scoped to the tenant and pharmacy. Consumer notifications must not include medicine, address, health, or financial details unless explicitly reviewed.
- Marketplace delivery status uses an explicit forward-only transition matrix. Inventory is deducted only by fulfillment, never by a delivery status update. FEFO movements from one fulfillment share an operation reference for reconciliation and idempotency review.
- Readiness checks database and Redis with bounded timeouts; liveness remains dependency-free. Redis is required by production configuration for security throttling, and security-sensitive throttling fails closed during an outage; optional cache features may degrade gracefully.
- Request logs contain only correlation ID, method, normalized route, status, duration, and service name. Sensitive bodies, headers, cookies, query values, and response content are prohibited by default.
- Document storage has a local-development adapter and a replaceable S3-compatible boundary. Production must configure durable object storage before enabling document workflows; local filesystem storage is not a production backup.
- Cleanup of expired sessions and tokens is an operator maintenance action. Audit history is append-only and is not part of routine cleanup.
- Communication email intents are processed by the optional `python -m app.workers.communications` worker. PostgreSQL leases claims with `SKIP LOCKED`; SMTP I/O never runs inside a database transaction. Retryable failures use bounded backoff and dead-letter retention, while the API remains available when email is disabled.
- One-time links are hashed in domain tables and are never placed in logs or outbox metadata. Deferred link payloads are encrypted at rest with `COMMUNICATION_PAYLOAD_ENCRYPTION_KEY`; this is a pragmatic at-least-once design, not an exactly-once external delivery guarantee.
- Document storage uses opaque tenant-prefixed object keys and application authorization before reads. Production local filesystem selection is disabled; S3-compatible storage is optional and certificate workflows remain unavailable until configured.
- Communications operations aggregates and retry controls are tenant-scoped. Consumer-global delivery operations require a separately authorized operator boundary; tenant administrators cannot retry or inspect another tenant's delivery metadata.

## Tenant Isolation and Database Security

- Tenant ownership and service-layer scope checks remain mandatory for every tenant-owned operation. IDs are opaque UUIDs; cross-tenant identifiers return generic not-found results.
- PostgreSQL row-level security is a planned defense-in-depth layer, not yet enabled. Activation requires a transaction-local tenant context, policies covering every tenant-owned table, an operator bypass policy, migration tests, and connection-pool reset guarantees. See `docs/adr/0005-postgresql-row-level-security.md`.
- Database pool sizing is configurable and bounded. Async application access uses SQLAlchemy 2.x with `pool_pre_ping`; Alembic uses a null pool and remains the only schema-change path.

## Owner-Safe Deletion

- Hard deletion is an explicit service operation, never a generic cascade or a frontend-only capability.
- The deletion service scopes every lookup to `CurrentActor.tenant_id`, locks the candidate row, checks known references, and returns a generic 404 for missing or cross-tenant IDs.
- Unreferenced pharmacies, manufacturers, suppliers, products, warehouses, locations, vehicles, and pricing records may be deleted by a role with the matching `*.delete` permission.
- Draft orders may be deleted only while they have no reservations, fulfillment, delivery, or invoice history. Draft purchase orders may be deleted only while they have no receiving history. Non-draft documents and all operational history use cancellation, voiding, reversal, or deactivation instead.
- A referenced record returns a safe conflict explaining that it can be deactivated or archived. Restrictive foreign keys remain the final database safeguard.
- A successful hard delete writes a minimal `*.deleted` audit event in the same transaction before removing the record. Failed dependency checks create no success audit event and no deletion.
- Delete permissions are separate from manage permissions and are seeded for `tenant_admin` only; ordinary staff receives them only through an explicit RBAC assignment.

## Package Responsibilities

- `domains/` contains domain-specific business modules.
- `models/` contains persistence models where a central model package is appropriate.
- `schemas/` contains API, input, and output data contracts.
- `services/` contains application orchestration and use cases.

Domain modules may later own their own models, schemas, and services if that structure becomes cleaner for a specific business area.

## Tenancy

- Tenant/company is the primary organizational ownership boundary.
- Future tenant-owned domain records must include explicit tenant ownership unless an ADR documents why they are global/reference data.
- Tenant filtering must eventually be enforced centrally once identity and authorization context exist.
- Tenant isolation is not complete yet; authentication, authorization, and central query scoping are future phases.
- Tenant is not the same concept as pharmacy/customer.

## User Identity

- Users are tenant-owned personal-data records representing individual platform accounts.
- Email is the initial account identity and is stored with a globally unique normalized email to avoid ambiguous login/account-recovery semantics.
- Future access across multiple organizations should be modeled deliberately, for example through tenant membership, rather than duplicate email identities.
- Authentication is deliberately separate from account identity; password hashes, sessions, tokens, MFA secrets, roles, and permissions are not part of the user foundation.
- Tenant-owned user retrieval must require tenant context unless a documented account-recovery flow explicitly needs global email lookup.
- User email and personal names must not be logged unnecessarily.
- Destructive deletion is deferred until retention, audit, export, and erasure policies are defined.

## RBAC

- Authorization is deny-by-default: users have no permission unless granted through active role membership.
- Roles are tenant-owned records; permissions are global application capability definitions with stable machine-readable codes.
- Tenants must not invent arbitrary executable permission policies.
- User-role assignments must preserve tenant integrity through database constraints where practical and service-layer validation.
- Inactive users and inactive roles do not contribute effective permissions.
- Frontend code must not be trusted as the authorization source; future backend authorization middleware must enforce permissions server-side.
- RBAC data is security-sensitive and should not be logged as full permission sets or with user email during normal authorization checks.

## Authentication

- Authentication is email/password login backed by Argon2id password hashes. Hashing and verification remain behind the password security service, with centrally configurable parameters and automatic rehash when parameters change.
- Login creates an opaque, cryptographically random server-side session token. The raw token is sent only in an HttpOnly session cookie and is never stored in PostgreSQL; only a SHA-256 digest is persisted in `auth_sessions`.
- `user_credentials` is separate from user identity and is one-to-one through the user primary key. Credentials and sessions cascade with deliberate user deletion behavior; no password hash or token is part of an API response.
- Session validity requires an unrevoked, unexpired session, an active user, and an active tenant. Session lookup is indexed and PostgreSQL remains the source of truth, so API processes remain horizontally scalable without Redis.
- Local cookies can use `Secure=false`; HTTPS deployments must use `Secure=true`. Cookies use an explicit name, `Path=/`, no broad domain, and configurable SameSite policy.
- Cookie-authenticated state-changing routes must enforce the double-submit CSRF boundary: a non-HttpOnly CSRF cookie must match the `X-CSRF-Token` request header. SameSite and CORS are defense-in-depth, not the CSRF control. Login is the unauthenticated exception; future mutations must opt into CSRF enforcement.
- Login abuse protection uses Redis-backed expiring account, direct-source, and combined buckets. The account identifier is an HMAC digest, raw email addresses and client headers are not used as Redis keys, and source identity comes from the direct connection address until a trusted reverse-proxy boundary is explicitly configured.
- Redis throttling has bounded socket timeouts and one pooled client per process. Production configuration requires Redis and `AUTH_THROTTLE_KEY_SECRET`; a runtime Redis outage fails closed for security-sensitive authentication throttling and emits a security warning. Development may fail open for local availability. Deployment monitoring must treat degraded throttling as an incident signal. The basic health endpoint does not perform a Redis readiness check.
- There is no public registration or default credential bootstrap. The first tenant administrator is provisioned transactionally by a trusted backend operator through `python -m app.cli create-tenant-admin`, with an interactive password prompt and no password command argument. Existing tenant slugs and emails are rejected, and no existing password is reset.
- Newly provisioned passwords use a centralized length policy that permits passphrases and avoids arbitrary character-class requirements; Argon2id remains the hashing boundary. Production must configure `AUTH_THROTTLE_KEY_SECRET` so privacy-safe throttling identifiers are deterministic across API instances.
- Administrative deactivation flows must call the authentication service's user-session revocation capability. Session count/device tracking and password reset tooling are deferred until their security and privacy requirements are defined.
- Forwarded client IP headers are not trusted by default. Production deployment must define the trusted proxy topology before using forwarded addresses in abuse controls.
- `GET /auth/me` exposes the authenticated user's effective permission codes for capability-aware client UX only. The backend remains the authorization source, and a client hiding a control never replaces route permission checks.
- Pharma local defaults are isolated to API `18001`, frontend `5174`, PostgreSQL host port `55433`, and Redis host port `6380`; container service ports remain PostgreSQL `5432` and Redis `6379`.

## Tenant Administration API

- Tenant administration routes are a thin HTTP boundary over `AdministrationService`; they do not accept a client-selected tenant ID.
- The trusted `CurrentActor.tenant_id` is the only tenant scope for tenant, user, role, and assignment operations. Services repeat tenant ownership checks so route authorization is not the only isolation control.
- Administrative reads use bounded pagination (maximum 100 items) and may expose only the fields needed by the administrator workflow. Initial passwords are accepted only through the protected create-user API and are never returned or logged.
- Cookie-authenticated state changes require the existing double-submit CSRF check. Cross-tenant or missing resource IDs return the same generic 404 response without disclosing ownership.
- Role and user mutations that could remove the final active administrator are rejected. For this phase, an administrator is an active tenant user with both `users.manage` and `roles.manage` effective permissions.
- Tenant-scoped role assignment reads use the authenticated tenant context and the registered `roles.read` capability; clients never provide a trusted tenant identifier.
- Administration mutations are an audit boundary. A future audit system must record security-sensitive changes without putting request bodies, passwords, tokens, or unrelated personal data into ordinary request logs.

## Security Audit Trail

- Sensitive tenant-administration mutations append an `audit_events` record in the same PostgreSQL transaction as the business mutation. A failed transaction therefore produces no successful audit event, and a successful mutation cannot commit without its required event.
- Audit events are created by trusted application services using the authenticated actor, tenant, middleware request ID, server/database time, stable action codes, and target identifiers. Frontend input cannot provide any audit identity or timestamp.
- The audit service is intentionally append-only: ordinary application code exposes record and tenant-scoped read operations only. There are no update or delete methods or APIs, and audit rows are not an event-sourcing replacement for domain state.
- Every event is tenant-owned. Actor UUIDs are retained as historical identifiers without a deleting foreign key so later account lifecycle changes cannot erase audit history; target IDs are identifiers rather than copied object snapshots.
- Audit metadata is a small whitelist limited to safe capability/related-role identifiers. Passwords, hashes, tokens, cookies, headers, request bodies, personal profiles, and before/after snapshots are prohibited.
- `audit.read` protects the paginated newest-first admin read API. Normal tenant scoping applies to both list and detail reads, with generic 404 behavior outside the actor tenant.
- Logs serve diagnostics and operations; audit events serve accountable security and administration history. They are separate data-processing surfaces. Retention, purge/anonymization, legal basis, and customer-contract requirements must be defined explicitly for Algeria and each future country before any destructive retention mechanism is introduced.

## Pharmacy / Customer Network

- `domains/pharmacies/` owns professional-customer behavior; routes remain a thin HTTP boundary over its application service.
- A pharmacy is a tenant-owned business record. Reads, searches, creates, and updates are scoped to the authenticated tenant in both route and service layers.
- The operator supplies a tenant-scoped `customer_code` at creation. It is normalized to uppercase, unique within that tenant, and immutable after creation as a stable operational reference.
- Pharmacy lifecycle uses `active`, `inactive`, and `suspended`. Unreferenced pharmacies may be hard-deleted through the owner-safe deletion service; referenced pharmacies remain available for deactivation and historical continuity.
- The initial record stores business contact and location data only. Personal profiles, health data, order history, credit, and financial data are outside this phase.
- Search and pagination are bounded. Request logs must not copy customer record contents.
- The first route surface is `/api/v1/pharmacies`, a domain API subject to tenant authorization rather than an administration-only subresource.

## Product Catalog

- `domains/catalog/` owns the tenant-scoped product master, manufacturers, suppliers, and product-supplier relationships.
- A manufacturer describes the producer of a product; a supplier describes a commercial source. They are separate records and must not be merged.
- Product identity is separate from inventory, batches, pricing, purchasing, orders, and regulatory certificates, which belong to later modules.
- Catalog reads and writes are scoped to the authenticated tenant in both routes and services.
- Controlled values such as category, dosage form, storage class, and lifecycle are explicit contracts backed by database constraints and reviewed migrations.

## Supplier Quality Returns

- Supplier quality returns are a separate inbound procurement/quality workflow, not a customer return or medicine recall.
- Existing purchase receipts remain the single inbound source of truth. A tenant-scoped quality disposition links one receipt line to its product, batch, warehouse, location, inspection, accepted quantity, rejected quantity, rejection reason, evidence reference, and historical acquisition cost.
- Quantities must reconcile exactly. Rejected units remain non-sellable until an approved return dispatch records a distinct `supplier_quality_return` stock movement; multiple idempotent partial shipments are supported.
- Supplier claims are separate from customer and institutional credit notes. Claim values use the captured acquisition cost, remain incomplete when cost is missing, and never invent tax or automatic settlement. Replacement stock must enter through normal receiving and quality control before it is considered usable.
- Return approval, dispatch, supplier acknowledgement, claim submission, resolution, replacement linkage, and closure are tenant-scoped, permission-protected, audited, and row-locked. No hard deletion is available after approval or dispatch.
- Product and supplier codes are tenant-scoped stable operational references; product codes are immutable after creation.
- Catalog mutations are audited with stable action codes and request correlation. Audit metadata remains minimal and contains no copied business payloads.

## Warehouse Inventory

- `domains/inventory/` owns tenant-scoped warehouses, storage locations, batches, stock balances, and the stock movement ledger.
- `stock_movements` is the immutable authoritative history. `inventory_balances` is a read-optimized projection maintained in the same PostgreSQL transaction as each accepted movement.
- Receipts, adjustments, and transfers are service-layer operations; routes do not edit balances directly. Decrements are atomic and reject negative stock, while transfers lock both balance rows in deterministic order.
- Expiry status is derived from the batch expiry date at read time. Inventory queries order by expiry date so later order allocation can implement FEFO without duplicating expiry state.
- Inventory audit events record action and target identifiers only. Movement quantities, references, and other operational payloads do not get copied into audit metadata or normal request logs.

## Sales Ordering

- `domains/orders/` owns pharmacy orders, order lines, price snapshots, and inventory reservations; it does not directly mutate physical inventory balances.
- Order lifecycle is explicit (`draft`, `submitted`, `confirmed`, `cancelled`); allocation is tracked separately from commercial status.
- Product prices are tenant-owned effective-dated `NUMERIC` records. Order lines snapshot the server-authoritative price and subtotal so historical orders cannot change when a current price changes.
- Reservations are tenant-scoped commercial commitments, not stock movements. Available stock is calculated from eligible on-hand balances minus active reservations.
- Allocation locks eligible balance rows, applies deterministic FEFO ordering, and either reserves the full requested quantity or commits nothing. Cancellation releases active reservations transactionally.

## Fulfillment and Logistics

- `domains/fulfillment/` owns the physical transition from an allocated order to a prepared shipment. The operation locks the order, active reservations, and exact inventory balance rows in one transaction.
- Fulfillment consumes active reservations, decrements `inventory_balances`, and appends an immutable `order_fulfillment` movement for every consumed stock line. Pharmacy fulfillment preserves its one-fulfillment guard in the service; institutional fulfillment supports multiple partial fulfillments with remaining quantities calculated server-side.
- `domains/logistics/` owns delivery planning, vehicle availability, and explicit delivery transitions (`planned`, `ready`, `dispatched`, `delivered`, or `cancelled`). A delivery is created only for prepared fulfillment and a vehicle is assigned explicitly.
- Vehicle mission state is controlled by dispatch and delivery transitions. Active vehicle assignment is unique within a tenant; route optimization, GPS, proof of delivery, and driver workflows are intentionally deferred.
- Fulfillment and delivery permissions are tenant-scoped and audit actions record lifecycle changes without copying operational payloads.

## Invoicing and Receivables

- `domains/receivables/` owns invoice snapshots, customer payments, payment allocations, and server-derived balances.
- An invoice can be created only from a confirmed order with prepared, dispatched, or delivered fulfillment. Draft creation and issuance are separate actions.
- Invoice customer, product, quantity, price, and total values are snapshots. Issued invoices are immutable; voiding is an explicit state transition and is blocked after payment allocation.
- Monetary values use PostgreSQL `NUMERIC(18, 2)` and Python `Decimal`. The browser displays server totals but never calculates authoritative balances.
- Payments are tenant-scoped records with many-to-many allocations. Allocation operations lock both payment and invoice rows and reject over-allocation.
- Overdue state is derived from the server date, due date, and outstanding amount. Tax calculation, foreign exchange, gateways, and a general accounting ledger are outside this phase.
- Finance reads and mutations use `invoices.read`, `invoices.manage`, `payments.read`, `payments.manage`, and `receivables.read`; all records remain tenant-scoped in routes and services.

## Institutional Commercial Operations

- Institutional orders reuse the shared ordering, fulfillment, logistics, and receivables services, while customer-facing routes remain workspace-scoped and internal commercial administration uses a separate permission boundary.

## Medicine Recall and Batch Traceability

- `domains/recalls/` owns recall cases, affected-batch scope, delivered-recipient projections, acknowledgements, returns, financial links, and the recall timeline.
- Recall scope is additive and tenant-owned. Activation records lot snapshots, blocks affected batches from new allocation, and preserves existing reservations, fulfillment, delivery, and stock history.
- Recipient rows are derived only from distributor-managed fulfillment lines and delivered deliveries that retain an exact `batch_id`. They are not a substitute for pharmacy-local inventory records that lack distributor lot linkage.
- Staff routes use quality recall permissions. Pharmacy and institutional routes use their existing authenticated workspace contexts and enforce customer ownership again in the service before acknowledgement writes.
- Returns require an affected recipient, a bounded quantity, an active quarantine location, and an idempotency key. Returned units are recorded in the immutable movement ledger and a quarantine balance projection; they are never made sellable automatically.
- Closure is blocked while recipients lack acknowledgement, remaining-quantity reporting, or return reconciliation. An authorized override requires an explicit reason and is retained in the timeline and audit trail.
- Recall endpoints expose only tenant-scoped records. AI, external communications, legal/regulatory status, and automatic financial settlement are outside this foundation.
- Institutional returns reuse the Returns domain. A return is eligible only after a delivered order line, and the server enforces delivered-minus-previously-returned quantity under an order lock. Equipment returns remain outside this medicine-return workflow.
- Returned institutional medicine is first removed from institutional usable stock and placed in distributor return quarantine with zero sellable quantity. Only the existing quality-approved restock transition creates new sellable stock movements; original movements remain immutable.
- Credit notes are immutable receivables records linked to an issued invoice and return. Issuing a credit note reduces outstanding exposure through `invoice total - allocated payments - issued credit notes`; it never rewrites an invoice or represents a cash refund.
- Institutional commercial actions append safe, stable audit codes. Customer timelines and notifications expose only workspace-safe business events; internal audit and notification reads remain permission-controlled.
- The internal owner surface may manage account terms, credit controls, price precedence, orders, returns, and credit notes through `/api/v1/admin/institutional-commercial`. Institutional users cannot reach that boundary through portal permissions.

## Logging and Privacy

- Request correlation uses `X-Request-ID`; normal HTTP logs contain only request ID, method, normalized path, status, duration, and service name.
- Request/response bodies, authorization material, cookies, query values, clinical data, customer data, and financial payloads are prohibited from normal request logging. Future log aggregation is a deployment boundary, not a reason to copy operational data into logs.
- New fields must receive an explicit privacy review before being added to request logs, audit metadata, notifications, or customer timelines.

## Supplier Purchasing and Receiving

- `domains/purchasing/` owns supplier purchase orders and inbound receiving; supplier and product master data remain owned by `domains/catalog/`.
- Purchase order lifecycle is explicit: draft, submitted, approved, partially received, received, or cancelled. State transitions are dedicated commands with tenant-scoped permission checks rather than arbitrary status updates.
- Purchase order lines snapshot the product identity and supplier unit cost at creation. Costs use `Decimal` and PostgreSQL `NUMERIC(18, 2)`; browser values are never authoritative for totals.
- Purchase and receipt numbers use the existing tenant/year atomic counter. Receipt requests require a tenant-scoped idempotency key and lock the order and line before checking remaining quantity.
- Receiving calls the existing inventory receipt service in the same transaction. The receipt header, receipt line, stock movement, balance projection, audit event, and purchase-order status update commit or roll back together.
- Existing or newly created batches are accepted through the inventory boundary. Over-receipts, cross-tenant references, inactive suppliers/products, and invalid lifecycle transitions are rejected by the service layer.
- Purchasing permissions are separated into `purchasing.read`, `purchasing.manage`, and `purchasing.approve`. Owner-level access remains an RBAC assignment; there is no hidden owner flag or frontend-only authorization.

## Quality Control and Lot Release

- `domains/quality/` owns inspection records, certificate metadata, and deliberate release or rejection of inventory batches. Physical stock is retained independently from sellable stock.
- New receipts enter `quarantined`; only a controlled `under_review` workflow with at least one passed inspection can release a batch. Rejected, under-review, and expired batches are excluded from FEFO allocation while remaining traceable in inventory.
- Quality routes require tenant-scoped `quality.read`, `quality.manage`, or `quality.release` permissions. Lifecycle mutations record minimal audit events, and the backend remains the authorization source.
- Certificate uploads accept only PDF, PNG, and JPEG content after filename, size, and signature validation. Local filesystem storage is development-only; production requires durable S3-compatible storage and remains upload-disabled until configured.
- Quality APIs expose physical on-hand, quarantined, released usable, and reservation-adjusted available quantities separately. Successful responses remain resource-oriented rather than wrapped in a universal envelope.

## Current Scope

The backend currently contains application startup, health routing, configuration, database session foundation, SQLAlchemy metadata, Alembic migration wiring, tenant/user/RBAC domain foundations, password/session authentication, Redis-backed login throttling, operator provisioning foundations, and tenant-scoped pharmacy/customer, product catalog, warehouse inventory, ordering, fulfillment, logistics, invoicing, payments, and receivables APIs.

The first protected tenant administration APIs expose tenant settings, tenant-scoped users, roles, the registered permission catalog, role assignments, and read-only security audit events. The pharmaceutical workflow surface includes the tenant-scoped pharmacy/customer network, product catalog, warehouse inventory, supplier purchasing, inbound receiving, quality review and lot release, ordering, physical fulfillment, delivery planning, vehicle availability, and finance workflows. GPS, route optimization, proof of delivery files, and AI workflows remain future scope.

## Pharmacy Customer Portal

- The customer portal is a separate application surface under `/portal/*` and `/api/v1/portal/*`; it is not an alternate view of `/app/*`.
- Portal users and sessions are separate from internal staff users and sessions. Portal authorization derives from a server-resolved `PortalContext` containing tenant, pharmacy membership, and a small role-to-capability map.
- Portal routes never trust tenant, pharmacy, or customer identifiers supplied by the browser. Services scope every read and write from the authenticated membership and return customer-safe DTOs.
- Portal invitations store only a hash of a one-time expiring token. Portal cookies and CSRF tokens are distinct from internal cookies, and portal mutations require the portal CSRF boundary.
- Portal catalog availability is released, active, non-expired, reservation-adjusted stock only. Server-side pricing and order validation remain authoritative; client cart totals are previews.
- Internal notifications and portal notifications have explicit audiences and relational ownership. Internal queries exclude portal notifications, and portal queries require the exact authenticated user and pharmacy scope.
- Active pharmacies may authenticate and order. Suspended pharmacies retain permitted history access but cannot place new orders. Inactive pharmacies cannot establish portal sessions; historical records remain retained.
- Portal onboarding uses one-time hashed invitation tokens. Owners may regenerate or revoke invitations and revoke member sessions without CLI access; manual link sharing works when no email provider is configured. Email delivery is a provider-neutral boundary for a future SMTP or transactional adapter.
- Portal password changes retain the current session and revoke other portal sessions. Password reset tokens are random, hashed, expiring, one-time records and are never returned by public reset requests or written to logs.
- Customer order status is a translation layer over internal order, fulfillment, delivery, invoice, and payment state. Portal timelines contain only real persisted timestamps, and portal notifications use deterministic tenant-scoped event keys plus a customer-safe allowlist.
- Reorder is a read/review operation: current product status, released availability, and effective price are revalidated server-side; historical order prices are never reused. Suspended pharmacies retain history, invoices, and deliveries but cannot order.
- Portal finance and delivery views expose only issued invoice snapshots, derived outstanding balances, payment applications, and customer-safe delivery timestamps. Internal routes, staff metadata, warehouse details, and audit events remain outside the portal boundary.

## Management Intelligence and Notifications

- `domains/intelligence/` contains read-only query services over operational tables. It does not duplicate order, stock, quality, finance, or logistics state into unsafe denormalized writes.
- Intelligence queries always scope by the authenticated tenant, use UTC-bounded date ranges (maximum 366 days), and preserve PostgreSQL `NUMERIC` values as Python `Decimal` values. The API uses precise labels such as confirmed order value, issued invoice value, and payments received; none is presented as generic revenue.
- Inventory metrics distinguish physical units, sellable released units, active reservations, quarantined units, and rejected units. Expired, quarantined, under-review, and rejected stock never contributes to sellable or FEFO availability. Low-stock thresholds remain deferred because no tenant/warehouse reorder policy exists yet.
- The management overview uses current operational records for customer, inventory, quality, purchasing, and logistics snapshots, and selected UTC windows for activity metrics. Empty results are shown as empty, never as seeded/demo values.
- `application_events` and `notifications` form a PostgreSQL transactional event foundation. Notification creation is server-side, title/message fields are bounded, metadata is scalar and minimal, and deterministic tenant-scoped keys prevent duplicate unread alerts.
- Notification visibility is permission-gated (`notifications.read`) and tenant-scoped; mutation uses `notifications.manage`. A notification cannot be used as a side channel for an entity the actor cannot otherwise access. Event consumers and external brokers are deferred until actual scale requires them.
- The production frontend uses the same-origin `/api` boundary for authenticated browser calls. Durable document storage remains separately configured and certificate uploads remain disabled when no production adapter is configured.

## Phase 47 Product UX Conventions

- The frontend shells describe user work: the internal workspace prioritizes dashboard, orders, customers, products, inventory, purchasing, deliveries, finance, quality, and analytics; pharmacy, professional, institutional, and consumer navigation remain separate surfaces.
- Interface vocabulary, status labels, loading states, empty states, errors, confirmations, and notifications are localized through the UI translation layer. Stored product, customer, facility, patient, and free-text values remain unchanged.
- Successful responses remain resource-oriented. Reports and exports must be truthful about backend availability; a disabled or unavailable export is not represented as a completed download.
- Request correlation and privacy-safe request logging remain backend concerns. Frontend error states may provide recovery actions but must not display raw server exceptions or sensitive response payloads.
- The existing branded emerald sidebar is retained across authorized workspace shells. Dark mode uses neutral near-black surfaces; theme and language preferences are client UI settings and do not change authorization or workspace selection.

## Migration Drift Resolution

- Phase 47 identified two real model/migration gaps, rather than harmless metadata representation drift: the institutional commercial account model declared `uq_institution_commercial_account_tenant_id`, and the retail closing model declared a direct tenant foreign key that were absent from migrations through `0033`.
- Migration `0034_reconcile_model_constraints` adds only those additive constraints. A fresh PostgreSQL database upgraded through `0034` passes `alembic check`; no production schema is edited manually.

## Customer Segments, Entitlements, and Returns

- `CustomerWorkspace` is the additive organization boundary for pharmacy, medical practice, clinic, and hospital segments. Existing pharmacy, order, invoice, delivery, and portal foreign keys remain unchanged during this transition.
- `PortalUser` is a person identity. Existing `PharmacyMembership` remains compatible with the pharmacy portal, while generic `WorkspaceMembership` provides a future workspace membership boundary without duplicating people.
- Feature entitlements are evaluated server-side. Automatic rules use fulfilled order count or fulfilled order value; submitted and cancelled orders never unlock features. Tenant owners can manually grant or revoke access, and feature-gated business services must enforce the same decision rather than trusting the frontend.
- Pharmacy management, inventory, and reorder are the first configurable feature codes. Medical-practice, clinic, hospital, virtual-pharmacy, and rare-medicine workflows remain future modules and must pass a clinical/regulatory boundary review before implementation.
- Order cancellation is idempotent for reserved-only orders and releases reservations without increasing physical stock. Orders with fulfillment or non-draft invoice history require a controlled reversal or credit workflow.
- Customer medicine returns follow requested, authorized, received, quarantined, restock-approved, or rejected states. Receipt stock enters a dedicated returns/quarantine location with zero sellable quantity; only an explicit quality-approved release of an active, released, non-expired batch can restock it. Return movements are append-only stock-ledger entries and never rewrite finance history.
- Portal return messages are customer-safe and portal-scoped. Internal return APIs require tenant permissions, and each state transition is auditable. Return handling is operational quality control, not a clinical record or diagnosis workflow.

## Pharmacy Management Suite

- `domains/pharmacy_inventory/` owns pharmacy-private products, batches, balances, receipts, reorder policies, expiry settings, conditions, and the immutable pharmacy stock movement ledger.
- Pharmacy stock is deliberately separate from distributor `domains/inventory/` tables. Every private record carries both tenant and pharmacy ownership; no warehouse/location fields or distributor cost data are exposed through the portal management API.
- Stock inputs and outputs are transactional service operations. FEFO output locks eligible pharmacy batch balances in expiry order, rejects negative stock, and appends a movement record in the same PostgreSQL transaction. Opening stock is a typed receipt, not a balance edit.
- Delivered-order import uses the delivered fulfillment ID as a deterministic idempotency key. Repeating an import returns the existing receipt and cannot duplicate stock.
- Expiry is derived from batch dates and configurable pharmacy warning days. Expired quantity is excluded from usable stock until an explicit `expired` disposal movement. Low-stock and out-of-stock conditions are stored as state, so one active condition produces one portal notification and a later alert requires recovery first.
- `pharmacy.management`, `pharmacy.inventory`, and `pharmacy.reorder` are server-side entitlements. Portal roles receive read, reorder, or management capabilities independently; a locked feature is never self-unlocked by the frontend.
- Management reads are bounded, search is server-side, and logs/notifications must not copy product, batch, health, customer, or financial payloads. CSV export and automatic purchase submission remain deferred until their privacy and operational controls are reviewed.

## Doctor and Medical Practice Workspace

- The professional surface is separate from both the internal `/app/*` console and pharmacy `/portal/*` portal. It uses `PortalUser` as person identity and `WorkspaceMembership` for active, tenant-scoped medical-practice access; there is no separate tenant model.
- Professional roles are `practice_admin`, `doctor`, and `assistant`. Membership administration is separate from clinical permissions, and assistants cannot issue prescriptions. All patient, encounter, condition, allergy, medication, and prescription queries carry tenant and workspace predicates.
- `professional_profiles` stores the clinician profile, while `professional_patients`, encounters, longitudinal patient context, and prescription lines form the clinical record. Issued prescriptions are immutable state transitions; printing is generated locally from escaped, server-authorized data and no external AI or PDF service is used.
- Clinical data is not copied to request logs, analytics, notifications, or equipment records. Clinical audit events retain action and target identifiers only. Hard deletes are not exposed; correction and lifecycle changes remain auditable.
- Medicine search is informational. Pharmacy locator results expose only active pharmacies with explicitly opted-in market availability and non-expired usable stock; exact quantities, private pharmacy inventory, and distributor data remain hidden.
- Medical equipment is a separate customer-safe commercial domain. Catalog entries, quotations, Decimal totals, delivery/install/commission milestones, commissioned assets, and support tickets never reuse pharmaceutical product or pharmacy-stock tables. Owner-side actions are required for quotation, milestone, and asset lifecycle changes.
- Professional APIs are intentionally modular-monolith routes over application services. External identity, email delivery, AI, and document storage remain replaceable future boundaries; no provider SDK or external clinical integration is introduced here.

## Hospital and Clinic Institutional Workspace

- `domains/institutional/` owns clinic and hospital governance, department memberships, care assignments, episodes, referrals, institution-owned inventory, and procurement approvals. It reuses shared workspace identity/session primitives and the Phase 35 patient, encounter, prescription, and equipment records.
- Individual institutional roles map to explicit capabilities. `facility_admin` is operational and does not automatically receive patient history, clinical notes, or prescribing. Clinical reads require an active care assignment, an active department membership for an open episode, or medical-director oversight.
- Institution inventory has independent items, locations, batches, balances, reorder policies, and append-only movements. It never mutates distributor inventory or pharmacy-private inventory. Procurement requests remain internal until a future, reviewed external-order adapter exists.
- `institution.*` organization entitlements and member capabilities are separate controls. Country, currency, language, tax, address, and regulatory variations remain configurable/reference data. Notifications and audit reads must preserve workspace and permission scope and must not copy clinical payloads.

## Institutional Commercial Workflows

- Institutional commercial ordering is an additive customer-workspace extension of shared sales orders, fulfillment, deliveries, invoices, and payments. Pharmacy rows retain pharmacy ownership; every shared commercial record has exactly one customer owner.
- The customer flow is approved procurement request -> server-priced order -> confirmation -> one or more partial fulfillments -> delivery -> institutional receipt -> institution inventory -> invoice -> payment. Equipment remains a separate quote and asset domain.
- The institutional catalog exposes only eligible active products, released non-expired distributor availability, and customer-safe pricing. Price precedence is customer contract price, assigned effective-dated price list, then standard tenant price. Client-supplied prices are not accepted.
- Credit limits use outstanding issued invoice balances plus confirmed or fulfilled uninvoiced order value. Account status, payment terms, credit limits, and holds are controlled by explicit commercial capabilities; clinical roles do not receive finance access.
- Procurement conversion and receipt creation are idempotent through unique source/fulfillment keys. Partial receipt quantity is recorded once, damaged or non-released stock is quarantined, and receipt never decrements distributor stock a second time.
- Institutional notifications are workspace-scoped, permission-filtered, and re-authorize their destination resource. Messages contain customer-safe lifecycle text only; costs, margins, supplier data, credit-sensitive detail, and clinical data stay out of notifications and logs.

## Virtual Pharmacy and Rare Medicine Marketplace

- The consumer marketplace is a separate `/market/*` and `/api/v1/market/*` surface. Consumer identities and opaque sessions use dedicated records and cookies; they are never treated as internal, pharmacy-portal, professional, or institutional accounts.
- Marketplace participation is opt-in per pharmacy and per product. Public reads expose only approved product facts, pharmacy contact/location fields, channel policy, and availability state; private inventory, batches, expiry, suppliers, cost, and exact internal stock are excluded.
- Availability is derived from active pharmacy-private stock that is positive, non-expired, and non-disposed, less active marketplace reservations. Reservations are locked records and do not decrement physical balances until pharmacy fulfillment.
- Pickup and pharmacy-managed delivery are explicit reservation modes. Delivery addresses are stored only on the consumer reservation boundary and are not placed in ordinary request logs or pharmacy notifications.
- Rare requests route only minimal requested medicine and geographic information to eligible opted-in pharmacies. Offers use server-side `Decimal` retail pricing and explicit information-only, request-allowed, prescription-required, or disabled policies; no diagnosis, substitution, OCR, or AI recommendation is part of this boundary.
- Fulfillment delegates to the existing pharmacy FEFO stock-output service and is guarded for idempotency. Consumer notifications are a separate audience with protected ownership checks and generic status messages.

## Pharmacy POS and Retail Operations

- `domains/pharmacy_pos/` owns walk-in retail sales, payments, pharmacy-scoped sale numbering, daily closing, receipts, and retail reporting. It never writes distributor or institutional inventory.
- POS search exposes only active pharmacy-private products with positive, non-expired, non-disposed stock. The server reads the current pharmacy retail price; client totals and client-supplied prices are never authoritative.
- Sale completion is one PostgreSQL transaction: scoped product validation, authoritative price snapshots, deterministic FEFO balance locks, multi-batch allocations, linked `SALE` movements, a single payment, low-stock condition refresh, and completion. An idempotency key prevents sequential retries from creating another sale.
- Retail lines retain product and price snapshots. Acquisition cost is private and nullable; gross margin is unavailable when any allocated batch lacks cost, never fabricated as zero. Retail sales remain separate from distributor accounts receivable and marketplace consumer records.
- Voids require the `pos.void` capability and a reason. Original movements remain append-only; a compensating movement restores the original batch balance for an administrative void. Medicine returns remain a separate controlled quarantine workflow and are never automatically restocked by POS.
- Pharmacy admins receive retail configuration, discount, void, closing, and report capabilities. Cashiers receive POS read/sell plus explicitly scoped return-request and count-read capabilities; they cannot adjust stock, change prices, view costs/margins, void sales, restock returns, or close a day. Capabilities are enforced server-side.
- Daily closing is unique per pharmacy/business date and records derived tender expectations plus optional counted cash and variance. Reports are pharmacy-private and do not feed distributor wholesale finance.
- Marketplace fulfillment now creates one linked `RetailSale` with `source=marketplace` through the same FEFO allocator as walk-in POS. The linked sale owns the single `SALE` movement, and the reservation keeps its fulfillment linkage, so reporting includes marketplace retail without a second deduction.
- Retail intelligence is pharmacy-private and read-only over authoritative retail, payment, batch, movement, and count records. It distinguishes known-cost valuation, expired exposure, recorded expiry/damage loss, and incomplete cost coverage; missing cost is never treated as zero.
- Returns are immutable records linked to the original sale and line. Medicines enter quarantine first; only an authorized restock action against an active, non-expired batch creates an adjustment-in movement. Stock counts preserve a start snapshot and complete under row locks by applying adjustment movements against the locked live balance, without rewriting history.
- `/api/v1/portal/manage/intelligence`, `/counts`, and `/returns` are capability-gated pharmacy routes. Date windows are server-bounded, reorder suggestions are deterministic and review-only, and distributor cart actions re-enter the authoritative catalog workflow rather than placing an order automatically.
- Audit events record retail lifecycle actions with minimal identifiers. Request logs, notifications, receipts, and portal DTOs must not expose acquisition costs, margin, customer PII, or health data.

## Product surface boundaries

MedixOS is a modular monolith with separate public, internal distributor, pharmacy, professional, institutional, and consumer marketplace surfaces. The public website at `/` and access gateway at `/login` are presentation routes only. `/app/login` is the internal staff sign-in surface; `/market/register` is the only public self-registration path and creates a consumer marketplace identity.

Routes must use React Router navigation for internal destinations so a click does not perform a document reload. `Link`/`NavLink` targets must resolve to a route that is intentionally public or protected. A pharmacy business record, a user, a consumer, a tenant, and a workspace are distinct concepts and should not be collapsed in copy or authorization.

Contact forms must not claim delivery without a configured persistence/delivery endpoint. The current public contact form records no message and explicitly reports that no message was sent. Future contact delivery must be reviewed for retention, privacy, abuse controls, and operator ownership.
