"""add medicine recall cases and exact batch recipient traceability"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0035_medicine_recall_traceability"
down_revision: str | None = "0034_reconcile_model_constraints"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.create_table(
        "medicine_recall_cases",
        _uuid("id"),
        _uuid("tenant_id"),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("source_authority", sa.String(255), nullable=False),
        sa.Column("official_reference", sa.String(160), nullable=False),
        sa.Column("notice_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target_action_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        _uuid("created_by"),
        _uuid("reviewed_by", nullable=True),
        _uuid("approved_by", nullable=True),
        _uuid("activated_by", nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closure_notes", sa.Text(), nullable=True),
        sa.Column("financial_status", sa.String(24), nullable=False, server_default="none"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_medicine_recall_cases_reference"),
        sa.CheckConstraint(
            "status in ('draft', 'under_review', 'active', 'closing', 'closed', 'cancelled')",
            name="ck_medicine_recall_cases_status",
        ),
        sa.CheckConstraint(
            "financial_status in ('none', 'pending_review', 'credit_note_pending', "
            "'credit_note_issued', 'refund_external', 'resolved')",
            name="ck_medicine_recall_cases_financial_status",
        ),
    )
    op.create_index(
        "ix_medicine_recall_cases_tenant_status", "medicine_recall_cases", ["tenant_id", "status"]
    )
    op.create_index(
        "ix_medicine_recall_cases_tenant_deadline",
        "medicine_recall_cases",
        ["tenant_id", "target_action_deadline"],
    )

    op.create_table(
        "medicine_recall_batches",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recall_case_id"),
        _uuid("product_id"),
        _uuid("batch_id"),
        sa.Column("lot_number_snapshot", sa.String(120), nullable=False),
        sa.Column("expiry_snapshot", sa.Date(), nullable=False),
        sa.Column("quantity_on_hand_at_activation", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="scoped"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recall_case_id"], ["medicine_recall_cases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "tenant_id", "recall_case_id", "batch_id", name="uq_medicine_recall_batches_case_batch"
        ),
        sa.CheckConstraint(
            "status in ('scoped', 'blocked')", name="ck_medicine_recall_batches_status"
        ),
    )
    op.create_index(
        "ix_medicine_recall_batches_tenant_batch",
        "medicine_recall_batches",
        ["tenant_id", "batch_id"],
    )
    op.create_index(
        "ix_medicine_recall_batches_tenant_product",
        "medicine_recall_batches",
        ["tenant_id", "product_id"],
    )

    op.create_table(
        "medicine_recall_recipients",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recall_case_id"),
        _uuid("pharmacy_id", nullable=True),
        _uuid("workspace_id", nullable=True),
        _uuid("order_id"),
        _uuid("delivery_id"),
        _uuid("batch_id"),
        sa.Column("quantity_delivered", sa.Integer(), nullable=False),
        sa.Column("reported_remaining", sa.Integer(), nullable=True),
        sa.Column("quantity_returned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "contact_status", sa.String(28), nullable=False, server_default="pending_contact"
        ),
        sa.Column(
            "acknowledgement_status", sa.String(28), nullable=False, server_default="pending"
        ),
        sa.Column("first_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("contact_notes", sa.Text(), nullable=True),
        _uuid("assigned_to", nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recall_case_id"], ["medicine_recall_cases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pharmacy_id"], ["pharmacies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["workspace_id"], ["customer_workspaces.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "batch_id",
            "delivery_id",
            "pharmacy_id",
            "workspace_id",
            name="uq_medicine_recall_recipients_delivery",
        ),
        sa.CheckConstraint(
            "(pharmacy_id is not null and workspace_id is null) or "
            "(pharmacy_id is null and workspace_id is not null)",
            name="ck_medicine_recall_recipients_customer_owner",
        ),
        sa.CheckConstraint(
            "contact_status in ("
            "'pending_contact', 'contacted', 'acknowledged', 'return_in_progress', "
            "'reconciled', 'no_stock_remaining', 'unreachable')",
            name="ck_medicine_recall_recipients_contact_status",
        ),
        sa.CheckConstraint(
            "acknowledgement_status in ('pending', 'acknowledged', 'stop_sale_acknowledged')",
            name="ck_medicine_recall_recipients_ack_status",
        ),
        sa.CheckConstraint(
            "quantity_delivered >= 0 and (reported_remaining is null or reported_remaining >= 0)",
            name="ck_medicine_recall_recipients_quantities",
        ),
        sa.CheckConstraint("quantity_returned >= 0", name="ck_medicine_recall_recipients_returned"),
    )
    op.create_index(
        "ix_medicine_recall_recipients_tenant_customer",
        "medicine_recall_recipients",
        ["tenant_id", "pharmacy_id", "workspace_id"],
    )
    op.create_index(
        "ix_medicine_recall_recipients_tenant_ack",
        "medicine_recall_recipients",
        ["tenant_id", "acknowledgement_status"],
    )
    op.create_index(
        "ix_medicine_recall_recipients_tenant_delivery",
        "medicine_recall_recipients",
        ["tenant_id", "delivery_id"],
    )

    op.create_table(
        "medicine_recall_acknowledgements",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recipient_id"),
        _uuid("acknowledged_by_user_id", nullable=True),
        _uuid("acknowledged_by_portal_user_id", nullable=True),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("remaining_quantity", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "recipient_id",
            "idempotency_key",
            name="uq_medicine_recall_ack_idempotency",
        ),
        sa.CheckConstraint(
            "channel in ('portal', 'phone', 'manual')", name="ck_medicine_recall_ack_channel"
        ),
    )
    op.create_index(
        "ix_medicine_recall_ack_tenant_recipient",
        "medicine_recall_acknowledgements",
        ["tenant_id", "recipient_id"],
    )

    op.create_table(
        "medicine_recall_returns",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recall_case_id"),
        _uuid("recipient_id"),
        _uuid("product_id"),
        _uuid("batch_id"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        _uuid("location_id"),
        sa.Column("status", sa.String(16), nullable=False, server_default="quarantined"),
        _uuid("received_by"),
        sa.Column(
            "received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["stock_locations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "tenant_id",
            "recipient_id",
            "idempotency_key",
            name="uq_medicine_recall_returns_idempotency",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_medicine_recall_returns_quantity"),
        sa.CheckConstraint(
            "status in ('received', 'quarantined')", name="ck_medicine_recall_returns_status"
        ),
    )
    op.create_index(
        "ix_medicine_recall_returns_tenant_case",
        "medicine_recall_returns",
        ["tenant_id", "recall_case_id"],
    )
    op.create_index(
        "ix_medicine_recall_returns_tenant_batch",
        "medicine_recall_returns",
        ["tenant_id", "batch_id"],
    )

    op.create_table(
        "medicine_recall_financial_links",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recall_case_id"),
        _uuid("recipient_id", nullable=True),
        _uuid("credit_note_id", nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("external_reference", sa.String(160), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        _uuid("linked_by"),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["credit_note_id"], ["credit_notes.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "recipient_id",
            name="uq_medicine_recall_financial_recipient",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "idempotency_key",
            name="uq_medicine_recall_financial_idempotency",
        ),
        sa.CheckConstraint(
            "status in ("
            "'none', 'pending_review', 'credit_note_pending', 'credit_note_issued', "
            "'refund_external', 'resolved')",
            name="ck_medicine_recall_financial_status",
        ),
        sa.CheckConstraint("amount >= 0", name="ck_medicine_recall_financial_amount"),
    )
    op.create_index(
        "ix_medicine_recall_financial_tenant_status",
        "medicine_recall_financial_links",
        ["tenant_id", "status"],
    )

    op.create_table(
        "medicine_recall_timeline",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("recall_case_id"),
        sa.Column("event_type", sa.String(64), nullable=False),
        _uuid("actor_user_id", nullable=True),
        sa.Column(
            "details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"
        ),
    )
    op.create_index(
        "ix_medicine_recall_timeline_tenant_case",
        "medicine_recall_timeline",
        ["tenant_id", "recall_case_id", "created_at"],
    )

    permission_rows = (
        (
            "00000000-0000-0000-0000-00000000a901",
            "quality.recall.read",
            "Read medicine recall cases and traceability.",
        ),
        (
            "00000000-0000-0000-0000-00000000a902",
            "quality.recall.create",
            "Create recall cases and scope affected batches.",
        ),
        (
            "00000000-0000-0000-0000-00000000a903",
            "quality.recall.review",
            "Review recall scope before activation.",
        ),
        (
            "00000000-0000-0000-0000-00000000a904",
            "quality.recall.activate",
            "Activate recalls and block affected batches.",
        ),
        (
            "00000000-0000-0000-0000-00000000a905",
            "quality.recall.contact",
            "Record recall contact and acknowledgement.",
        ),
        (
            "00000000-0000-0000-0000-00000000a906",
            "quality.recall.receive_return",
            "Receive recalled medicine into quarantine.",
        ),
        (
            "00000000-0000-0000-0000-00000000a907",
            "quality.recall.finance",
            "Link recall financial reconciliation records.",
        ),
        (
            "00000000-0000-0000-0000-00000000a908",
            "quality.recall.close",
            "Close recall cases with reconciliation evidence.",
        ),
    )
    permission_insert = sa.text(
        "INSERT INTO permissions (id, code, description) "
        "VALUES (CAST(:id AS uuid), :code, :description) ON CONFLICT (code) DO NOTHING"
    )
    for permission_id, code, description in permission_rows:
        op.execute(
            permission_insert.bindparams(
                id=permission_id,
                code=code,
                description=description,
            )
        )
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT roles.id, permissions.id
            FROM roles CROSS JOIN permissions
            WHERE roles.key = 'tenant_admin'
              AND permissions.code LIKE 'quality.recall.%'
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE code LIKE 'quality.recall.%')"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE code LIKE 'quality.recall.%'"))
    op.drop_index("ix_medicine_recall_timeline_tenant_case", table_name="medicine_recall_timeline")
    op.drop_table("medicine_recall_timeline")
    op.drop_index(
        "ix_medicine_recall_financial_tenant_status", table_name="medicine_recall_financial_links"
    )
    op.drop_table("medicine_recall_financial_links")
    op.drop_index("ix_medicine_recall_returns_tenant_batch", table_name="medicine_recall_returns")
    op.drop_index("ix_medicine_recall_returns_tenant_case", table_name="medicine_recall_returns")
    op.drop_table("medicine_recall_returns")
    op.drop_index(
        "ix_medicine_recall_ack_tenant_recipient", table_name="medicine_recall_acknowledgements"
    )
    op.drop_table("medicine_recall_acknowledgements")
    op.drop_index(
        "ix_medicine_recall_recipients_tenant_delivery", table_name="medicine_recall_recipients"
    )
    op.drop_index(
        "ix_medicine_recall_recipients_tenant_ack", table_name="medicine_recall_recipients"
    )
    op.drop_index(
        "ix_medicine_recall_recipients_tenant_customer", table_name="medicine_recall_recipients"
    )
    op.drop_table("medicine_recall_recipients")
    op.drop_index("ix_medicine_recall_batches_tenant_product", table_name="medicine_recall_batches")
    op.drop_index("ix_medicine_recall_batches_tenant_batch", table_name="medicine_recall_batches")
    op.drop_table("medicine_recall_batches")
    op.drop_index("ix_medicine_recall_cases_tenant_deadline", table_name="medicine_recall_cases")
    op.drop_index("ix_medicine_recall_cases_tenant_status", table_name="medicine_recall_cases")
    op.drop_table("medicine_recall_cases")
