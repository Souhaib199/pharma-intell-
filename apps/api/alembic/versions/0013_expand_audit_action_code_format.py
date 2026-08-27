"""allow underscore-separated audit action resource names

Revision ID: 0013_expand_audit_action_code_format
Revises: 0012_create_purchasing_foundation
Create Date: 2026-08-27

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013_expand_audit_action_code_format"
down_revision: str | None = "0012_create_purchasing_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_audit_events_action_code_format", "audit_events", type_="check")
    op.create_check_constraint(
        "ck_audit_events_action_code_format",
        "audit_events",
        "action_code ~ '^[a-z][a-z_]*(\\.[a-z][a-z_]*)+$'",
    )
    op.drop_constraint("ck_audit_events_target_type_format", "audit_events", type_="check")
    op.create_check_constraint(
        "ck_audit_events_target_type_format",
        "audit_events",
        "target_type ~ '^[a-z][a-z_]*(\\.[a-z][a-z_]*)*$'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_audit_events_target_type_format", "audit_events", type_="check")
    op.create_check_constraint(
        "ck_audit_events_target_type_format",
        "audit_events",
        "target_type ~ '^[a-z]+(\\.[a-z_]+)*$'",
    )
    op.drop_constraint("ck_audit_events_action_code_format", "audit_events", type_="check")
    op.create_check_constraint(
        "ck_audit_events_action_code_format",
        "audit_events",
        "action_code ~ '^[a-z]+(\\.[a-z_]+)+$'",
    )
