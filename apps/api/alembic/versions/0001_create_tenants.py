"""create tenants table

Revision ID: 0001_create_tenants
Revises:
Create Date: 2026-08-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_create_tenants"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="DZ", nullable=False),
        sa.Column(
            "default_currency_code",
            sa.String(length=3),
            server_default="DZD",
            nullable=False,
        ),
        sa.Column(
            "default_timezone",
            sa.String(length=64),
            server_default="Africa/Algiers",
            nullable=False,
        ),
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
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'",
            name="ck_tenants_slug_format",
        ),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_tenants_status"),
        sa.CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_tenants_country_code_format",
        ),
        sa.CheckConstraint(
            "default_currency_code = upper(default_currency_code) "
            "and length(default_currency_code) = 3",
            name="ck_tenants_currency_code_format",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tenants_slug", "tenants", ["slug"], unique=True)
    op.create_index("ix_tenants_status", "tenants", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_tenants_status", table_name="tenants")
    op.drop_index("ix_tenants_slug", table_name="tenants")
    op.drop_table("tenants")
