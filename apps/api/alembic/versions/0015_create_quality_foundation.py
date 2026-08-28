"""create quality control and lot release foundation

Revision ID: 0015_create_quality_foundation
Revises: 0014_add_owner_delete_permissions
Create Date: 2026-08-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015_create_quality_foundation"
down_revision: str | None = "0014_add_owner_delete_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Preserve existing inventory as released while making new batches quarantine-first.
    op.add_column(
        "batches",
        sa.Column(
            "quality_status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'released'"),
        ),
    )
    op.create_check_constraint(
        "ck_batches_quality_status",
        "batches",
        "quality_status in ('quarantined', 'under_review', 'released', 'rejected')",
    )
    op.alter_column(
        "batches",
        "quality_status",
        server_default=sa.text("'quarantined'"),
    )

    op.create_table(
        "quality_inspections",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("test_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("laboratory_reference", sa.String(length=120), nullable=True),
        sa.Column("test_date", sa.Date(), nullable=False),
        sa.Column("result_summary", sa.String(length=1000), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["batches.tenant_id", "batches.id"],
            name="fk_quality_inspections_tenant_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_quality_inspections_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_quality_inspections_tenant_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reviewed_by"],
            ["users.tenant_id", "users.id"],
            name="fk_quality_inspections_tenant_reviewer",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_quality_inspections_tenant_id_id"),
        sa.CheckConstraint(
            "status in ('pending', 'passed', 'failed')",
            name="ck_quality_inspections_status",
        ),
    )
    op.create_index(
        "ix_quality_inspections_tenant_batch",
        "quality_inspections",
        ["tenant_id", "batch_id"],
    )
    op.create_index(
        "ix_quality_inspections_tenant_status",
        "quality_inspections",
        ["tenant_id", "status"],
    )

    op.create_table(
        "quality_certificates",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inspection_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("certificate_type", sa.String(length=80), nullable=False),
        sa.Column("certificate_number", sa.String(length=120), nullable=True),
        sa.Column("issuing_entity", sa.String(length=255), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_id", sa.String(length=64), nullable=True),
        sa.Column("content_type", sa.String(length=80), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["batches.tenant_id", "batches.id"],
            name="fk_quality_certificates_tenant_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_quality_certificates_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "inspection_id"],
            ["quality_inspections.tenant_id", "quality_inspections.id"],
            name="fk_quality_certificates_tenant_inspection",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "uploaded_by"],
            ["users.tenant_id", "users.id"],
            name="fk_quality_certificates_tenant_uploader",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_quality_certificates_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "storage_id", name="uq_quality_certificates_tenant_storage"
        ),
    )
    op.create_index(
        "ix_quality_certificates_tenant_batch",
        "quality_certificates",
        ["tenant_id", "batch_id"],
    )

    permissions = {
        "quality.read": "Read batch quality states, inspections, and certificates.",
        "quality.manage": "Create and complete inspections and manage certificate metadata.",
        "quality.release": "Release or reject batches after quality review.",
    }
    for code, description in permissions.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) "
                "VALUES (gen_random_uuid(), :code, :description) "
                "ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in ("quality.read", "quality.manage", "quality.release"):
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))
    op.drop_index("ix_quality_certificates_tenant_batch", table_name="quality_certificates")
    op.drop_table("quality_certificates")
    op.drop_index("ix_quality_inspections_tenant_status", table_name="quality_inspections")
    op.drop_index("ix_quality_inspections_tenant_batch", table_name="quality_inspections")
    op.drop_table("quality_inspections")
    op.drop_constraint("ck_batches_quality_status", "batches", type_="check")
    op.drop_column("batches", "quality_status")
