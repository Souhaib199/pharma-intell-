"""Add customer-safe institutional notification scope.

Revision ID: 0025_institutional_notification_scope
Revises: 0024_institutional_commercial_completion
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0025_institutional_notification_scope"
down_revision: str | None = "0024_institutional_commercial_completion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("institution_workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_notifications_tenant_institution_workspace",
        "notifications",
        "customer_workspaces",
        ["tenant_id", "institution_workspace_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("ck_notifications_audience_scope", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_audience_scope",
        "notifications",
        "audience = 'internal' or (audience = 'portal' and "
        "portal_user_id is not null and ((pharmacy_id is not null and "
        "institution_workspace_id is null) or (pharmacy_id is null and "
        "institution_workspace_id is not null)))",
    )
    op.drop_index("ix_notifications_portal_scope", table_name="notifications")
    op.create_index(
        "ix_notifications_portal_scope",
        "notifications",
        ["tenant_id", "institution_workspace_id", "pharmacy_id", "portal_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_portal_scope", table_name="notifications")
    op.create_index(
        "ix_notifications_portal_scope",
        "notifications",
        ["tenant_id", "pharmacy_id", "portal_user_id", "created_at"],
    )
    op.drop_constraint("ck_notifications_audience_scope", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_audience_scope",
        "notifications",
        "audience = 'internal' or (audience = 'portal' and "
        "portal_user_id is not null and pharmacy_id is not null)",
    )
    op.drop_constraint(
        "fk_notifications_tenant_institution_workspace", "notifications", type_="foreignkey"
    )
    op.drop_column("notifications", "institution_workspace_id")
