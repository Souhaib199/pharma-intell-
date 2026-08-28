"""create management intelligence and notification foundation

Revision ID: 0016_create_intelligence_notifications
Revises: 0015_create_quality_foundation
Create Date: 2026-08-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0016_create_intelligence_notifications"
down_revision: str | None = "0015_create_quality_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "application_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=120), nullable=False),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deduplication_key", sa.String(length=180), nullable=False),
        sa.Column(
            "metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"
        ),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "deduplication_key", name="uq_application_events_tenant_dedup"
        ),
        sa.CheckConstraint(
            "length(event_type) between 1 and 120", name="ck_application_events_type"
        ),
        sa.CheckConstraint(
            "length(aggregate_type) between 1 and 64", name="ck_application_events_aggregate_type"
        ),
        sa.CheckConstraint(
            "status in ('pending', 'processed')", name="ck_application_events_status"
        ),
    )
    op.create_index(
        "ix_application_events_tenant_occurred", "application_events", ["tenant_id", "occurred_at"]
    )
    op.create_index(
        "ix_application_events_tenant_status", "application_events", ["tenant_id", "status"]
    )

    op.create_table(
        "notifications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notification_type", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="info"),
        sa.Column("required_permission", sa.String(length=120), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deduplication_key", sa.String(length=180), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"], ["users.tenant_id", "users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "deduplication_key", name="uq_notifications_tenant_dedup"),
        sa.CheckConstraint(
            "length(notification_type) between 1 and 120", name="ck_notifications_type"
        ),
        sa.CheckConstraint("length(title) between 1 and 160", name="ck_notifications_title"),
        sa.CheckConstraint("length(message) between 1 and 500", name="ck_notifications_message"),
        sa.CheckConstraint(
            "severity in ('info', 'success', 'warning', 'critical')",
            name="ck_notifications_severity",
        ),
    )
    op.create_index("ix_notifications_tenant_created", "notifications", ["tenant_id", "created_at"])
    op.create_index("ix_notifications_tenant_read", "notifications", ["tenant_id", "read_at"])
    op.create_index(
        "ix_notifications_tenant_user_created",
        "notifications",
        ["tenant_id", "user_id", "created_at"],
    )

    permissions = {
        "intelligence.read": "Read tenant-scoped management intelligence.",
        "notifications.read": "Read tenant-scoped operational notifications.",
        "notifications.manage": "Manage tenant-scoped notification state.",
    }
    for code, description in permissions.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) VALUES "
                "(gen_random_uuid(), :code, :description) ON CONFLICT (code) "
                "DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) SELECT "
                "roles.id, permissions.id FROM roles CROSS JOIN permissions WHERE "
                "roles.key = 'tenant_admin' AND permissions.code = :code ON CONFLICT "
                "(role_id, permission_id) DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in ("intelligence.read", "notifications.read", "notifications.manage"):
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN (SELECT id "
                "FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))
    op.drop_index("ix_notifications_tenant_user_created", table_name="notifications")
    op.drop_index("ix_notifications_tenant_read", table_name="notifications")
    op.drop_index("ix_notifications_tenant_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_application_events_tenant_status", table_name="application_events")
    op.drop_index("ix_application_events_tenant_occurred", table_name="application_events")
    op.drop_table("application_events")
