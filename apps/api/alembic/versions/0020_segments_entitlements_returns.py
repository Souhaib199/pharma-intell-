"""add customer workspaces, entitlements, and return foundation

Revision ID: 0020_segments_entitlements_returns
Revises: 0019_portal_password_reset_tokens
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0020_segments_entitlements_returns"
down_revision: str | None = "0019_portal_password_reset_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=nullable,
        server_default=sa.text("gen_random_uuid()") if not nullable else None,
    )


def upgrade() -> None:
    op.create_table(
        "customer_workspaces",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workspace_type", sa.String(32), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("legal_name", sa.String(255), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_customer_workspaces_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", name="uq_customer_workspaces_pharmacy"),
        sa.CheckConstraint(
            "workspace_type in ('pharmacy', 'medical_practice', 'clinic', 'hospital')",
            name="ck_customer_workspaces_type",
        ),
        sa.CheckConstraint(
            "status in ('active', 'inactive', 'suspended')", name="ck_customer_workspaces_status"
        ),
    )
    op.create_index(
        "ix_customer_workspaces_tenant_type_status",
        "customer_workspaces",
        ["tenant_id", "workspace_type", "status"],
    )

    op.create_table(
        "workspace_memberships",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "portal_user_id", name="uq_workspace_memberships_member"
        ),
        sa.CheckConstraint(
            "status in ('active', 'invited', 'disabled')", name="ck_workspace_memberships_status"
        ),
    )
    op.create_index(
        "ix_workspace_memberships_tenant_workspace_status",
        "workspace_memberships",
        ["tenant_id", "workspace_id", "status"],
    )

    op.create_table(
        "entitlement_rules",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_type", sa.String(32), nullable=False),
        sa.Column("feature_code", sa.String(120), nullable=False),
        sa.Column("metric", sa.String(32), nullable=False),
        sa.Column("threshold_value", sa.Numeric(18, 2), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_type", "feature_code", name="uq_entitlement_rules_feature"
        ),
        sa.CheckConstraint(
            "metric in ('fulfilled_order_count', 'fulfilled_order_value', 'manual')",
            name="ck_entitlement_rules_metric",
        ),
        sa.CheckConstraint(
            "threshold_value is null or threshold_value >= 0", name="ck_entitlement_rules_threshold"
        ),
    )
    op.create_index(
        "ix_entitlement_rules_tenant_type", "entitlement_rules", ["tenant_id", "workspace_type"]
    )

    op.create_table(
        "workspace_entitlements",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("feature_code", sa.String(120), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, server_default="locked"),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("granted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "feature_code", name="uq_workspace_entitlements_feature"
        ),
        sa.CheckConstraint(
            "state in ('locked', 'unlocked')", name="ck_workspace_entitlements_state"
        ),
        sa.CheckConstraint(
            "source in ('manual', 'automatic')", name="ck_workspace_entitlements_source"
        ),
    )
    op.create_index(
        "ix_workspace_entitlements_tenant_state", "workspace_entitlements", ["tenant_id", "state"]
    )

    op.create_table(
        "customer_returns",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(16), nullable=False, server_default="medicine"),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("requested_by_portal_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("authorized_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("received_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rejected_reason", sa.String(500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "requested_by_portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_customer_returns_tenant_id_id"),
        sa.CheckConstraint(
            "category in ('medicine', 'equipment')", name="ck_customer_returns_category"
        ),
        sa.CheckConstraint(
            "status in ('requested', 'authorized', 'received', 'quarantined', "
            "'restock_approved', 'rejected', 'disposition_required')",
            name="ck_customer_returns_status",
        ),
    )
    op.create_index(
        "ix_customer_returns_tenant_pharmacy_status",
        "customer_returns",
        ["tenant_id", "pharmacy_id", "status"],
    )
    op.create_index(
        "ix_customer_returns_tenant_order", "customer_returns", ["tenant_id", "order_id"]
    )

    op.create_table(
        "return_lines",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_line_id"],
            ["sales_order_lines.tenant_id", "sales_order_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_return_lines_tenant_id_id"),
        sa.CheckConstraint("quantity > 0", name="ck_return_lines_quantity_positive"),
    )
    op.create_index("ix_return_lines_tenant_return", "return_lines", ["tenant_id", "return_id"])

    op.create_table(
        "return_receipts",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "quality_status", sa.String(24), nullable=False, server_default="return_quarantine"
        ),
        sa.Column("sellable_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("received_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("restocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["return_lines.tenant_id", "return_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_return_receipts_tenant_id_id"),
        sa.CheckConstraint("quantity > 0", name="ck_return_receipts_quantity_positive"),
        sa.CheckConstraint(
            "sellable_quantity >= 0 and sellable_quantity <= quantity",
            name="ck_return_receipts_sellable_quantity",
        ),
        sa.CheckConstraint(
            "quality_status in ('return_quarantine', 'released', 'rejected')",
            name="ck_return_receipts_quality_status",
        ),
    )
    op.create_index(
        "ix_return_receipts_tenant_return", "return_receipts", ["tenant_id", "return_id"]
    )

    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', "
        "'transfer_in', 'transfer_out', 'order_fulfillment', 'return_receipt', "
        "'return_restock_out', 'return_restock_in')",
    )
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        "((movement_type in ('receipt', 'adjustment_in', 'transfer_in', "
        "'return_receipt', 'return_restock_in') and source_location_id is null "
        "and destination_location_id is not null) or (movement_type in "
        "('adjustment_out', 'transfer_out', 'order_fulfillment', "
        "'return_restock_out') and source_location_id is not null and "
        "destination_location_id is null))",
    )

    permissions = [
        ("entitlements.read", "Read workspace feature entitlements."),
        ("entitlements.manage", "Manage workspace feature rules and overrides."),
        ("returns.read", "Read customer returns in the current tenant."),
        ("returns.manage", "Authorize, receive, and resolve customer returns."),
    ]
    for code, description in permissions:
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) VALUES "
                "(gen_random_uuid(), :code, :description) ON CONFLICT (code) DO NOTHING"
            ).bindparams(code=code, description=description)
        )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) SELECT roles.id, "
            "permissions.id FROM roles CROSS JOIN permissions WHERE roles.key = "
            "'tenant_admin' AND permissions.code IN ('entitlements.read', "
            "'entitlements.manage', 'returns.read', 'returns.manage') "
            "ON CONFLICT DO NOTHING"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM "
            "permissions WHERE code IN ('entitlements.read', 'entitlements.manage', "
            "'returns.read', 'returns.manage'))"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE code IN ('entitlements.read', "
            "'entitlements.manage', 'returns.read', 'returns.manage')"
        )
    )
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', "
        "'transfer_in', 'transfer_out', 'order_fulfillment')",
    )
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        "((movement_type in ('receipt', 'adjustment_in', 'transfer_in') and "
        "source_location_id is null and destination_location_id is not null) "
        "or (movement_type in ('adjustment_out', 'transfer_out', "
        "'order_fulfillment') and source_location_id is not null and "
        "destination_location_id is null))",
    )
    op.drop_index("ix_return_receipts_tenant_return", table_name="return_receipts")
    op.drop_table("return_receipts")
    op.drop_index("ix_return_lines_tenant_return", table_name="return_lines")
    op.drop_table("return_lines")
    op.drop_index("ix_customer_returns_tenant_order", table_name="customer_returns")
    op.drop_index("ix_customer_returns_tenant_pharmacy_status", table_name="customer_returns")
    op.drop_table("customer_returns")
    op.drop_index("ix_workspace_entitlements_tenant_state", table_name="workspace_entitlements")
    op.drop_table("workspace_entitlements")
    op.drop_index("ix_entitlement_rules_tenant_type", table_name="entitlement_rules")
    op.drop_table("entitlement_rules")
    op.drop_index("ix_customer_workspaces_tenant_type_status", table_name="customer_workspaces")
    op.drop_index(
        "ix_workspace_memberships_tenant_workspace_status", table_name="workspace_memberships"
    )
    op.drop_table("workspace_memberships")
    op.drop_table("customer_workspaces")
