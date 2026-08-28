"""create pharmacy customer portal foundation

Revision ID: 0017_create_pharmacy_portal_foundation
Revises: 0016_create_intelligence_notifications
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0017_create_pharmacy_portal_foundation"
down_revision: str | None = "0016_create_intelligence_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=False,
        server_default=sa.text("gen_random_uuid()"),
    )


def upgrade() -> None:
    op.create_table(
        "portal_users",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("normalized_email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_portal_users_tenant_id_id"),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_portal_users_status"),
        sa.CheckConstraint(
            "normalized_email = lower(normalized_email)", name="ck_portal_users_email_lowercase"
        ),
    )
    op.create_index("ix_portal_users_email", "portal_users", ["normalized_email"], unique=True)
    op.create_index("ix_portal_users_tenant_status", "portal_users", ["tenant_id", "status"])

    op.create_table(
        "pharmacy_memberships",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pharmacy_memberships_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "portal_user_id", name="uq_pharmacy_memberships_user"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "portal_user_id",
            name="uq_pharmacy_memberships_pharmacy_user",
        ),
        sa.CheckConstraint(
            "role in ('pharmacy_admin', 'buyer', 'viewer')", name="ck_pharmacy_memberships_role"
        ),
        sa.CheckConstraint(
            "status in ('active', 'disabled')", name="ck_pharmacy_memberships_status"
        ),
    )
    op.create_index(
        "ix_pharmacy_memberships_tenant_pharmacy_status",
        "pharmacy_memberships",
        ["tenant_id", "pharmacy_id", "status"],
    )

    op.create_table(
        "portal_invitations",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("normalized_email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_portal_invitations_token_hash"),
        sa.CheckConstraint(
            "role in ('pharmacy_admin', 'buyer', 'viewer')", name="ck_portal_invitations_role"
        ),
    )
    op.create_index(
        "ix_portal_invitations_tenant_pharmacy",
        "portal_invitations",
        ["tenant_id", "pharmacy_id", "created_at"],
    )
    op.create_index(
        "ix_portal_invitations_email", "portal_invitations", ["normalized_email", "expires_at"]
    )

    op.create_table(
        "portal_sessions",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_portal_sessions_token_hash", "portal_sessions", ["token_hash"], unique=True)
    op.create_index(
        "ix_portal_sessions_user_revoked", "portal_sessions", ["portal_user_id", "revoked_at"]
    )
    op.create_index("ix_portal_sessions_expires_at", "portal_sessions", ["expires_at"])

    op.create_table(
        "portal_order_idempotency",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "portal_user_id",
            "idempotency_key",
            name="uq_portal_order_idempotency_scope_key",
        ),
    )
    op.create_index(
        "ix_portal_order_idempotency_expiry", "portal_order_idempotency", ["expires_at"]
    )

    op.add_column(
        "notifications",
        sa.Column("audience", sa.String(16), nullable=False, server_default="internal"),
    )
    op.add_column(
        "notifications", sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column(
        "notifications", sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_notifications_tenant_portal_user",
        "notifications",
        "portal_users",
        ["tenant_id", "portal_user_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_notifications_tenant_pharmacy",
        "notifications",
        "pharmacies",
        ["tenant_id", "pharmacy_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_notifications_audience", "notifications", "audience in ('internal', 'portal')"
    )
    op.create_check_constraint(
        "ck_notifications_audience_scope",
        "notifications",
        "audience = 'internal' or (portal_user_id is not null and pharmacy_id is not null)",
    )
    op.create_index(
        "ix_notifications_portal_scope",
        "notifications",
        ["tenant_id", "pharmacy_id", "portal_user_id", "created_at"],
    )

    op.execute(
        sa.text(
            "INSERT INTO permissions (id, code, description) VALUES "
            "(gen_random_uuid(), 'portal.access.manage', "
            "'Manage pharmacy customer portal access.') "
            "ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) SELECT roles.id, permissions.id "
            "FROM roles CROSS JOIN permissions WHERE roles.key = 'tenant_admin' "
            "AND permissions.code = 'portal.access.manage' ON CONFLICT DO NOTHING"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE code = 'portal.access.manage')"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE code = 'portal.access.manage'"))
    op.drop_index("ix_notifications_portal_scope", table_name="notifications")
    op.drop_constraint("ck_notifications_audience_scope", "notifications", type_="check")
    op.drop_constraint("ck_notifications_audience", "notifications", type_="check")
    op.drop_constraint("fk_notifications_tenant_pharmacy", "notifications", type_="foreignkey")
    op.drop_constraint("fk_notifications_tenant_portal_user", "notifications", type_="foreignkey")
    op.drop_column("notifications", "pharmacy_id")
    op.drop_column("notifications", "portal_user_id")
    op.drop_column("notifications", "audience")
    op.drop_index("ix_portal_order_idempotency_expiry", table_name="portal_order_idempotency")
    op.drop_table("portal_order_idempotency")
    op.drop_index("ix_portal_sessions_expires_at", table_name="portal_sessions")
    op.drop_index("ix_portal_sessions_user_revoked", table_name="portal_sessions")
    op.drop_index("ix_portal_sessions_token_hash", table_name="portal_sessions")
    op.drop_table("portal_sessions")
    op.drop_index("ix_portal_invitations_email", table_name="portal_invitations")
    op.drop_index("ix_portal_invitations_tenant_pharmacy", table_name="portal_invitations")
    op.drop_table("portal_invitations")
    op.drop_index(
        "ix_pharmacy_memberships_tenant_pharmacy_status", table_name="pharmacy_memberships"
    )
    op.drop_table("pharmacy_memberships")
    op.drop_index("ix_portal_users_tenant_status", table_name="portal_users")
    op.drop_index("ix_portal_users_email", table_name="portal_users")
    op.drop_table("portal_users")
