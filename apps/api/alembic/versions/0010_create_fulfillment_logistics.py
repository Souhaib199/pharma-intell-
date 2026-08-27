"""create physical fulfillment and logistics foundation

Revision ID: 0010_create_fulfillment_logistics
Revises: 0009_create_ordering_foundation
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_create_fulfillment_logistics"
down_revision: str | None = "0009_create_ordering_foundation"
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


MOVEMENT_TYPE_CHECK = (
    "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', "
    "'transfer_in', 'transfer_out', 'order_fulfillment')"
)
MOVEMENT_DIRECTION_CHECK = (
    "((movement_type in ('receipt', 'adjustment_in', 'transfer_in') "
    "and source_location_id is null and destination_location_id is not null) or "
    "(movement_type in ('adjustment_out', 'transfer_out', 'order_fulfillment') "
    "and source_location_id is not null and destination_location_id is null))"
)
LEGACY_MOVEMENT_TYPE_CHECK = (
    "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', 'transfer_in', 'transfer_out')"
)
LEGACY_MOVEMENT_DIRECTION_CHECK = (
    "((movement_type in ('receipt', 'adjustment_in', 'transfer_in') "
    "and source_location_id is null and destination_location_id is not null) or "
    "(movement_type in ('adjustment_out', 'transfer_out') "
    "and source_location_id is not null and destination_location_id is null))"
)


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)

    op.add_column(
        "inventory_reservations",
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_constraint("ck_inventory_reservations_status", "inventory_reservations", type_="check")
    op.create_check_constraint(
        "ck_inventory_reservations_status",
        "inventory_reservations",
        "status in ('active', 'released', 'consumed')",
    )
    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        MOVEMENT_TYPE_CHECK,
    )
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        MOVEMENT_DIRECTION_CHECK,
    )

    op.create_table(
        "fulfillments",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("order_id", uuid_type, nullable=False),
        sa.Column("warehouse_id", uuid_type, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("created_by", uuid_type, nullable=False),
        sa.Column("prepared_by", uuid_type, nullable=True),
        sa.Column("prepared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status in ('pending', 'prepared', 'dispatched', 'delivered', 'cancelled')",
            name="ck_fulfillments_status",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_fulfillments_tenant_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_fulfillments_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_fulfillments_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_fulfillments_tenant_order"),
    )
    op.create_index("ix_fulfillments_tenant_status", "fulfillments", ["tenant_id", "status"])
    op.create_index("ix_fulfillments_tenant_created", "fulfillments", ["tenant_id", "created_at"])

    op.create_table(
        "fulfillment_lines",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("fulfillment_id", uuid_type, nullable=False),
        sa.Column("reservation_id", uuid_type, nullable=False),
        sa.Column("order_line_id", uuid_type, nullable=False),
        sa.Column("product_id", uuid_type, nullable=False),
        sa.Column("batch_id", uuid_type, nullable=False),
        sa.Column("location_id", uuid_type, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        _created_at(),
        sa.CheckConstraint("quantity > 0", name="ck_fulfillment_lines_quantity_positive"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fulfillment_id"],
            ["fulfillments.tenant_id", "fulfillments.id"],
            name="fk_fulfillment_lines_tenant_fulfillment",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reservation_id"],
            ["inventory_reservations.tenant_id", "inventory_reservations.id"],
            name="fk_fulfillment_lines_tenant_reservation",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_line_id"],
            ["sales_order_lines.tenant_id", "sales_order_lines.id"],
            name="fk_fulfillment_lines_tenant_order_line",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_fulfillment_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_fulfillment_lines_tenant_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_fulfillment_lines_tenant_location",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_fulfillment_lines_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "reservation_id", name="uq_fulfillment_lines_reservation"),
    )
    op.create_index(
        "ix_fulfillment_lines_tenant_fulfillment",
        "fulfillment_lines",
        ["tenant_id", "fulfillment_id"],
    )

    op.create_table(
        "delivery_number_counters",
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("counter_year", sa.Integer(), nullable=False),
        sa.Column("next_value", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("tenant_id", "counter_year"),
    )

    op.create_table(
        "vehicles",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("vehicle_code", sa.String(length=32), nullable=False),
        sa.Column("registration_plate", sa.String(length=32), nullable=False),
        sa.Column("vehicle_type", sa.String(length=80), nullable=False),
        sa.Column("capacity_notes", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="available", nullable=False),
        sa.Column(
            "maintenance_state", sa.String(length=16), server_default="current", nullable=False
        ),
        *_timestamps(),
        sa.CheckConstraint(
            "vehicle_code = upper(vehicle_code) and vehicle_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_vehicles_code_format",
        ),
        sa.CheckConstraint(
            "status in ('available', 'on_mission', 'maintenance', 'unavailable')",
            name="ck_vehicles_status",
        ),
        sa.CheckConstraint(
            "maintenance_state in ('current', 'due', 'overdue')",
            name="ck_vehicles_maintenance_state",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_vehicles_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "vehicle_code", name="uq_vehicles_tenant_code"),
        sa.UniqueConstraint("tenant_id", "registration_plate", name="uq_vehicles_tenant_plate"),
    )
    op.create_index("ix_vehicles_tenant_status", "vehicles", ["tenant_id", "status"])

    op.create_table(
        "deliveries",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("tenant_id", uuid_type, nullable=False),
        sa.Column("delivery_number", sa.String(length=32), nullable=False),
        sa.Column("fulfillment_id", uuid_type, nullable=False),
        sa.Column("order_id", uuid_type, nullable=False),
        sa.Column("pharmacy_id", uuid_type, nullable=False),
        sa.Column("vehicle_id", uuid_type, nullable=True),
        sa.Column("status", sa.String(length=16), server_default="planned", nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_notes", sa.String(length=1000), nullable=True),
        sa.Column("created_by", uuid_type, nullable=False),
        sa.Column("delivered_by", uuid_type, nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status in ('planned', 'ready', 'dispatched', 'delivered', 'cancelled')",
            name="ck_deliveries_status",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fulfillment_id"],
            ["fulfillments.tenant_id", "fulfillments.id"],
            name="fk_deliveries_tenant_fulfillment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_deliveries_tenant_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_deliveries_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_deliveries_tenant_vehicle",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_deliveries_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "fulfillment_id", name="uq_deliveries_tenant_fulfillment"),
    )
    op.create_index("ix_deliveries_tenant_status", "deliveries", ["tenant_id", "status"])
    op.create_index("ix_deliveries_tenant_planned", "deliveries", ["tenant_id", "planned_date"])
    op.create_index(
        "uq_deliveries_tenant_active_vehicle",
        "deliveries",
        ["tenant_id", "vehicle_id"],
        unique=True,
        postgresql_where=sa.text(
            "vehicle_id is not null and status in ('planned', 'ready', 'dispatched')"
        ),
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, description) VALUES
                ('00000000-0000-0000-0000-000000000905',
                 'fulfillment.read', 'Read order fulfillment.'),
                ('00000000-0000-0000-0000-000000000906',
                 'fulfillment.manage', 'Prepare allocated order fulfillment.'),
                ('00000000-0000-0000-0000-000000000907',
                 'deliveries.read', 'Read deliveries.'),
                ('00000000-0000-0000-0000-000000000908',
                 'deliveries.manage', 'Manage deliveries.'),
                ('00000000-0000-0000-0000-000000000909',
                 'vehicles.read', 'Read vehicles.'),
                ('00000000-0000-0000-0000-000000000910',
                 'vehicles.manage', 'Manage vehicles.')
            ON CONFLICT (code) DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT roles.id, permissions.id
            FROM roles CROSS JOIN permissions
            WHERE roles.key = 'tenant_admin'
              AND permissions.code IN (
                  'fulfillment.read', 'fulfillment.manage', 'deliveries.read',
                  'deliveries.manage', 'vehicles.read', 'vehicles.manage'
              )
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions WHERE permission_id IN (
                SELECT id FROM permissions WHERE code IN (
                    'fulfillment.read', 'fulfillment.manage', 'deliveries.read',
                    'deliveries.manage', 'vehicles.read', 'vehicles.manage'
                )
            )
            """
        )
    )
    op.execute(
        sa.text(
            """DELETE FROM permissions WHERE code IN (
                'fulfillment.read', 'fulfillment.manage', 'deliveries.read',
                'deliveries.manage', 'vehicles.read', 'vehicles.manage'
            )"""
        )
    )
    op.drop_index("uq_deliveries_tenant_active_vehicle", table_name="deliveries")
    op.drop_index("ix_deliveries_tenant_planned", table_name="deliveries")
    op.drop_index("ix_deliveries_tenant_status", table_name="deliveries")
    op.drop_table("deliveries")
    op.drop_index("ix_vehicles_tenant_status", table_name="vehicles")
    op.drop_table("vehicles")
    op.drop_table("delivery_number_counters")
    op.drop_index("ix_fulfillment_lines_tenant_fulfillment", table_name="fulfillment_lines")
    op.drop_table("fulfillment_lines")
    op.drop_index("ix_fulfillments_tenant_created", table_name="fulfillments")
    op.drop_index("ix_fulfillments_tenant_status", table_name="fulfillments")
    op.drop_table("fulfillments")
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        LEGACY_MOVEMENT_DIRECTION_CHECK,
    )
    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        LEGACY_MOVEMENT_TYPE_CHECK,
    )
    op.drop_constraint("ck_inventory_reservations_status", "inventory_reservations", type_="check")
    op.create_check_constraint(
        "ck_inventory_reservations_status",
        "inventory_reservations",
        "status in ('active', 'released')",
    )
    op.drop_column("inventory_reservations", "consumed_at")
