"""create tenant-scoped warehouse and inventory foundation

Revision ID: 0008_create_inventory_foundation
Revises: 0007_create_product_catalog
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_create_inventory_foundation"
down_revision: str | None = "0007_create_product_catalog"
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


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)

    op.create_table(
        "warehouses",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("warehouse_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="DZ", nullable=False),
        sa.Column("region_code", sa.String(length=32), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "warehouse_code = upper(warehouse_code) and warehouse_code ~ "
            "'^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_warehouses_code_format",
        ),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_warehouses_status"),
        sa.CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_warehouses_country_code_format",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_warehouses_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_warehouses_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "warehouse_code", name="uq_warehouses_tenant_id_code"),
    )
    op.create_index("ix_warehouses_tenant_id", "warehouses", ["tenant_id"], unique=False)
    op.create_index(
        "ix_warehouses_tenant_id_status", "warehouses", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_warehouses_tenant_id_region",
        "warehouses",
        ["tenant_id", "region_code"],
        unique=False,
    )

    op.create_table(
        "stock_locations",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("warehouse_id", uuid_type, nullable=False),
        sa.Column("location_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("location_type", sa.String(length=24), server_default="storage", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_stock_locations_status"),
        sa.CheckConstraint(
            "location_type in ('storage', 'cold_room', 'quarantine', 'returns', 'staging')",
            name="ck_stock_locations_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_stock_locations_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_stock_locations_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_stock_locations_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "warehouse_id", "location_code", name="uq_stock_locations_warehouse_code"
        ),
    )
    op.create_index("ix_stock_locations_tenant_id", "stock_locations", ["tenant_id"], unique=False)
    op.create_index(
        "ix_stock_locations_tenant_warehouse",
        "stock_locations",
        ["tenant_id", "warehouse_id"],
        unique=False,
    )
    op.create_index(
        "ix_stock_locations_tenant_status",
        "stock_locations",
        ["tenant_id", "status"],
        unique=False,
    )

    op.create_table(
        "batches",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_number", sa.String(length=120), nullable=False),
        sa.Column("manufacture_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("supplier_id", uuid_type, nullable=True),
        sa.Column("received_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status in ('active', 'blocked')", name="ck_batches_status"),
        sa.CheckConstraint(
            "manufacture_date is null or manufacture_date <= expiry_date",
            name="ck_batches_manufacture_before_expiry",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_batches_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_batches_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_batches_tenant_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_batches_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "product_id", "id", name="uq_batches_tenant_product_id"),
        sa.UniqueConstraint(
            "tenant_id", "product_id", "batch_number", name="uq_batches_tenant_product_number"
        ),
    )
    op.create_index(
        "ix_batches_tenant_product", "batches", ["tenant_id", "product_id"], unique=False
    )
    op.create_index(
        "ix_batches_tenant_expiry", "batches", ["tenant_id", "expiry_date"], unique=False
    )
    op.create_index("ix_batches_tenant_status", "batches", ["tenant_id", "status"], unique=False)

    op.create_table(
        "inventory_balances",
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("location_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_id", uuid_type, nullable=False),
        sa.Column("quantity", sa.Integer(), server_default="0", nullable=False),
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
        sa.CheckConstraint("quantity >= 0", name="ck_inventory_balances_quantity_nonnegative"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_inventory_balances_tenant_location",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_inventory_balances_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_inventory_balances_tenant_product_batch",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "location_id", "product_id", "batch_id"),
    )
    op.create_index(
        "ix_inventory_balances_tenant_product",
        "inventory_balances",
        ["tenant_id", "product_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_balances_tenant_location_product",
        "inventory_balances",
        ["tenant_id", "location_id", "product_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_balances_tenant_batch",
        "inventory_balances",
        ["tenant_id", "batch_id"],
        unique=False,
    )

    op.create_table(
        "stock_movements",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_id", uuid_type, nullable=False),
        sa.Column("source_location_id", uuid_type, nullable=True),
        sa.Column("destination_location_id", uuid_type, nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("movement_type", sa.String(length=24), nullable=False),
        sa.Column("movement_group_id", uuid_type, nullable=True),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("actor_user_id", uuid_type, nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="ck_stock_movements_quantity_positive"),
        sa.CheckConstraint(
            "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', "
            "'transfer_in', 'transfer_out')",
            name="ck_stock_movements_type",
        ),
        sa.CheckConstraint(
            "((movement_type in ('receipt', 'adjustment_in', 'transfer_in') and "
            "source_location_id is null and destination_location_id is not null) or "
            "(movement_type in ('adjustment_out', 'transfer_out') and "
            "source_location_id is not null and destination_location_id is null))",
            name="ck_stock_movements_location_direction",
        ),
        sa.CheckConstraint(
            "source_location_id is null or destination_location_id is null or "
            "source_location_id <> destination_location_id",
            name="ck_stock_movements_distinct_locations",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_stock_movements_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_stock_movements_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_stock_movements_tenant_product_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_stock_movements_tenant_source_location",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_stock_movements_tenant_destination_location",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_stock_movements_tenant_id_id"),
    )
    op.create_index(
        "ix_stock_movements_tenant_occurred",
        "stock_movements",
        ["tenant_id", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_stock_movements_tenant_product_batch",
        "stock_movements",
        ["tenant_id", "product_id", "batch_id"],
        unique=False,
    )
    op.create_index(
        "ix_stock_movements_tenant_reference",
        "stock_movements",
        ["tenant_id", "reference"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, description)
            VALUES
                ('00000000-0000-0000-0000-000000000801', 'warehouses.read',
                 'Read warehouses and storage locations in the current tenant.'),
                ('00000000-0000-0000-0000-000000000802', 'warehouses.manage',
                 'Create and manage warehouses and storage locations in the current tenant.'),
                ('00000000-0000-0000-0000-000000000803', 'inventory.read',
                 'Read stock balances, batches, and movements in the current tenant.'),
                ('00000000-0000-0000-0000-000000000804', 'inventory.manage',
                 'Receive and transfer stock in the current tenant.'),
                ('00000000-0000-0000-0000-000000000805', 'inventory.adjust',
                 'Adjust stock quantities in the current tenant.')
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
                'warehouses.read', 'warehouses.manage', 'inventory.read',
                'inventory.manage', 'inventory.adjust'
              )
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_stock_movement_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'stock movements are immutable';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER stock_movements_immutable
            BEFORE UPDATE OR DELETE ON stock_movements
            FOR EACH ROW
            EXECUTE FUNCTION prevent_stock_movement_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS stock_movements_immutable ON stock_movements")
    op.execute("DROP FUNCTION IF EXISTS prevent_stock_movement_mutation()")
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT id FROM permissions
                WHERE code IN (
                    'warehouses.read', 'warehouses.manage', 'inventory.read',
                    'inventory.manage', 'inventory.adjust'
                )
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            DELETE FROM permissions
            WHERE code IN (
                'warehouses.read', 'warehouses.manage', 'inventory.read',
                'inventory.manage', 'inventory.adjust'
            )
            """
        )
    )
    op.drop_table("stock_movements")
    op.drop_index("ix_inventory_balances_tenant_batch", table_name="inventory_balances")
    op.drop_index("ix_inventory_balances_tenant_location_product", table_name="inventory_balances")
    op.drop_index("ix_inventory_balances_tenant_product", table_name="inventory_balances")
    op.drop_table("inventory_balances")
    op.drop_index("ix_batches_tenant_status", table_name="batches")
    op.drop_index("ix_batches_tenant_expiry", table_name="batches")
    op.drop_index("ix_batches_tenant_product", table_name="batches")
    op.drop_table("batches")
    op.drop_index("ix_stock_locations_tenant_status", table_name="stock_locations")
    op.drop_index("ix_stock_locations_tenant_warehouse", table_name="stock_locations")
    op.drop_index("ix_stock_locations_tenant_id", table_name="stock_locations")
    op.drop_table("stock_locations")
    op.drop_index("ix_warehouses_tenant_id_region", table_name="warehouses")
    op.drop_index("ix_warehouses_tenant_id_status", table_name="warehouses")
    op.drop_index("ix_warehouses_tenant_id", table_name="warehouses")
    op.drop_table("warehouses")
