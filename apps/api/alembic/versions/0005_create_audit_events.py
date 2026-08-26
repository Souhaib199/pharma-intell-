"""create append-only security audit events

Revision ID: 0005_create_audit_events
Revises: 0004_create_authentication_foundation
Create Date: 2026-08-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_create_audit_events"
down_revision: str | None = "0004_create_authentication_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_code", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action_code ~ '^[a-z]+(\\.[a-z_]+)+$'",
            name="ck_audit_events_action_code_format",
        ),
        sa.CheckConstraint(
            "target_type ~ '^[a-z]+(\\.[a-z_]+)*$'",
            name="ck_audit_events_target_type_format",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_audit_events_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_events_tenant_occurred_at",
        "audit_events",
        ["tenant_id", "occurred_at"],
    )
    op.create_index(
        "ix_audit_events_tenant_action_occurred_at",
        "audit_events",
        ["tenant_id", "action_code", "occurred_at"],
    )
    op.create_index(
        "ix_audit_events_tenant_actor_occurred_at",
        "audit_events",
        ["tenant_id", "actor_user_id", "occurred_at"],
    )
    op.create_index(
        "ix_audit_events_tenant_target_occurred_at",
        "audit_events",
        ["tenant_id", "target_type", "target_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_tenant_target_occurred_at", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_actor_occurred_at", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_action_occurred_at", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_occurred_at", table_name="audit_events")
    op.drop_table("audit_events")
