"""create invoice payment and receivables foundation

Revision ID: 0011_create_receivables_foundation
Revises: 0010_create_fulfillment_logistics
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_create_receivables_foundation"
down_revision: str | None = "0010_create_fulfillment_logistics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    uuid_type = _uuid()

    op.create_table(
        "document_number_counters",
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("counter_year", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(length=16), nullable=False),
        sa.Column("next_value", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("tenant_id", "counter_year", "document_type"),
    )

    op.create_table(
        "invoices",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("invoice_number", sa.String(length=32), nullable=False),
        sa.Column("order_id", uuid_type, nullable=False),
        sa.Column("pharmacy_id", uuid_type, nullable=False),
        sa.Column("pharmacy_code_snapshot", sa.String(length=32), nullable=False),
        sa.Column("pharmacy_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("pharmacy_address_snapshot", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("grand_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", uuid_type, nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status in ('draft', 'issued', 'partially_paid', 'paid', 'void')",
            name="ck_invoices_status",
        ),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_invoices_currency_code_format",
        ),
        sa.CheckConstraint(
            "subtotal >= 0 and grand_total >= 0 and grand_total = subtotal",
            name="ck_invoices_totals_nonnegative",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_invoices_tenant_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_invoices_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_invoices_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_tenant_number"),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_invoices_tenant_order"),
    )
    op.create_index("ix_invoices_tenant_status", "invoices", ["tenant_id", "status"])
    op.create_index("ix_invoices_tenant_pharmacy", "invoices", ["tenant_id", "pharmacy_id"])
    op.create_index("ix_invoices_tenant_due_date", "invoices", ["tenant_id", "due_date"])

    op.create_table(
        "invoice_lines",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("invoice_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("product_code_snapshot", sa.String(length=64), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("strength_snapshot", sa.String(length=120), nullable=True),
        sa.Column("presentation_snapshot", sa.String(length=255), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
        _created_at(),
        sa.CheckConstraint("quantity > 0", name="ck_invoice_lines_quantity_positive"),
        sa.CheckConstraint(
            "unit_price >= 0 and line_total >= 0",
            name="ck_invoice_lines_totals_nonnegative",
        ),
        sa.CheckConstraint(
            "line_total = quantity * unit_price",
            name="ck_invoice_lines_total_matches_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_invoice_lines_tenant_invoice",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_invoice_lines_tenant_id_id"),
    )
    op.create_index("ix_invoice_lines_tenant_invoice", "invoice_lines", ["tenant_id", "invoice_id"])

    op.create_table(
        "payments",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("payment_number", sa.String(length=32), nullable=False),
        sa.Column("pharmacy_id", uuid_type, nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("external_reference", sa.String(length=120), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        sa.Column("received_by", uuid_type, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="recorded", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "payment_method in ('cash', 'bank_transfer', 'cheque', 'other')",
            name="ck_payments_method",
        ),
        sa.CheckConstraint("status in ('recorded', 'void')", name="ck_payments_status"),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_payments_currency_code_format",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_payments_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_payments_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "payment_number", name="uq_payments_tenant_number"),
    )
    op.create_index("ix_payments_tenant_pharmacy", "payments", ["tenant_id", "pharmacy_id"])
    op.create_index("ix_payments_tenant_date", "payments", ["tenant_id", "payment_date"])

    op.create_table(
        "payment_allocations",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("payment_id", uuid_type, nullable=False),
        sa.Column("invoice_id", uuid_type, nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_by", uuid_type, nullable=False),
        _created_at(),
        sa.CheckConstraint("amount > 0", name="ck_payment_allocations_amount_positive"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_payment_allocations_tenant_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_payment_allocations_tenant_invoice",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_payment_allocations_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "payment_id",
            "invoice_id",
            name="uq_payment_allocations_payment_invoice",
        ),
    )
    op.create_index(
        "ix_payment_allocations_tenant_payment",
        "payment_allocations",
        ["tenant_id", "payment_id"],
    )
    op.create_index(
        "ix_payment_allocations_tenant_invoice",
        "payment_allocations",
        ["tenant_id", "invoice_id"],
    )

    permissions = {
        "invoices.read": "Read tenant invoices and invoice balances.",
        "invoices.manage": "Create, issue, and void tenant invoices.",
        "payments.read": "Read tenant payments and allocations.",
        "payments.manage": "Record payments and allocate them to invoices.",
        "receivables.read": "Read tenant receivables summaries and balances.",
    }
    for code, description in permissions.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) "
                "VALUES (gen_random_uuid(), :code, :description) "
                "ON CONFLICT (code) DO NOTHING"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in (
        "invoices.read",
        "invoices.manage",
        "payments.read",
        "payments.manage",
        "receivables.read",
    ):
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))

    op.drop_index("ix_payment_allocations_tenant_invoice", table_name="payment_allocations")
    op.drop_index("ix_payment_allocations_tenant_payment", table_name="payment_allocations")
    op.drop_table("payment_allocations")
    op.drop_index("ix_payments_tenant_date", table_name="payments")
    op.drop_index("ix_payments_tenant_pharmacy", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_invoice_lines_tenant_invoice", table_name="invoice_lines")
    op.drop_table("invoice_lines")
    op.drop_index("ix_invoices_tenant_due_date", table_name="invoices")
    op.drop_index("ix_invoices_tenant_pharmacy", table_name="invoices")
    op.drop_index("ix_invoices_tenant_status", table_name="invoices")
    op.drop_table("invoices")
    op.drop_table("document_number_counters")
