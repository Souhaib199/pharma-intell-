"""create tenant-owned pharmacies table

Revision ID: 0006_create_pharmacies
Revises: 0005_create_audit_events
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_create_pharmacies"
down_revision: str | None = "0005_create_audit_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pharmacies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("trade_name", sa.String(length=255), nullable=True),
        sa.Column("customer_code", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="DZ", nullable=False),
        sa.Column("region_code", sa.String(length=32), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("locality", sa.String(length=120), nullable=True),
        sa.Column("postal_address", sa.String(length=500), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("business_phone", sa.String(length=32), nullable=True),
        sa.Column("business_email", sa.String(length=320), nullable=True),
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
        sa.CheckConstraint(
            "customer_code = upper(customer_code) and customer_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_pharmacies_customer_code_format",
        ),
        sa.CheckConstraint(
            "status in ('active', 'inactive', 'suspended')", name="ck_pharmacies_status"
        ),
        sa.CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_pharmacies_country_code_format",
        ),
        sa.CheckConstraint(
            "(latitude is null and longitude is null) or "
            "(latitude is not null and longitude is not null)",
            name="ck_pharmacies_coordinates_pair",
        ),
        sa.CheckConstraint("latitude between -90 and 90", name="ck_pharmacies_latitude_range"),
        sa.CheckConstraint("longitude between -180 and 180", name="ck_pharmacies_longitude_range"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_pharmacies_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacies_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "customer_code", name="uq_pharmacies_tenant_id_customer_code"
        ),
    )
    op.create_index("ix_pharmacies_tenant_id", "pharmacies", ["tenant_id"], unique=False)
    op.create_index(
        "ix_pharmacies_tenant_id_status", "pharmacies", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_pharmacies_tenant_id_region", "pharmacies", ["tenant_id", "region_code"], unique=False
    )
    op.create_index(
        "ix_pharmacies_tenant_id_locality", "pharmacies", ["tenant_id", "locality"], unique=False
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, description)
            VALUES
                ('00000000-0000-0000-0000-000000000601', 'pharmacies.read',
                 'Read pharmacies in the current tenant.'),
                ('00000000-0000-0000-0000-000000000602', 'pharmacies.manage',
                 'Create and manage pharmacies in the current tenant.')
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
              AND permissions.code IN ('pharmacies.read', 'pharmacies.manage')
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
                SELECT id FROM permissions WHERE code IN ('pharmacies.read', 'pharmacies.manage')
            )
            """
        )
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE code IN ('pharmacies.read', 'pharmacies.manage')")
    )
    op.drop_index("ix_pharmacies_tenant_id_locality", table_name="pharmacies")
    op.drop_index("ix_pharmacies_tenant_id_region", table_name="pharmacies")
    op.drop_index("ix_pharmacies_tenant_id_status", table_name="pharmacies")
    op.drop_index("ix_pharmacies_tenant_id", table_name="pharmacies")
    op.drop_table("pharmacies")
