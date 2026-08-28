"""add medical equipment procurement and service foundation

Revision ID: 0023_medical_equipment_service_foundation
Revises: 0022_professional_clinical_foundation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0023_medical_equipment_service_foundation"
down_revision: str | None = "0022_professional_clinical_foundation"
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


def _fk(
    local: list[str], remote: list[str], name: str, ondelete: str = "CASCADE"
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(local, remote, name=name, ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "equipment_catalog_items",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("manufacturer", sa.String(255)),
        sa.Column("model", sa.String(160)),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("technical_summary", sa.Text),
        sa.Column("installation_requirements", sa.Text),
        sa.Column("service_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("warranty_information", sa.Text),
        sa.Column("training_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("maintenance_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="available"),
        sa.Column(
            "commercial_mode", sa.String(24), nullable=False, server_default="quote_required"
        ),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_equipment_catalog_scope_id"),
        sa.CheckConstraint(
            "commercial_mode in ('direct_order', 'quote_required')", name="ck_equipment_mode"
        ),
    )
    op.create_index(
        "ix_equipment_catalog_tenant_category",
        "equipment_catalog_items",
        ["tenant_id", "category", "active"],
    )
    op.create_table(
        "equipment_inquiries",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("delivery_address", sa.String(500)),
        sa.Column("planned_delivery_date", sa.Date),
        sa.Column("notes", sa.Text),
        sa.Column("status", sa.String(32), nullable=False, server_default="requested"),
        *_timestamps(),
        _fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_equipment_inquiry_workspace",
        ),
        _fk(
            ["tenant_id", "equipment_id"],
            ["equipment_catalog_items.tenant_id", "equipment_catalog_items.id"],
            "fk_equipment_inquiry_equipment",
            "RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_equipment_inquiries_scope_id"),
        sa.CheckConstraint("quantity > 0", name="ck_equipment_inquiry_quantity"),
        sa.CheckConstraint(
            "status in ('requested', 'under_review', 'quoted', 'accepted', 'rejected', "
            "'cancelled', 'fulfillment_planning', 'delivered', 'installation_pending', "
            "'installed', 'commissioned')",
            name="ck_equipment_inquiry_status",
        ),
    )
    op.create_index(
        "ix_equipment_inquiries_workspace_status",
        "equipment_inquiries",
        ["tenant_id", "workspace_id", "status"],
    )
    op.create_table(
        "equipment_quotations",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inquiry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="DZD"),
        sa.Column("equipment_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("transport_price", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("installation_price", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("training_price", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("maintenance_price", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("valid_until", sa.Date),
        sa.Column("notes", sa.Text),
        sa.Column("status", sa.String(16), nullable=False, server_default="issued"),
        *_timestamps(),
        _fk(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            "fk_equipment_quotations_inquiry",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity > 0", name="ck_equipment_quote_quantity"),
    )
    op.create_table(
        "equipment_milestones",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inquiry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("milestone_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="planned"),
        sa.Column("planned_date", sa.Date),
        sa.Column("completed_date", sa.Date),
        sa.Column("customer_safe_notes", sa.Text),
        *_timestamps(),
        _fk(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            "fk_equipment_milestones_inquiry",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "milestone_type in ('delivery', 'installation', 'commissioning', 'training')",
            name="ck_equipment_milestone_type",
        ),
        sa.CheckConstraint(
            "status in ('planned', 'scheduled', 'completed', 'cancelled')",
            name="ck_equipment_milestone_status",
        ),
    )
    op.create_table(
        "equipment_assets",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inquiry_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("serial_number", sa.String(160)),
        sa.Column("installation_date", sa.Date),
        sa.Column("warranty_start", sa.Date),
        sa.Column("warranty_end", sa.Date),
        sa.Column("status", sa.String(32), nullable=False, server_default="installed"),
        *_timestamps(),
        _fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_equipment_assets_workspace",
        ),
        _fk(
            ["tenant_id", "equipment_id"],
            ["equipment_catalog_items.tenant_id", "equipment_catalog_items.id"],
            "fk_equipment_assets_equipment",
            "RESTRICT",
        ),
        _fk(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            "fk_equipment_assets_inquiry",
            "RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_equipment_assets_scope_id"),
    )
    op.create_index(
        "ix_equipment_assets_workspace_status",
        "equipment_assets",
        ["tenant_id", "workspace_id", "status"],
    )
    op.create_table(
        "professional_support_tickets",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("priority", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        *_timestamps(),
        _fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_support_workspace",
        ),
        _fk(
            ["tenant_id", "asset_id"],
            ["equipment_assets.tenant_id", "equipment_assets.id"],
            "fk_support_asset",
            "RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status in ('open', 'acknowledged', 'in_progress', 'waiting_customer', "
            "'resolved', 'closed')",
            name="ck_support_status",
        ),
    )
    op.create_index(
        "ix_support_workspace_status",
        "professional_support_tickets",
        ["tenant_id", "workspace_id", "status"],
    )


def downgrade() -> None:
    for table in [
        "professional_support_tickets",
        "equipment_assets",
        "equipment_milestones",
        "equipment_quotations",
        "equipment_inquiries",
        "equipment_catalog_items",
    ]:
        op.drop_table(table)
