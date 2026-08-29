"""Add pharmacy-private retail intelligence, returns, and stock counts."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0033_pharmacy_retail_intelligence"
down_revision: str | None = "0032_pharmacy_pos_retail_sales"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=nullable,
        primary_key=name == "id",
    )


def upgrade() -> None:
    op.add_column(
        "pharmacy_retail_sales",
        _uuid("marketplace_reservation_id", nullable=True),
    )
    op.create_foreign_key(
        "fk_retail_sales_marketplace_reservation",
        "pharmacy_retail_sales",
        "marketplace_reservations",
        ["marketplace_reservation_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_retail_sales_market_reservation",
        "pharmacy_retail_sales",
        ["tenant_id", "pharmacy_id", "marketplace_reservation_id"],
    )
    op.add_column("pharmacy_stock_movements", _uuid("retail_return_id", nullable=True))
    op.add_column("pharmacy_stock_movements", _uuid("retail_return_line_id", nullable=True))
    op.add_column("pharmacy_stock_movements", _uuid("stock_count_line_id", nullable=True))
    op.add_column(
        "pharmacy_inventory_settings",
        sa.Column("slow_moving_days", sa.Integer(), nullable=False, server_default="30"),
    )
    op.add_column(
        "pharmacy_inventory_settings",
        sa.Column("dead_stock_days", sa.Integer(), nullable=False, server_default="90"),
    )
    op.add_column(
        "pharmacy_inventory_settings",
        sa.Column("replenishment_days", sa.Integer(), nullable=False, server_default="14"),
    )

    op.create_table(
        "pharmacy_retail_returns",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("sale_id"),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("refund_method", sa.String(20), nullable=True),
        sa.Column("refund_status", sa.String(20), nullable=False, server_default="not_recorded"),
        _uuid("created_by_portal_user_id"),
        _uuid("approved_by_portal_user_id", nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_retail_returns_scope_id"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "idempotency_key", name="uq_retail_returns_idempotency"
        ),
        sa.CheckConstraint(
            "status in ('requested', 'quarantined', 'restock_approved', 'rejected', "
            "'disposal_required')",
            name="ck_retail_returns_status",
        ),
        sa.CheckConstraint(
            "refund_method is null or refund_method in ('cash', 'card_external', 'other')",
            name="ck_retail_returns_refund_method",
        ),
    )
    op.create_index(
        "ix_retail_returns_scope_created",
        "pharmacy_retail_returns",
        ["tenant_id", "pharmacy_id", "created_at"],
    )

    op.create_table(
        "pharmacy_retail_return_lines",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("return_id"),
        _uuid("sale_line_id"),
        _uuid("pharmacy_product_id"),
        sa.Column("product_name_snapshot", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("cost_total_snapshot", sa.Numeric(18, 4), nullable=True),
        sa.Column("cost_complete", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "return_id"],
            [
                "pharmacy_retail_returns.tenant_id",
                "pharmacy_retail_returns.pharmacy_id",
                "pharmacy_retail_returns.id",
            ],
            ondelete="CASCADE",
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
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_retail_return_lines_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "id", name="uq_retail_return_lines_scope_id"
        ),
        sa.CheckConstraint(
            "quantity > 0 and refund_amount >= 0 and "
            "(cost_total_snapshot is null or cost_total_snapshot >= 0)",
            name="ck_retail_return_lines_amounts",
        ),
    )
    op.create_index(
        "ix_retail_return_lines_return",
        "pharmacy_retail_return_lines",
        ["tenant_id", "pharmacy_id", "return_id"],
    )

    op.create_table(
        "pharmacy_retail_return_restocks",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("return_line_id"),
        _uuid("pharmacy_product_id"),
        _uuid("batch_id"),
        _uuid("movement_id"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("condition", sa.String(120), nullable=False),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        _uuid("approved_by_portal_user_id"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "return_line_id"],
            [
                "pharmacy_retail_return_lines.tenant_id",
                "pharmacy_retail_return_lines.pharmacy_id",
                "pharmacy_retail_return_lines.id",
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "movement_id"],
            ["pharmacy_stock_movements.tenant_id", "pharmacy_stock_movements.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_retail_return_restock_idempotency"
        ),
        sa.CheckConstraint("quantity > 0", name="ck_retail_return_restocks_quantity"),
    )
    op.create_index(
        "ix_retail_return_restocks_line",
        "pharmacy_retail_return_restocks",
        ["tenant_id", "pharmacy_id", "return_line_id"],
    )

    op.create_table(
        "pharmacy_stock_counts",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("count_type", sa.String(12), nullable=False, server_default="cycle"),
        _uuid("created_by"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "id", name="uq_pharmacy_stock_counts_scope_id"
        ),
        sa.CheckConstraint(
            "status in ('draft', 'in_progress', 'review', 'completed', 'cancelled')",
            name="ck_pharmacy_stock_counts_status",
        ),
        sa.CheckConstraint("count_type in ('full', 'cycle')", name="ck_pharmacy_stock_counts_type"),
    )
    op.create_index(
        "ix_pharmacy_stock_counts_scope_status",
        "pharmacy_stock_counts",
        ["tenant_id", "pharmacy_id", "status"],
    )

    op.create_table(
        "pharmacy_stock_count_lines",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("count_id"),
        _uuid("pharmacy_product_id"),
        _uuid("batch_id"),
        sa.Column("system_quantity_snapshot", sa.Integer(), nullable=False),
        sa.Column("system_quantity_at_completion", sa.Integer(), nullable=True),
        sa.Column("counted_quantity", sa.Integer(), nullable=True),
        sa.Column("variance", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        _uuid("adjustment_movement_id", nullable=True),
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "count_id"],
            [
                "pharmacy_stock_counts.tenant_id",
                "pharmacy_stock_counts.pharmacy_id",
                "pharmacy_stock_counts.id",
            ],
            ondelete="CASCADE",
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "adjustment_movement_id"],
            ["pharmacy_stock_movements.tenant_id", "pharmacy_stock_movements.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_stock_count_lines_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "id", name="uq_pharmacy_stock_count_lines_scope_id"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "count_id",
            "pharmacy_product_id",
            "batch_id",
            name="uq_pharmacy_stock_count_line_position",
        ),
        sa.CheckConstraint(
            "system_quantity_snapshot >= 0", name="ck_stock_count_snapshot_nonnegative"
        ),
        sa.CheckConstraint(
            "counted_quantity is null or counted_quantity >= 0",
            name="ck_stock_count_counted_nonnegative",
        ),
    )
    op.create_index(
        "ix_pharmacy_stock_count_lines_count",
        "pharmacy_stock_count_lines",
        ["tenant_id", "pharmacy_id", "count_id"],
    )
    op.create_foreign_key(
        "fk_pharmacy_movements_retail_return",
        "pharmacy_stock_movements",
        "pharmacy_retail_returns",
        ["tenant_id", "pharmacy_id", "retail_return_id"],
        ["tenant_id", "pharmacy_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_pharmacy_movements_retail_return_line",
        "pharmacy_stock_movements",
        "pharmacy_retail_return_lines",
        ["tenant_id", "pharmacy_id", "retail_return_line_id"],
        ["tenant_id", "pharmacy_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_pharmacy_movements_stock_count_line",
        "pharmacy_stock_movements",
        "pharmacy_stock_count_lines",
        ["tenant_id", "pharmacy_id", "stock_count_line_id"],
        ["tenant_id", "pharmacy_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_pharmacy_movements_stock_count_line", "pharmacy_stock_movements", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_pharmacy_movements_retail_return_line", "pharmacy_stock_movements", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_pharmacy_movements_retail_return", "pharmacy_stock_movements", type_="foreignkey"
    )
    op.drop_index("ix_pharmacy_stock_count_lines_count", table_name="pharmacy_stock_count_lines")
    op.drop_table("pharmacy_stock_count_lines")
    op.drop_index("ix_pharmacy_stock_counts_scope_status", table_name="pharmacy_stock_counts")
    op.drop_table("pharmacy_stock_counts")
    op.drop_index("ix_retail_return_restocks_line", table_name="pharmacy_retail_return_restocks")
    op.drop_table("pharmacy_retail_return_restocks")
    op.drop_index("ix_retail_return_lines_return", table_name="pharmacy_retail_return_lines")
    op.drop_table("pharmacy_retail_return_lines")
    op.drop_index("ix_retail_returns_scope_created", table_name="pharmacy_retail_returns")
    op.drop_table("pharmacy_retail_returns")
    op.drop_column("pharmacy_inventory_settings", "replenishment_days")
    op.drop_column("pharmacy_inventory_settings", "dead_stock_days")
    op.drop_column("pharmacy_inventory_settings", "slow_moving_days")
    op.drop_column("pharmacy_stock_movements", "stock_count_line_id")
    op.drop_column("pharmacy_stock_movements", "retail_return_line_id")
    op.drop_column("pharmacy_stock_movements", "retail_return_id")
    op.drop_constraint(
        "uq_retail_sales_market_reservation", "pharmacy_retail_sales", type_="unique"
    )
    op.drop_constraint(
        "fk_retail_sales_marketplace_reservation",
        "pharmacy_retail_sales",
        type_="foreignkey",
    )
    op.drop_column("pharmacy_retail_sales", "marketplace_reservation_id")
