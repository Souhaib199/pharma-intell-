"""Give every existing company the standard distributor roles, once.

Companies were created with a single administrator role. The standard roles
(owner, pharmacist, comptable, order desk, warehouse, auditor) were written
in code but never given to anyone, so an administrator could only hand a
colleague a job by building each role and its permissions by hand. New
companies now get them when they are created; this does the same, once, for
the companies that already exist.

A company's roles are its own. A template role is added only where the
company has no role with that key or that name, so a role built or edited by
hand is never changed or duplicated, and running this twice adds nothing.

The roles are copied here rather than imported from the application, so that
this migration keeps meaning what it meant on the day it ran even after the
templates change.

Revision ID: 0018_standard_roles
Revises: 0017_pricing_policy
Create Date: 2026-12-12 12:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from alembic import op

revision: str = "0018_standard_roles"
down_revision: str | Sequence[str] | None = "0017_pricing_policy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (key, name, description, permission codes) as of this revision.
ROLES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "owner",
        "Propriétaire / Direction",
        "Sees every record in the tenant and approves what others raise. Not a pharmacist: cannot release a batch or close a recall.",
        (
            "actions.create",
            "actions.read",
            "actions.review",
            "audit.read",
            "commercial.accounts.read",
            "commercial.credit.read",
            "commercial.credit_notes.read",
            "commercial.pricing.manage",
            "commercial.pricing.read",
            "commercial.returns.read",
            "deliveries.read",
            "entitlements.manage",
            "entitlements.read",
            "finance.credit_control.override",
            "finance.credit_control.read",
            "finance.credit_control.terms",
            "finance.receivables.read",
            "fulfillment.read",
            "intelligence.read",
            "inventory.read",
            "invoices.read",
            "notifications.read",
            "orders.read",
            "payments.read",
            "pharmacies.manage",
            "pharmacies.read",
            "portal.access.manage",
            "pricing.manage",
            "pricing.read",
            "products.manage",
            "products.read",
            "purchasing.approve",
            "purchasing.read",
            "quality.read",
            "quality.recall.activate",
            "quality.recall.create",
            "quality.recall.read",
            "quality.supplier_claim.read",
            "quality.supplier_return.approve",
            "quality.supplier_return.read",
            "receivables.read",
            "returns.read",
            "roles.manage",
            "roles.read",
            "suppliers.manage",
            "suppliers.read",
            "tenant.manage",
            "tenant.read",
            "users.manage",
            "users.read",
            "vehicles.manage",
            "vehicles.read",
            "warehouses.manage",
            "warehouses.read",
        ),
    ),
    (
        "quality_pharmacist",
        "Pharmacien directeur technique",
        "The licensed pharmacist. The only role that can release a batch into sellable stock, close a recall, or sign a quality decision.",
        (
            "actions.create",
            "actions.read",
            "actions.review",
            "actions.work",
            "audit.read",
            "inventory.read",
            "products.read",
            "quality.manage",
            "quality.read",
            "quality.recall.close",
            "quality.recall.contact",
            "quality.recall.read",
            "quality.recall.receive_return",
            "quality.recall.review",
            "quality.release",
            "quality.supplier_claim.create",
            "quality.supplier_claim.read",
            "quality.supplier_claim.resolve",
            "quality.supplier_return.read",
            "quality.supplier_return.review",
            "suppliers.read",
            "warehouses.read",
        ),
    ),
    (
        "comptable",
        "Comptable",
        "Orders from the supplier, records what the bank receives, and pays the supplier. Raises purchase orders but does not approve them: the owner does.",
        (
            "actions.create",
            "actions.read",
            "actions.review",
            "actions.work",
            "audit.read",
            "commercial.credit_notes.manage",
            "commercial.credit_notes.read",
            "commercial.returns.read",
            "deliveries.read",
            "finance.credit_control.contact",
            "finance.credit_control.read",
            "finance.receivables.read",
            "inventory.read",
            "invoices.manage",
            "invoices.read",
            "orders.read",
            "payments.manage",
            "payments.read",
            "pharmacies.read",
            "pricing.read",
            "products.read",
            "purchasing.manage",
            "purchasing.read",
            "receivables.read",
            "suppliers.manage",
            "suppliers.read",
            "warehouses.read",
        ),
    ),
    (
        "order_desk",
        "Service commercial / Téléphone",
        "Takes telephone orders, helps pharmacies use the portal, checks that what was ordered matches what shipped, and raises Actions when it does not.",
        (
            "actions.create",
            "actions.read",
            "actions.work",
            "commercial.pricing.read",
            "commercial.returns.read",
            "deliveries.read",
            "finance.credit_control.read",
            "fulfillment.read",
            "inventory.read",
            "invoices.read",
            "notifications.manage",
            "notifications.read",
            "orders.manage",
            "orders.read",
            "pharmacies.read",
            "portal.access.manage",
            "pricing.read",
            "products.read",
            "returns.manage",
            "returns.read",
        ),
    ),
    (
        "warehouse",
        "Magasinier",
        "Receives, scans, puts away, picks and loads. Records storage conditions, which is what drives the margin increments.",
        (
            "actions.create",
            "actions.read",
            "actions.work",
            "deliveries.read",
            "fulfillment.manage",
            "fulfillment.read",
            "inventory.manage",
            "inventory.read",
            "products.read",
            "purchasing.read",
            "quality.read",
            "warehouses.read",
        ),
    ),
    (
        "auditor",
        "Auditeur",
        "Reads everything, including the audit trail. Changes nothing.",
        (
            "actions.read",
            "audit.read",
            "commercial.accounts.read",
            "commercial.credit.read",
            "commercial.credit_notes.read",
            "commercial.pricing.read",
            "commercial.returns.read",
            "deliveries.read",
            "entitlements.read",
            "finance.credit_control.read",
            "finance.receivables.read",
            "fulfillment.read",
            "intelligence.read",
            "inventory.read",
            "invoices.read",
            "notifications.read",
            "orders.read",
            "payments.read",
            "pharmacies.read",
            "pricing.read",
            "products.read",
            "purchasing.read",
            "quality.read",
            "quality.recall.read",
            "quality.supplier_claim.read",
            "quality.supplier_return.read",
            "receivables.read",
            "returns.read",
            "roles.read",
            "suppliers.read",
            "tenant.read",
            "users.read",
            "vehicles.read",
            "warehouses.read",
        ),
    ),
)

PERMISSION_DESCRIPTIONS: dict[str, str] = {
    "actions.create": "Raise an action manually, such as a reported error.",
    "actions.read": "Read the action queue and its history.",
    "actions.review": "Close, reject, reopen, or excuse delay on an action raised to someone else.",
    "actions.work": "Acknowledge, work, evidence, and submit an action for review.",
    "audit.read": "Read security audit events in the current tenant.",
    "commercial.accounts.read": "Read commercial customer accounts.",
    "commercial.credit.read": "Read commercial customer credit standing.",
    "commercial.credit_notes.manage": "Issue and settle credit notes for customers.",
    "commercial.credit_notes.read": "Read credit notes issued to customers.",
    "commercial.pricing.manage": "Manage negotiated commercial price lists.",
    "commercial.pricing.read": "Read negotiated commercial price lists.",
    "commercial.returns.read": "Read returns raised by commercial accounts.",
    "deliveries.read": "Read tenant delivery plans and status.",
    "entitlements.manage": "Manage workspace feature rules and overrides.",
    "entitlements.read": "Read workspace feature entitlements.",
    "finance.credit_control.contact": "Record customer payment contacts.",
    "finance.credit_control.override": "Authorize an order override during a credit hold.",
    "finance.credit_control.read": "Read customer credit-control state.",
    "finance.credit_control.terms": "Manage customer and tenant payment terms.",
    "finance.receivables.read": "Read finance receivables and aging.",
    "fulfillment.manage": "Prepare and complete allocated order fulfillment.",
    "fulfillment.read": "Read order fulfillment and stock preparation.",
    "intelligence.read": "Read tenant-scoped management intelligence.",
    "inventory.manage": "Receive and transfer stock in the current tenant.",
    "inventory.read": "Read stock balances, batches, and movements in the current tenant.",
    "invoices.manage": "Create, issue, and void tenant invoices.",
    "invoices.read": "Read tenant invoices and invoice balances.",
    "notifications.manage": "Manage tenant-scoped notification state.",
    "notifications.read": "Read tenant-scoped operational notifications.",
    "orders.manage": "Create, manage, and allocate pharmacy orders.",
    "orders.read": "Read pharmacy orders and reservations.",
    "payments.manage": "Record payments and allocate them to invoices.",
    "payments.read": "Read tenant payments and allocations.",
    "pharmacies.manage": "Create and manage pharmacies in the current tenant.",
    "pharmacies.read": "Read pharmacies in the current tenant.",
    "portal.access.manage": "Manage pharmacy customer portal access.",
    "pricing.manage": "Create and manage tenant product prices.",
    "pricing.read": "Read tenant product prices.",
    "products.manage": "Create and manage products and manufacturers in the current tenant.",
    "products.read": "Read products and manufacturers in the current tenant.",
    "purchasing.approve": "Approve submitted purchase orders.",
    "purchasing.manage": "Create purchase orders and receive stock.",
    "purchasing.read": "Read tenant purchase orders and inbound receipts.",
    "quality.manage": "Create and complete quality inspections and manage certificate metadata.",
    "quality.read": "Read batch quality states, inspections, and certificates.",
    "quality.recall.activate": "Activate recalls and block affected batches.",
    "quality.recall.close": "Close recall cases with reconciliation evidence.",
    "quality.recall.contact": "Record recall contact and acknowledgement.",
    "quality.recall.create": "Create recall cases and scope affected batches.",
    "quality.recall.read": "Read medicine recall cases and batch traceability.",
    "quality.recall.receive_return": "Receive recalled medicine into quarantine.",
    "quality.recall.review": "Review recall scope before activation.",
    "quality.release": "Release or reject batches after quality review.",
    "quality.supplier_claim.create": "Open supplier quality claims.",
    "quality.supplier_claim.read": "Read supplier quality claims.",
    "quality.supplier_claim.resolve": "Resolve supplier claims and link replacements.",
    "quality.supplier_return.approve": "Approve supplier quality returns before dispatch.",
    "quality.supplier_return.read": "Read supplier quality returns.",
    "quality.supplier_return.review": "Review supplier quality return evidence.",
    "receivables.read": "Read tenant receivables summaries and balances.",
    "returns.manage": "Authorize, receive, and resolve customer returns.",
    "returns.read": "Read customer returns in the current tenant.",
    "roles.manage": "Create and manage roles in the current tenant.",
    "roles.read": "Read roles and permissions in the current tenant.",
    "suppliers.manage": "Create and manage suppliers in the current tenant.",
    "suppliers.read": "Read suppliers in the current tenant.",
    "tenant.manage": "Update the current tenant configuration.",
    "tenant.read": "Read the current tenant configuration.",
    "users.manage": "Create and manage users in the current tenant.",
    "users.read": "Read users in the current tenant.",
    "vehicles.manage": "Create and manage tenant fleet vehicles.",
    "vehicles.read": "Read tenant fleet vehicles.",
    "warehouses.manage": "Create and manage warehouses and storage locations in the current tenant.",
    "warehouses.read": "Read warehouses and storage locations in the current tenant.",
}


def seed(connection: Connection) -> None:
    """Add the missing standard roles to every company. Safe to run again."""
    # Cross-company by definition: there is no single company to be scoped to.
    connection.execute(sa.text("SELECT set_config('app.platform_scope', 'on', true)"))
    for code, description in PERMISSION_DESCRIPTIONS.items():
        connection.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) "
                "VALUES (gen_random_uuid(), CAST(:code AS varchar), CAST(:description AS varchar)) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "description": description},
        )
    for key, name, description, codes in ROLES:
        connection.execute(
            sa.text(
                """
                WITH added AS (
                    INSERT INTO roles (id, tenant_id, key, name, description, status)
                    SELECT gen_random_uuid(), tenants.id, CAST(:key AS varchar), CAST(:name AS varchar),
                           CAST(:description AS varchar), 'active'
                    FROM tenants
                    WHERE NOT EXISTS (
                        SELECT 1 FROM roles
                        WHERE roles.tenant_id = tenants.id
                          AND (roles.key = CAST(:key AS varchar)
                               OR lower(roles.name) = lower(CAST(:name AS varchar)))
                    )
                    RETURNING id
                )
                INSERT INTO role_permissions (role_id, permission_id)
                SELECT added.id, permissions.id
                FROM added CROSS JOIN permissions
                WHERE permissions.code = ANY(CAST(:codes AS varchar[]))
                """
            ),
            {"key": key, "name": name, "description": description, "codes": list(codes)},
        )
    connection.execute(sa.text("SELECT set_config('app.platform_scope', '', true)"))


def upgrade() -> None:
    seed(op.get_bind())


def downgrade() -> None:
    # Nothing is removed. Once added, these roles belong to the company and
    # may already be held by its staff; deleting them would take people's
    # access away, and nothing here can tell an untouched role from one the
    # company has since made its own.
    pass
