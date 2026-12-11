# What the backend has that nothing surfaces

Audit of nine domain packages in `apps/api/app/domains/` that no screen
uses, or uses only in part. Written on 11 December 2026, against `main` at
`8c02e91`. Nothing was built or fixed for this document.

## How each question was answered

- **HTTP routes**: read from the router modules in `app/api/v1/` and from
  the generated OpenAPI document.
- **Tests**: read from `apps/api/tests/`. "Unit only" means the tests use
  fakes or check models and schemas; none of them run SQL against
  PostgreSQL.
- **Reachable from a screen**: every API path called in `apps/web/src`
  (outside tests and generated types) was listed and matched against the
  domain's paths.
- **Columns exist**: every domain's models are imported in
  `app/db/metadata.py`, and `alembic check` reports no drift after
  migrating a fresh database. So every column a model maps exists in the
  schema.
- **Does it run**: a fresh database was migrated, `medixos_app` created,
  the demo depot seeded, and the API started connected as `medixos_app`.
  Every `GET` route of these nine domains was then called, signed in as the
  demo administrator or as the demo pharmacy. Write routes were not called,
  except the invitation flow under "Found on the way".
- **Static types**: `mypy` over the nine packages. Most of its 15 findings
  are typing noise. The two that matter are named below.

## Summary

| Domain | Routes | Tests | Screen | GET routes against real data |
|---|---|---|---|---|
| recalls | 13 (11 staff, 2 portal) | 5, unit only | none | all 200 |
| returns | 6 staff, 2 portal | 7 shared with segments, unit only | none | all 200 |
| supplier_quality | 15 staff | 5, unit only | none | all 200 |
| customer_segments | 4 staff (the portal reads it through `/portal/manage/access`) | 7 shared with returns, unit only | none | **1 of 2 fails** |
| pharmacy_pos | 10 portal | 4, unit only | none | all 200 |
| pharmacy_inventory | 15 portal plus counts | 6, unit only | none | **1 of 11 fails** |
| pharmacy_intelligence | 6 portal | 7 shared with POS, unit only | none | all 200 |
| intelligence | 6 staff | 2, unit only | owner page uses 2 of 6 | all 200 |
| communications | none of its own; 3 under `/admin/system` | 9 shared, unit only | none | all 200 |

None of the nine has a test that runs against PostgreSQL. A 200 on an empty
list proves the query runs under row-level security. It does not prove the
write paths work.

## Domain by domain

### recalls

Opening a recall case, attaching batches, review, activation, tracing a
batch to the pharmacies that received it, recall returns, the finance
reconciliation that must happen before closure, and closure. Pharmacies
see their recalls and acknowledge them at `/portal/recalls`.

The batch trace answers on real data: for a seeded amoxicillin lot it
returns the product and where the lot went. Nothing in the interface calls
any of it. `docs/MEDIXOS_RECALL_WORKFLOW.md` describes the intended flow.

This looks finished and unsurfaced. Before building a screen, run the case
lifecycle once against PostgreSQL, since no test does.

### returns

Customer returns: a pharmacy requests one from the portal, and the depot
authorises, receives into quarantine, approves restock or rejects it.

**Dead branch that would crash:** when a return belongs to a customer
workspace rather than a pharmacy, `ReturnsService._notify_owner` calls
`NotificationService.emit_portal_for_institution`, which does not exist.
Authorising, restocking or rejecting such a return would raise
`AttributeError`. Nothing creates such returns today, because the
institution side was cut in Stage 0. Pharmacy returns take the other
branch and are not affected. The branch, the `INSTITUTION_RETURN_*` audit
codes and the `institution.commercial.orders.read` permission it checks are
leftovers of the same cut.

### supplier_quality

Supplier dispositions, supplier returns (review, approve, dispatch, close)
and supplier claims (submit, acknowledge, resolve). All three lists answer
on real data. No screen. Described in
`docs/MEDIXOS_SUPPLIER_QUALITY_RETURN_WORKFLOW.md`.

Looks finished and unsurfaced, with the same caveat as recalls: no test
runs it against PostgreSQL.

### customer_segments

Customer workspaces and feature entitlements: which features a pharmacy's
workspace may use, and the depot's rule for each.

**Fails on real data:** `GET /pharmacies/{id}/workspace` returns 500.
`WorkspaceRead` has no `from_attributes=True`, so validating the ORM object
raises a Pydantic `ValidationError`. `GET /pharmacies/{id}/features`, which
reads the same workspace, returns 200.

The model still lists `INSTITUTION_FEATURE_CODES` (`institution.clinical`,
`institution.departments`, `institution.inventory` and others), and the
workspace check constraint still allows `medical_practice`, `clinic` and
`hospital`. Those belong to the cut institution and professional
workspaces.

The portal gates pharmacy management on these entitlements, so this domain
is in use indirectly even without a screen.

### pharmacy_pos

A point of sale for the pharmacy's own retail counter: product search,
sales, voids, the day's summary, closing preview and closing, per-product
retail price, and receipts. All `GET` routes answer, empty because nothing
has been sold. No screen.

This is the pharmacy's own retail business, separate from the depot's
wholesale finance. Worth deciding whether it belongs in the product at all
before it is surfaced. It is the furthest of the nine from what a depot
needs.

### pharmacy_inventory

The pharmacy's private stock: products, stock in and out, adjustments,
importing a depot delivery into the pharmacy's stock, expiry, movements,
reorder points, settings, and physical counts.

**Fails on real data:** `GET /portal/manage/settings` returns 500.
`PharmacyInventorySettingsRead` has no `from_attributes=True`, the same
fault as `WorkspaceRead`. The other ten `GET` routes return 200.

`mypy` also flags `service.py:290`: a stock input can be built with no
expiry date where the schema requires one. Worth checking when this is
surfaced.

### pharmacy_intelligence

Retail figures for the pharmacy: today's sales, sales and margin over a
period, stock value, expiry and damage losses, reorder suggestions. All
answer, with zeros, because they are computed from POS sales and private
stock, and neither has data. No screen.

It depends entirely on `pharmacy_pos` and `pharmacy_inventory`. It has no
value until those are in use.

### intelligence

Depot management figures: overview, inventory, products, pharmacies,
finance and quality, over a date range. All six answer on real data. The
inventory endpoint gives the same 960 sellable out of 2,236 physical units
that the owner page shows.

The owner page calls `overview` and `products`. `inventory`, `pharmacies`,
`finance` and `quality` are built, answer correctly on the demo depot, and
are not shown anywhere.

`mypy` flags `service.py:417` (`ordering.desc()` on a value typed as
`object`). The products endpoint that runs this line answers correctly, so
this is a typing fault, not a runtime one.

### communications

An outbox for outgoing email: enqueue, a lease-based worker
(`python -m app.workers.communications`), retries, statistics, and the
`cleanup-communications` CLI command. It has no routes of its own. The
administrator sees its state at `/admin/system/status` and
`/admin/system/communications`, and can retry a delivery. Both answer.

The email provider is disabled by default, so nothing is sent. Its only
callers are portal invitations and portal password resets, which are
broken for another reason. See below.

## Found on the way: a pharmacy cannot activate an account

This is in the `portal` domain, not one of the nine. It bears directly on
putting the first real pharmacies on the system.

The depot creates an invitation with
`POST /pharmacies/{id}/portal-access/invitations`, which works and returns
an activation link. The link cannot be used:

- `GET /portal/invitations/{token}` answers `"status": "invalid"` for an
  invitation created a second earlier.
- `POST /portal/activate` with that token answers 404.
- `POST /portal/password/reset/request` for the demo pharmacy's own email
  answers 202 and creates no reset token.

Each of these looks up a row (`portal_invitations` or `portal_users`) by
token or email before any tenant is known. Under row-level security, with
no tenant bound, the row is invisible. This is the same fault already
fixed for portal login, where the lookup has to run cross-tenant because
it is what works out the tenant. The invitation row was confirmed present
when queried as the owner.

There is also no screen on either side. The depot has nowhere to create an
invitation, and the pharmacy has no activation page. Today the only way to
give a pharmacy an account is the seed script.

## Smaller things noticed

- `GET /notifications` returns 24 unread notifications for the demo
  administrator. No staff screen shows them, and the bell in the portal
  header is a button with no handler.
- `X-Institution-Workspace-ID` is still listed among the allowed CORS
  headers in `app/main.py`.

## Suggested order, if any of this is surfaced

1. Fix the invitation, activation and password reset lookups, then give
   them screens. Without them no real pharmacy can sign in.
2. Fix the two missing `from_attributes` before anything calls those
   routes.
3. Recalls and supplier quality look finished. Run each lifecycle once
   against PostgreSQL before deciding on a screen.
4. Decide whether the pharmacy's own retail side (POS, private stock,
   retail intelligence) belongs in a product for depots.
