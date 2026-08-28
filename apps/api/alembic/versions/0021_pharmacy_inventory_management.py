"""add pharmacy-private inventory management

Revision ID: 0021_pharmacy_inventory_management
Revises: 0020_segments_entitlements_returns
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0021_pharmacy_inventory_management"
down_revision: str | None = "0020_segments_entitlements_returns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=nullable,
        server_default=sa.text("gen_random_uuid()") if not nullable else None,
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "pharmacy_products",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("catalog_product_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("barcode_gtin", sa.String(14), nullable=True),
        sa.Column("manufacturer", sa.String(255), nullable=True),
        sa.Column("dosage_form", sa.String(80), nullable=True),
        sa.Column("pack_size", sa.String(120), nullable=True),
        sa.Column("stock_unit", sa.String(32), nullable=False, server_default="unit"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "catalog_product_id"],
            ["products.tenant_id", "products.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_products_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_products_scope_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "catalog_product_id",
            name="uq_pharmacy_products_catalog_link",
        ),
    )
    op.create_index(
        "ix_pharmacy_products_scope_name", "pharmacy_products", ["tenant_id", "pharmacy_id", "name"]
    )
    op.create_index(
        "ix_pharmacy_products_scope_barcode",
        "pharmacy_products",
        ["tenant_id", "pharmacy_id", "barcode_gtin"],
    )

    op.create_table(
        "pharmacy_inventory_batches",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_number", sa.String(120), nullable=False),
        sa.Column("batch_key", sa.String(180), nullable=False),
        sa.Column("manufacture_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("source_reference", sa.String(180), nullable=True),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=True),
        sa.Column("disposed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disposed_quantity", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_batches_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_batches_scope_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "id",
            name="uq_pharmacy_batches_product_scope_id",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "batch_key",
            name="uq_pharmacy_batches_key",
        ),
    )
    op.create_index(
        "ix_pharmacy_batches_scope_expiry",
        "pharmacy_inventory_batches",
        ["tenant_id", "pharmacy_id", "expiry_date"],
    )

    op.create_table(
        "pharmacy_inventory_balances",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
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
        sa.PrimaryKeyConstraint("tenant_id", "pharmacy_id", "pharmacy_product_id", "batch_id"),
        sa.CheckConstraint("quantity >= 0", name="ck_pharmacy_balances_nonnegative"),
    )
    op.create_index(
        "ix_pharmacy_balances_scope_product",
        "pharmacy_inventory_balances",
        ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
    )

    op.create_table(
        "pharmacy_stock_receipts",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("source_fulfillment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("purchase_reference", sa.String(120), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_fulfillment_id"],
            ["fulfillments.tenant_id", "fulfillments.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_receipts_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_receipts_scope_id"),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_pharmacy_receipts_idempotency"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "source_fulfillment_id",
            name="uq_pharmacy_receipts_fulfillment",
        ),
    )

    op.create_table(
        "pharmacy_stock_movements",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(4), nullable=False),
        sa.Column("movement_type", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(180), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("actor_portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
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
            ["tenant_id", "actor_portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_movements_tenant_id_id"),
        sa.CheckConstraint("quantity > 0", name="ck_pharmacy_movements_positive"),
        sa.CheckConstraint("direction in ('in', 'out')", name="ck_pharmacy_movements_direction"),
        sa.CheckConstraint(
            "movement_type in ('opening_balance', 'receipt', 'delivery_import', 'sale', "
            "'manual_out', 'damaged', 'expired', 'return_to_supplier', "
            "'adjustment_in', 'adjustment_out')",
            name="ck_pharmacy_movements_type",
        ),
    )
    op.create_index(
        "ix_pharmacy_movements_scope_created",
        "pharmacy_stock_movements",
        ["tenant_id", "pharmacy_id", "created_at"],
    )
    op.create_index(
        "ix_pharmacy_movements_scope_product",
        "pharmacy_stock_movements",
        ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
    )

    op.create_table(
        "pharmacy_stock_receipt_lines",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("movement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["pharmacy_stock_receipts.tenant_id", "pharmacy_stock_receipts.id"],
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
            ["tenant_id", "movement_id"],
            ["pharmacy_stock_movements.tenant_id", "pharmacy_stock_movements.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_receipt_lines_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "movement_id", name="uq_pharmacy_receipt_lines_movement"),
        sa.CheckConstraint("quantity > 0", name="ck_pharmacy_receipt_lines_positive"),
    )

    op.create_table(
        "pharmacy_reorder_policies",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reorder_point", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("target_stock", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            name="uq_pharmacy_reorder_policy_product",
        ),
        sa.CheckConstraint(
            "reorder_point >= 0 and target_stock >= reorder_point",
            name="ck_pharmacy_reorder_policy_values",
        ),
    )
    op.create_table(
        "pharmacy_inventory_conditions",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("condition_type", sa.String(24), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cycle", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "condition_type",
            name="uq_pharmacy_condition_product",
        ),
        sa.CheckConstraint(
            "condition_type in ('low_stock', 'out_of_stock')", name="ck_pharmacy_conditions_type"
        ),
    )
    op.create_table(
        "pharmacy_inventory_settings",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expiry_warning_days", sa.Integer(), nullable=False, server_default="30"),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", name="uq_pharmacy_inventory_settings_scope"
        ),
        sa.CheckConstraint(
            "expiry_warning_days between 1 and 365", name="ck_pharmacy_settings_expiry_days"
        ),
    )


def downgrade() -> None:
    for table in (
        "pharmacy_inventory_settings",
        "pharmacy_inventory_conditions",
        "pharmacy_reorder_policies",
        "pharmacy_stock_receipt_lines",
        "pharmacy_stock_movements",
        "pharmacy_stock_receipts",
        "pharmacy_inventory_balances",
        "pharmacy_inventory_batches",
        "pharmacy_products",
    ):
        op.drop_table(table)
