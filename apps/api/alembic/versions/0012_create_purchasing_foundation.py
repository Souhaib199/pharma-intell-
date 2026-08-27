"""create purchase orders and inbound receiving foundation

Revision ID: 0012_create_purchasing_foundation
Revises: 0011_create_receivables_foundation
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_create_purchasing_foundation"
down_revision: str | None = "0011_create_receivables_foundation"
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
        "purchase_orders",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("po_number", sa.String(length=32), nullable=False),
        sa.Column("supplier_id", uuid_type, nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("supplier_reference", sa.String(length=120), nullable=True),
        sa.Column("internal_note", sa.String(length=1000), nullable=True),
        sa.Column("created_by", uuid_type, nullable=False),
        sa.Column("approved_by", uuid_type, nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status in ('draft', 'submitted', 'approved', 'partially_received', "
            "'received', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_purchase_orders_currency_code_format",
        ),
        sa.CheckConstraint("subtotal >= 0", name="ck_purchase_orders_subtotal_nonnegative"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_purchase_orders_tenant_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_orders_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "po_number", name="uq_purchase_orders_tenant_number"),
    )
    op.create_index("ix_purchase_orders_tenant_status", "purchase_orders", ["tenant_id", "status"])
    op.create_index(
        "ix_purchase_orders_tenant_supplier", "purchase_orders", ["tenant_id", "supplier_id"]
    )
    op.create_index(
        "ix_purchase_orders_tenant_created", "purchase_orders", ["tenant_id", "created_at"]
    )

    op.create_table(
        "purchase_order_lines",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("purchase_order_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("supplier_id", uuid_type, nullable=False),
        sa.Column("product_code_snapshot", sa.String(length=64), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("ordered_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_subtotal", sa.Numeric(18, 2), nullable=False),
        _created_at(),
        sa.CheckConstraint(
            "ordered_quantity > 0", name="ck_purchase_order_lines_quantity_positive"
        ),
        sa.CheckConstraint(
            "unit_cost >= 0 and line_subtotal >= 0",
            name="ck_purchase_order_lines_costs_nonnegative",
        ),
        sa.CheckConstraint(
            "line_subtotal = ordered_quantity * unit_cost",
            name="ck_purchase_order_lines_total_matches_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_purchase_order_lines_tenant_order",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_purchase_order_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_purchase_order_lines_tenant_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_order_lines_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "purchase_order_id",
            "product_id",
            name="uq_purchase_order_lines_order_product",
        ),
    )
    op.create_index(
        "ix_purchase_order_lines_tenant_order",
        "purchase_order_lines",
        ["tenant_id", "purchase_order_id"],
    )
    op.create_index(
        "ix_purchase_order_lines_tenant_product",
        "purchase_order_lines",
        ["tenant_id", "product_id"],
    )

    op.create_table(
        "purchase_receipts",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("receipt_number", sa.String(length=32), nullable=False),
        sa.Column("purchase_order_id", uuid_type, nullable=False),
        sa.Column("supplier_id", uuid_type, nullable=False),
        sa.Column("warehouse_id", uuid_type, nullable=False),
        sa.Column("location_id", uuid_type, nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("supplier_document_reference", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("received_by", uuid_type, nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_purchase_receipts_tenant_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_purchase_receipts_tenant_supplier",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_purchase_receipts_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_purchase_receipts_tenant_location",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_receipts_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "receipt_number", name="uq_purchase_receipts_tenant_number"
        ),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_purchase_receipts_idempotency"
        ),
    )
    op.create_index(
        "ix_purchase_receipts_tenant_order", "purchase_receipts", ["tenant_id", "purchase_order_id"]
    )
    op.create_index(
        "ix_purchase_receipts_tenant_received", "purchase_receipts", ["tenant_id", "received_date"]
    )

    op.create_table(
        "purchase_receipt_lines",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("receipt_id", uuid_type, nullable=False),
        sa.Column("purchase_order_line_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_id", uuid_type, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        _created_at(),
        sa.CheckConstraint("quantity > 0", name="ck_purchase_receipt_lines_quantity_positive"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["purchase_receipts.tenant_id", "purchase_receipts.id"],
            name="fk_purchase_receipt_lines_tenant_receipt",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_lines.tenant_id", "purchase_order_lines.id"],
            name="fk_purchase_receipt_lines_tenant_order_line",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_purchase_receipt_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_purchase_receipt_lines_tenant_batch",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_receipt_lines_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "receipt_id",
            "purchase_order_line_id",
            name="uq_purchase_receipt_lines_receipt_order_line",
        ),
    )
    op.create_index(
        "ix_purchase_receipt_lines_tenant_receipt",
        "purchase_receipt_lines",
        ["tenant_id", "receipt_id"],
    )
    op.create_index(
        "ix_purchase_receipt_lines_tenant_order_line",
        "purchase_receipt_lines",
        ["tenant_id", "purchase_order_line_id"],
    )

    permissions = {
        "purchasing.read": "Read tenant purchase orders and inbound receipts.",
        "purchasing.manage": "Create purchase orders and receive stock.",
        "purchasing.approve": "Approve submitted purchase orders.",
    }
    for code, description in permissions.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) VALUES "
                "(gen_random_uuid(), :code, :description) ON CONFLICT (code) DO NOTHING"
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
    for code in ("purchasing.read", "purchasing.manage", "purchasing.approve"):
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))

    op.drop_index(
        "ix_purchase_receipt_lines_tenant_order_line", table_name="purchase_receipt_lines"
    )
    op.drop_index("ix_purchase_receipt_lines_tenant_receipt", table_name="purchase_receipt_lines")
    op.drop_table("purchase_receipt_lines")
    op.drop_index("ix_purchase_receipts_tenant_received", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_tenant_order", table_name="purchase_receipts")
    op.drop_table("purchase_receipts")
    op.drop_index("ix_purchase_order_lines_tenant_product", table_name="purchase_order_lines")
    op.drop_index("ix_purchase_order_lines_tenant_order", table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index("ix_purchase_orders_tenant_created", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_tenant_supplier", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_tenant_status", table_name="purchase_orders")
    op.drop_table("purchase_orders")
