"""action center

Every divergence the system detects becomes an Action with an owner, a due
date, required evidence and a controlled closure. The transition log is
append-only and is what the staff performance view is computed from, so it
carries no delete path of its own.

`uq_actions_tenant_dedupe` is what makes detection idempotent: a cycle count
that runs nightly re-detects the same variance every night and must update one
row, not create thirty. Children reference the composite
(tenant_id, action_id) rather than the bare id, so a row cannot be attached
to an Action in another tenant even if row level security were somehow
bypassed.

Revision ID: 0004_actions
Revises: 0003_mfa
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_actions"
down_revision: str | Sequence[str] | None = "0003_mfa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "actions",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.Column("trigger_code", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=60), nullable=True),
        sa.Column("source_id", sa.UUID(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column("assigned_role", sa.String(length=60), nullable=False),
        sa.Column("assigned_user_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requires_evidence", sa.Boolean(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=True),
        sa.Column("closure_note", sa.Text(), nullable=True),
        sa.Column("reopened_count", sa.Integer(), nullable=False),
        sa.Column("excused_minutes", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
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
            "severity in ('low','normal','high','critical')", name="ck_actions_severity"
        ),
        sa.CheckConstraint(
            "status in ('open','assigned','acknowledged','in_progress','pending_review','closed','rejected')",
            name="ck_actions_status",
        ),
        sa.ForeignKeyConstraint(["assigned_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "dedupe_key", name="uq_actions_tenant_dedupe"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_actions_tenant_id_id"),
    )
    op.create_index(
        "ix_actions_tenant_assignee", "actions", ["tenant_id", "assigned_user_id"], unique=False
    )
    op.create_index("ix_actions_tenant_due", "actions", ["tenant_id", "due_at"], unique=False)
    op.create_index("ix_actions_tenant_status", "actions", ["tenant_id", "status"], unique=False)
    op.create_table(
        "action_evidence",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("action_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("submitted_by", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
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
            "(document_id is not null) or (note is not null)", name="ck_action_evidence_has_content"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "action_id"], ["actions.tenant_id", "actions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_action_evidence_action", "action_evidence", ["tenant_id", "action_id"], unique=False
    )
    op.create_table(
        "action_transitions",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("action_id", sa.UUID(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "action_id"], ["actions.tenant_id", "actions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "action_id", "sequence", name="uq_action_transitions_sequence"
        ),
    )
    op.create_index(
        "ix_action_transitions_action",
        "action_transitions",
        ["tenant_id", "action_id"],
        unique=False,
    )

    for table in ("actions", "action_transitions", "action_evidence"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (
                tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
                OR current_setting('app.platform_scope', true) = 'on'
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
                OR current_setting('app.platform_scope', true) = 'on'
            )
            """
        )


def downgrade() -> None:
    op.drop_index("ix_action_transitions_action", table_name="action_transitions")
    op.drop_table("action_transitions")
    op.drop_index("ix_action_evidence_action", table_name="action_evidence")
    op.drop_table("action_evidence")
    op.drop_index("ix_actions_tenant_status", table_name="actions")
    op.drop_index("ix_actions_tenant_due", table_name="actions")
    op.drop_index("ix_actions_tenant_assignee", table_name="actions")
    op.drop_table("actions")
