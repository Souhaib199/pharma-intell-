"""Add leased outbox processing and encrypted delivery payloads."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0031_communications_delivery_operations"
down_revision: str | None = "0030_operations_communications_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_communication_delivery_status", "communication_deliveries", type_="check"
    )
    op.create_check_constraint(
        "ck_communication_delivery_status",
        "communication_deliveries",
        "status in ('pending', 'processing', 'retry_pending', 'sent', 'failed', 'dead_letter')",
    )
    op.add_column(
        "communication_deliveries",
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "communication_deliveries",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "communication_deliveries",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "communication_deliveries", sa.Column("provider_message_id", sa.String(255), nullable=True)
    )
    op.add_column(
        "communication_deliveries", sa.Column("encrypted_payload", sa.Text(), nullable=True)
    )
    op.create_index(
        "ix_communication_deliveries_lease",
        "communication_deliveries",
        ["status", "lease_expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_communication_deliveries_lease", table_name="communication_deliveries")
    op.drop_column("communication_deliveries", "encrypted_payload")
    op.drop_column("communication_deliveries", "provider_message_id")
    op.drop_column("communication_deliveries", "lease_expires_at")
    op.drop_column("communication_deliveries", "processing_started_at")
    op.drop_column("communication_deliveries", "last_attempt_at")
    op.drop_constraint(
        "ck_communication_delivery_status", "communication_deliveries", type_="check"
    )
    op.create_check_constraint(
        "ck_communication_delivery_status",
        "communication_deliveries",
        "status in ('pending', 'sent', 'failed')",
    )
