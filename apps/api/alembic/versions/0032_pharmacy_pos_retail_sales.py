"""Add pharmacy-private retail POS sales and daily closing."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0032_pharmacy_pos_retail_sales"
down_revision: str | None = "0031_communications_delivery_operations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pharmacy_products", sa.Column("retail_price", sa.Numeric(18, 2), nullable=True))
    op.add_column(
        "pharmacy_stock_movements",
        sa.Column("retail_sale_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "pharmacy_stock_movements",
        sa.Column("retail_sale_line_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    for table in ("pharmacy_memberships", "portal_invitations"):
        constraint = (
            "ck_pharmacy_memberships_role"
            if table == "pharmacy_memberships"
            else "ck_portal_invitations_role"
        )
        op.drop_constraint(constraint, table, type_="check")
        op.create_check_constraint(
            constraint,
            table,
            "role in ('pharmacy_admin', 'cashier', 'buyer', 'viewer')",
        )

    op.create_table(
        "pharmacy_retail_sales",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_number", sa.String(40), nullable=False),
        sa.Column("source", sa.String(24), nullable=False, server_default="walk_in"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("discount_total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("payment_status", sa.String(16), nullable=False, server_default="unpaid"),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("created_by_portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_retail_sales_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_retail_sales_scope_id"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "sale_number", name="uq_retail_sales_number"
        ),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "idempotency_key", name="uq_retail_sales_idempotency"
        ),
        sa.CheckConstraint(
            "status in ('draft', 'completed', 'voided')", name="ck_retail_sales_status"
        ),
        sa.CheckConstraint("source in ('walk_in', 'marketplace')", name="ck_retail_sales_source"),
        sa.CheckConstraint(
            "subtotal >= 0 and discount_total >= 0 and total >= 0", name="ck_retail_sales_amounts"
        ),
    )
    op.create_index(
        "ix_retail_sales_scope_created",
        "pharmacy_retail_sales",
        ["tenant_id", "pharmacy_id", "created_at"],
    )
    op.create_table(
        "pharmacy_retail_sale_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_name_snapshot", sa.String(255), nullable=False),
        sa.Column("barcode_snapshot", sa.String(14), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("discount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("cost_total_snapshot", sa.Numeric(18, 4), nullable=True),
        sa.Column("cost_complete", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_retail_sale_lines_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_retail_sale_lines_scope_id"),
        sa.CheckConstraint(
            "quantity > 0 and unit_price >= 0 and discount >= 0 and line_total >= 0",
            name="ck_retail_sale_lines_amounts",
        ),
    )
    op.create_index(
        "ix_retail_sale_lines_sale",
        "pharmacy_retail_sale_lines",
        ["tenant_id", "pharmacy_id", "sale_id"],
    )
    op.create_table(
        "pharmacy_retail_sale_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", sa.String(12), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "sale_id", name="uq_retail_sale_one_payment"
        ),
        sa.CheckConstraint(
            "method in ('cash', 'card', 'other')", name="ck_retail_sale_payments_method"
        ),
        sa.CheckConstraint("amount > 0", name="ck_retail_sale_payments_amount"),
    )
    op.create_table(
        "pharmacy_retail_sale_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sale_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost_snapshot", sa.Numeric(18, 4), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_line_id"],
            [
                "pharmacy_retail_sale_lines.tenant_id",
                "pharmacy_retail_sale_lines.pharmacy_id",
                "pharmacy_retail_sale_lines.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id", "batch_id"],
            [
                "pharmacy_inventory_batches.tenant_id",
                "pharmacy_inventory_batches.pharmacy_id",
                "pharmacy_inventory_batches.pharmacy_product_id",
                "pharmacy_inventory_batches.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_retail_sale_allocations_quantity"),
    )
    op.create_index(
        "ix_retail_sale_allocations_sale",
        "pharmacy_retail_sale_allocations",
        ["tenant_id", "pharmacy_id", "sale_id"],
    )
    op.create_table(
        "pharmacy_retail_sale_sequences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("business_year", sa.Integer(), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "business_year", name="uq_retail_sale_sequence_scope"
        ),
    )
    op.create_table(
        "pharmacy_retail_closings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("sales_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gross_sales", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("discounts", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("voids", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cash_expected", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("card_recorded", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("actual_cash", sa.Numeric(18, 2), nullable=True),
        sa.Column("variance", sa.Numeric(18, 2), nullable=True),
        sa.Column("closed_by_portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "closed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "business_date", name="uq_retail_closing_period"
        ),
        sa.CheckConstraint(
            "gross_sales >= 0 and discounts >= 0 and voids >= 0 "
            "and cash_expected >= 0 and card_recorded >= 0",
            name="ck_retail_closings_amounts",
        ),
    )


def downgrade() -> None:
    op.drop_table("pharmacy_retail_closings")
    op.drop_table("pharmacy_retail_sale_sequences")
    op.drop_index("ix_retail_sale_allocations_sale", table_name="pharmacy_retail_sale_allocations")
    op.drop_table("pharmacy_retail_sale_allocations")
    op.drop_table("pharmacy_retail_sale_payments")
    op.drop_index("ix_retail_sale_lines_sale", table_name="pharmacy_retail_sale_lines")
    op.drop_table("pharmacy_retail_sale_lines")
    op.drop_index("ix_retail_sales_scope_created", table_name="pharmacy_retail_sales")
    op.drop_table("pharmacy_retail_sales")
    op.drop_column("pharmacy_stock_movements", "retail_sale_line_id")
    op.drop_column("pharmacy_stock_movements", "retail_sale_id")
    op.drop_column("pharmacy_products", "retail_price")
    for table in ("pharmacy_memberships", "portal_invitations"):
        constraint = (
            "ck_pharmacy_memberships_role"
            if table == "pharmacy_memberships"
            else "ck_portal_invitations_role"
        )
        op.drop_constraint(constraint, table, type_="check")
        op.create_check_constraint(
            constraint, table, "role in ('pharmacy_admin', 'buyer', 'viewer')"
        )
