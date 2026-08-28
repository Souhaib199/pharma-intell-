"""add hashed pharmacy portal password reset tokens"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0019_portal_password_reset_tokens"
down_revision: str | None = "0018_portal_invitation_email_constraint"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portal_password_reset_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pharmacy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_portal_password_reset_tenant_user",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_portal_password_reset_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_portal_password_reset_tenant_creator",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_portal_password_reset_token_hash"),
    )
    op.create_index(
        "ix_portal_password_reset_user_expiry",
        "portal_password_reset_tokens",
        ["tenant_id", "portal_user_id", "expires_at"],
    )
    op.create_index(
        "ix_portal_password_reset_pharmacy_created",
        "portal_password_reset_tokens",
        ["tenant_id", "pharmacy_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_portal_password_reset_pharmacy_created", table_name="portal_password_reset_tokens"
    )
    op.drop_index("ix_portal_password_reset_user_expiry", table_name="portal_password_reset_tokens")
    op.drop_table("portal_password_reset_tokens")
