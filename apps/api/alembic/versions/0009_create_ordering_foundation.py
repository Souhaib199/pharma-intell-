"""create tenant-scoped pricing, orders, and reservations

Revision ID: 0009_create_ordering_foundation
Revises: 0008_create_inventory_foundation
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_create_ordering_foundation"
down_revision: str | None = "0008_create_inventory_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
    uuid_type = postgresql.UUID(as_uuid=True)

    op.create_table(
        "product_prices",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_product_prices_currency_code_format",
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_product_prices_unit_price_nonnegative"),
        sa.CheckConstraint(
            "effective_to is null or effective_to >= effective_from",
            name="ck_product_prices_effective_dates",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_product_prices_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_product_prices_tenant_id_id"),
    )
    op.create_index(
        "ix_product_prices_tenant_product", "product_prices", ["tenant_id", "product_id"]
    )
    op.create_index(
        "ix_product_prices_tenant_product_effective",
        "product_prices",
        ["tenant_id", "product_id", "effective_from"],
    )
    op.create_index("ix_product_prices_tenant_active", "product_prices", ["tenant_id", "active"])

    op.create_table(
        "order_number_counters",
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("counter_year", sa.Integer(), nullable=False),
        sa.Column("next_value", sa.BigInteger(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("tenant_id", "counter_year"),
    )

    op.create_table(
        "sales_orders",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("pharmacy_id", uuid_type, nullable=False),
        sa.Column("order_number", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column(
            "allocation_status", sa.String(length=16), server_default="unallocated", nullable=False
        ),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), server_default="0", nullable=False),
        sa.Column("grand_total", sa.Numeric(18, 2), server_default="0", nullable=False),
        sa.Column("customer_reference", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("created_by", uuid_type, nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "order_number ~ '^ORD-[0-9]{4}-[0-9]{6,}$'", name="ck_sales_orders_order_number_format"
        ),
        sa.CheckConstraint(
            "status in ('draft', 'submitted', 'confirmed', 'cancelled')",
            name="ck_sales_orders_status",
        ),
        sa.CheckConstraint(
            "allocation_status in ('unallocated', 'allocated')",
            name="ck_sales_orders_allocation_status",
        ),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_sales_orders_currency_code_format",
        ),
        sa.CheckConstraint(
            "subtotal >= 0 and grand_total >= 0", name="ck_sales_orders_totals_nonnegative"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_sales_orders_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sales_orders_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "order_number", name="uq_sales_orders_tenant_order_number"
        ),
    )
    op.create_index("ix_sales_orders_tenant_pharmacy", "sales_orders", ["tenant_id", "pharmacy_id"])
    op.create_index("ix_sales_orders_tenant_status", "sales_orders", ["tenant_id", "status"])
    op.create_index("ix_sales_orders_tenant_created", "sales_orders", ["tenant_id", "created_at"])

    op.create_table(
        "sales_order_lines",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("order_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_subtotal", sa.Numeric(18, 2), nullable=False),
        _created_at(),
        sa.CheckConstraint("requested_quantity > 0", name="ck_sales_order_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sales_order_lines_unit_price_nonnegative"),
        sa.CheckConstraint("line_subtotal >= 0", name="ck_sales_order_lines_subtotal_nonnegative"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_sales_order_lines_tenant_order",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_sales_order_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sales_order_lines_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "order_id", "id", name="uq_sales_order_lines_tenant_order_id"
        ),
        sa.UniqueConstraint(
            "tenant_id", "order_id", "product_id", name="uq_sales_order_lines_order_product"
        ),
    )
    op.create_index(
        "ix_sales_order_lines_tenant_order", "sales_order_lines", ["tenant_id", "order_id"]
    )
    op.create_index(
        "ix_sales_order_lines_tenant_product", "sales_order_lines", ["tenant_id", "product_id"]
    )

    op.create_table(
        "inventory_reservations",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("order_id", uuid_type, nullable=False),
        sa.Column("order_line_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_id", uuid_type, nullable=False),
        sa.Column("location_id", uuid_type, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_reservations_quantity_positive"),
        sa.CheckConstraint(
            "status in ('active', 'released')", name="ck_inventory_reservations_status"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_inventory_reservations_tenant_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id", "order_line_id"],
            ["sales_order_lines.tenant_id", "sales_order_lines.order_id", "sales_order_lines.id"],
            name="fk_inventory_reservations_tenant_order_line",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_inventory_reservations_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_inventory_reservations_tenant_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_inventory_reservations_tenant_location",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_inventory_reservations_tenant_id_id"),
    )
    op.create_index(
        "ix_inventory_reservations_tenant_order",
        "inventory_reservations",
        ["tenant_id", "order_id"],
    )
    op.create_index(
        "ix_inventory_reservations_tenant_product_status",
        "inventory_reservations",
        ["tenant_id", "product_id", "status"],
    )
    op.create_index(
        "ix_inventory_reservations_tenant_batch_location_status",
        "inventory_reservations",
        ["tenant_id", "batch_id", "location_id", "status"],
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, description) VALUES
                ('00000000-0000-0000-0000-000000000901', 'pricing.read', 'Read prices.'),
                ('00000000-0000-0000-0000-000000000902', 'pricing.manage', 'Manage prices.'),
                ('00000000-0000-0000-0000-000000000903', 'orders.read', 'Read orders.'),
                ('00000000-0000-0000-0000-000000000904', 'orders.manage', 'Manage orders.')
            ON CONFLICT (code) DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT roles.id, permissions.id
            FROM roles
            CROSS JOIN permissions
            WHERE roles.key = 'tenant_admin'
              AND permissions.code IN (
                  'pricing.read', 'pricing.manage', 'orders.read', 'orders.manage'
              )
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT id FROM permissions
                WHERE code IN ('pricing.read', 'pricing.manage', 'orders.read', 'orders.manage')
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            DELETE FROM permissions
            WHERE code IN ('pricing.read', 'pricing.manage', 'orders.read', 'orders.manage')
            """
        )
    )
    op.drop_index(
        "ix_inventory_reservations_tenant_batch_location_status",
        table_name="inventory_reservations",
    )
    op.drop_index(
        "ix_inventory_reservations_tenant_product_status", table_name="inventory_reservations"
    )
    op.drop_index("ix_inventory_reservations_tenant_order", table_name="inventory_reservations")
    op.drop_table("inventory_reservations")
    op.drop_index("ix_sales_order_lines_tenant_product", table_name="sales_order_lines")
    op.drop_index("ix_sales_order_lines_tenant_order", table_name="sales_order_lines")
    op.drop_table("sales_order_lines")
    op.drop_index("ix_sales_orders_tenant_created", table_name="sales_orders")
    op.drop_index("ix_sales_orders_tenant_status", table_name="sales_orders")
    op.drop_index("ix_sales_orders_tenant_pharmacy", table_name="sales_orders")
    op.drop_table("sales_orders")
    op.drop_table("order_number_counters")
    op.drop_index("ix_product_prices_tenant_active", table_name="product_prices")
    op.drop_index("ix_product_prices_tenant_product_effective", table_name="product_prices")
    op.drop_index("ix_product_prices_tenant_product", table_name="product_prices")
    op.drop_table("product_prices")
