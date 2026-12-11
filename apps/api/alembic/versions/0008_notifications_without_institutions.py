"""notifications address pharmacies only

A portal notification could be addressed to a pharmacy or to an
institution workspace, a hospital or clinic customer from an earlier
design. The institution side was cut in Stage 0, and nothing has written
the column since. It stayed in the schema, in a check constraint that
offered two kinds of portal recipient, in a foreign key and in the portal
index. Whoever read the model next would reasonably think institutions
still receive notifications.

A portal notification now has exactly one kind of recipient, a pharmacy,
and the constraint says so. The downgrade restores the column, the foreign
key and the two-way constraint.

Revision ID: 0008_notif_pharmacy_only
Revises: 0007_identity
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_notif_pharmacy_only"
down_revision: str | Sequence[str] | None = "0007_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_notifications_portal_scope", table_name="notifications")
    op.drop_constraint(
        "fk_notifications_tenant_institution_workspace", "notifications", type_="foreignkey"
    )
    op.drop_constraint("ck_notifications_audience_scope", "notifications", type_="check")
    op.drop_column("notifications", "institution_workspace_id")
    op.create_check_constraint(
        "ck_notifications_audience_scope",
        "notifications",
        "audience = 'internal' or (audience = 'portal' and "
        "portal_user_id is not null and pharmacy_id is not null)",
    )
    op.create_index(
        "ix_notifications_portal_scope",
        "notifications",
        ["tenant_id", "pharmacy_id", "portal_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_portal_scope", table_name="notifications")
    op.drop_constraint("ck_notifications_audience_scope", "notifications", type_="check")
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
    op.create_check_constraint(
        "ck_notifications_audience_scope",
        "notifications",
        "audience = 'internal' or (audience = 'portal' and "
        "portal_user_id is not null and ((pharmacy_id is not null and "
        "institution_workspace_id is null) or (pharmacy_id is null and "
        "institution_workspace_id is not null)))",
    )
    op.create_index(
        "ix_notifications_portal_scope",
        "notifications",
        [
            "tenant_id",
            "institution_workspace_id",
            "pharmacy_id",
            "portal_user_id",
            "created_at",
        ],
    )
