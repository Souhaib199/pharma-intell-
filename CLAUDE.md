# Working on MedixOS

A pharmaceutical distribution platform for one country, Algeria, built for
two real wholesalers: **AT PHARM** and **IMLAB**. It is not a generic ERP
and should not grow into one. Everything in it exists because a depot, a
pharmacist or an inspector needs it.

Read this before changing anything. The rules below were each learned by
something breaking.

---

## The spine: three gates

Stock is sellable only when all three have passed:

1. **Received** into the building.
2. **Released** by the quality pharmacist.
3. **Put away** somewhere whose storage conditions suit the product.

`inventory_balances.available_quantity` encodes all three. A lot that is
released but still standing on the dock is **zero** available, and the
pharmacy catalogue must offer zero.

Never compute sellability any other way, and never from
`inventory_balances.quantity`, which is physical stock.

---

## Non-negotiables

### Connect as `medixos_app`, never the database owner

A superuser connection bypasses every row-level-security policy while
looking perfectly healthy. Four tenant-isolation bugs in this codebase
were invisible until the suite was run as the restricted role: staff
could not sign in, the portal session could not be written, every portal
read returned nothing, and provisioning a new tenant was refused.

```sh
DATABASE_URL="postgresql+asyncpg://medixos_app:<pw>@localhost:5432/<db>" python -m pytest
```

`scripts/bootstrap_app_role.sql` creates the role NOSUPERUSER NOBYPASSRLS.

### Every new table carries `tenant_id` and an RLS policy

ENABLE **and** FORCE, filtering on `current_setting('app.current_tenant',
true)` with a NULLIF so an unset setting fails closed rather than open.
`tests/test_rls.py` fails if a table drifts out of coverage.

The only tables deliberately global are in `GLOBAL_TABLES`
(`app/db/tenancy.py`): `alembic_version`, `tenants`, `permissions`,
`role_permissions`, `auth_sessions`, `user_credentials`,
`user_mfa_secrets`, `user_mfa_recovery_codes`. Note what is **not** there:
`users`, `portal_users` and `portal_sessions` all carry policies.

Cross-tenant work uses `platform_scope`; single-tenant work uses
`tenant_scope`. A request binds its tenant through `bind_request_tenant`
**and** `set_tenant` — binding one without the other is how the portal
went dark.

### One implementation of a rule

The sellability gate, the regulated margin ceilings and the supplier
invoice checks each once had a second copy in the browser. All three were
deleted. A rule that decides whether insulin reaches a dry aisle must not
have a copy that nobody tests. If the frontend needs a decision, ask the
API for it.

### Do not invent what the data cannot support

Deleted from this codebase for this reason: warehouse "free slots" (no
capacity column exists), an owner dashboard showing revenue, margin,
receivables and a staff league table (all fabricated), catalogue filters
for therapeutic class and reimbursable status (no such columns).

Where a figure is unknown, the screen says so or shows an empty panel with
a reason. It never shows a plausible number.

---

## Algerian rules the code is bound by

- **Décret exécutif 05-468** fixes what an invoice must carry: both
  parties by name, address, RC, NIF and NIS; a precise designation and
  quantity per line; the unit price excluding tax; the total in figures
  **and in letters**.
- **Law 04-02 article 33** fines a missing or wrong NIF on either party at
  **80% of the amount that should have been invoiced**. These are the most
  expensive blank fields in the system.
- **Décret exécutif 98-44** sets regressive wholesale margin ceilings.
  One implementation, in the pricing domain.
- **TVA is not computed here.** Sources disagree on whether medicines on
  the national nomenclature are exempt under article 9 of the CTCA or
  reduced under article 23. The tenant stores one sentence written by its
  accountant (`tenants.invoice_tax_mention`) and the invoice prints it
  verbatim. The invoice schema currently enforces `grand_total = subtotal`,
  so only a zero tax can be expressed; changing that is a deliberate
  decision, not a refactor.
- Invoices **snapshot** the buyer's name, address, RC, NIF, NIS and
  taxation article at issue. A pharmacy correcting its NIF next year must
  not change the invoice it already holds.
- Demo identifiers are deliberately fake zeros. **Never** put a
  plausible-looking real NIF, NIS or RC into seed data or fixtures: it may
  belong to a real company and end up printed on an invoice.

---

## Printed documents

Rendered by the browser (`apps/web/src/features/print/`), not a
server-side PDF engine: the browser already shapes Arabic, paginates and
embeds its fonts, and it is on every machine in the depot.

- The sheet is **always `dir="ltr"`**, whatever language the interface is
  in. A French commercial document inherited the app's RTL direction once
  and printed with its columns reversed.
- Nothing prints in colour; these are photocopied. The one emphasis is the
  inverted cold-chain badge.
- A required mention with no data prints as a **ruled blank**, never as
  nothing, and the screen names what is missing before you reach the
  printer.
- Barcodes come from JsBarcode. Do not hand-roll a Code 128 encoder: one
  wrong entry in a pattern table gives a barcode that scans as a different
  lot.

---

## Interface and language

Three languages (ar, fr, en) with Arabic right-to-left. Use `<bdi>` for
inline foreign runs, `dir="auto"` on blocks of user content, `dir="ltr"`
on numerics, and logical CSS properties (`margin-inline-start`, not
`margin-left`).

Error messages travel as **stable codes**, translated in the browser.
Never ship an English sentence from the API to a screen read by
Arabic- and French-speaking staff.

---

## Verifying

All of these must pass. Backend tests run against real PostgreSQL as
`medixos_app`, never against mocks or SQLite for anything touching RLS.

```sh
# apps/api  — 600 tests
DATABASE_URL="postgresql+asyncpg://medixos_app:<pw>@localhost:5432/<db>" python -m pytest -q
ruff check app tests alembic
ruff format --check app tests alembic
python -m alembic check          # models and migrations must not drift
python -m alembic downgrade base && python -m alembic upgrade head

# apps/web  — 130 tests
npm run lint && npx tsc --noEmit && npm test && npm run build
npm run api:types:check          # generated types in step with the API
```

`./scripts/start.sh` stands the whole thing up on a laptop with no Docker.
It is safe to repeat.

---

## Commits

Write what was learned, not what was typed. A reader six months from now
needs to know **why** a line is the way it is — the defect it fixes, the
rule it obeys, the thing that broke. Subject lines are lowercase,
`type(scope): what changed`.

End every commit message with:

```
Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
Claude-Session: <session url>
```

---

## Where things are

```
apps/api/app/domains/     one package per domain; models, schemas, service
apps/api/app/api/v1/      HTTP surface, one module per domain
apps/api/app/db/tenancy.py   RLS scopes — read before touching the database
apps/api/alembic/versions/   migrations; prose docstrings explaining why
apps/api/scripts/seed_demo.py  the demo depot, idempotent
apps/web/src/features/    one folder per screen, with its adapters and tests
apps/web/src/lib/api/     client and generated OpenAPI types
docs/                     workflow and architecture notes
```

Adapters (`features/*/adapters.ts`) exist because API decimals arrive as
strings and unknown enum values must narrow safely — an unknown action
severity sorts as `critical`, never to the bottom of the queue.
