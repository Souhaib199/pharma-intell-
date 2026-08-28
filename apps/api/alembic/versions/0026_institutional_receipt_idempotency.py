"""Allow cumulative institutional receipts with idempotent retry keys.

Revision ID: 0026_institutional_receipt_idempotency
Revises: 0025_institutional_notification_scope
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0026_institutional_receipt_idempotency"
down_revision: str | None = "0025_institutional_notification_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "institutional_receipts",
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE institutional_receipts "
            "SET idempotency_key = 'legacy-receipt-' || id::text "
            "WHERE idempotency_key IS NULL"
        )
    )
    op.alter_column("institutional_receipts", "idempotency_key", nullable=False)
    op.drop_constraint(
        "uq_institution_receipt_fulfillment_line", "institutional_receipts", type_="unique"
    )
    op.create_unique_constraint(
        "uq_institution_receipt_idempotency",
        "institutional_receipts",
        ["tenant_id", "workspace_id", "idempotency_key"],
    )
    op.create_index(
        "ix_institution_receipts_fulfillment_line",
        "institutional_receipts",
        ["tenant_id", "workspace_id", "fulfillment_line_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_institution_receipts_fulfillment_line", table_name="institutional_receipts")
    op.drop_constraint(
        "uq_institution_receipt_idempotency", "institutional_receipts", type_="unique"
    )
    op.create_unique_constraint(
        "uq_institution_receipt_fulfillment_line",
        "institutional_receipts",
        ["tenant_id", "fulfillment_line_id"],
    )
    op.drop_column("institutional_receipts", "idempotency_key")
