from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin, utc_now


class RecallStatus(StrEnum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    ACTIVE = "active"
    CLOSING = "closing"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class RecallBatchStatus(StrEnum):
    SCOPED = "scoped"
    BLOCKED = "blocked"


class RecallContactStatus(StrEnum):
    PENDING_CONTACT = "pending_contact"
    CONTACTED = "contacted"
    ACKNOWLEDGED = "acknowledged"
    RETURN_IN_PROGRESS = "return_in_progress"
    RECONCILED = "reconciled"
    NO_STOCK_REMAINING = "no_stock_remaining"
    UNREACHABLE = "unreachable"


class RecallAcknowledgementStatus(StrEnum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    STOP_SALE_ACKNOWLEDGED = "stop_sale_acknowledged"


class RecallFinancialStatus(StrEnum):
    NONE = "none"
    PENDING_REVIEW = "pending_review"
    CREDIT_NOTE_PENDING = "credit_note_pending"
    CREDIT_NOTE_ISSUED = "credit_note_issued"
    REFUND_EXTERNAL = "refund_external"
    RESOLVED = "resolved"


class RecallReturnStatus(StrEnum):
    RECEIVED = "received"
    QUARANTINED = "quarantined"


class MedicineRecallCase(IDMixin, TimestampMixin, Base):
    __tablename__ = "medicine_recall_cases"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft', 'under_review', 'active', 'closing', 'closed', 'cancelled')",
            name="ck_medicine_recall_cases_status",
        ),
        CheckConstraint(
            "financial_status in ('none', 'pending_review', 'credit_note_pending', "
            "'credit_note_issued', 'refund_external', 'resolved')",
            name="ck_medicine_recall_cases_financial_status",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        UniqueConstraint("tenant_id", "reference", name="uq_medicine_recall_cases_reference"),
        Index("ix_medicine_recall_cases_tenant_status", "tenant_id", "status"),
        Index("ix_medicine_recall_cases_tenant_deadline", "tenant_id", "target_action_deadline"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RecallStatus.DRAFT.value, server_default="draft"
    )
    source_authority: Mapped[str] = mapped_column(String(255), nullable=False)
    official_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    notice_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    target_action_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    reviewed_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    approved_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    activated_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    financial_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=RecallFinancialStatus.NONE.value, server_default="none"
    )


class MedicineRecallBatch(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "medicine_recall_batches"
    __table_args__ = (
        CheckConstraint(
            "status in ('scoped', 'blocked')", name="ck_medicine_recall_batches_status"
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["recall_case_id"], ["medicine_recall_cases.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "tenant_id", "recall_case_id", "batch_id", name="uq_medicine_recall_batches_case_batch"
        ),
        Index("ix_medicine_recall_batches_tenant_batch", "tenant_id", "batch_id"),
        Index("ix_medicine_recall_batches_tenant_product", "tenant_id", "product_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recall_case_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    lot_number_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    expiry_snapshot: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_on_hand_at_activation: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=RecallBatchStatus.SCOPED.value, server_default="scoped"
    )


class MedicineRecallRecipient(IDMixin, TimestampMixin, Base):
    __tablename__ = "medicine_recall_recipients"
    __table_args__ = (
        CheckConstraint(
            "contact_status in ('pending_contact', 'contacted', 'acknowledged', "
            "'return_in_progress', 'reconciled', 'no_stock_remaining', 'unreachable')",
            name="ck_medicine_recall_recipients_contact_status",
        ),
        CheckConstraint(
            "acknowledgement_status in ('pending', 'acknowledged', 'stop_sale_acknowledged')",
            name="ck_medicine_recall_recipients_ack_status",
        ),
        CheckConstraint(
            "quantity_delivered >= 0 and (reported_remaining is null or reported_remaining >= 0)",
            name="ck_medicine_recall_recipients_quantities",
        ),
        CheckConstraint("quantity_returned >= 0", name="ck_medicine_recall_recipients_returned"),
        CheckConstraint(
            "(pharmacy_id is not null and workspace_id is null) or "
            "(pharmacy_id is null and workspace_id is not null)",
            name="ck_medicine_recall_recipients_customer_owner",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["recall_case_id"], ["medicine_recall_cases.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["pharmacy_id"], ["pharmacies.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["workspace_id"], ["customer_workspaces.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "batch_id",
            "delivery_id",
            "pharmacy_id",
            "workspace_id",
            name="uq_medicine_recall_recipients_delivery",
        ),
        Index(
            "ix_medicine_recall_recipients_tenant_customer",
            "tenant_id",
            "pharmacy_id",
            "workspace_id",
        ),
        Index("ix_medicine_recall_recipients_tenant_ack", "tenant_id", "acknowledgement_status"),
        Index("ix_medicine_recall_recipients_tenant_delivery", "tenant_id", "delivery_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recall_case_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    workspace_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    delivery_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity_delivered: Mapped[int] = mapped_column(Integer, nullable=False)
    reported_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity_returned: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    contact_status: Mapped[str] = mapped_column(
        String(28),
        nullable=False,
        default=RecallContactStatus.PENDING_CONTACT.value,
        server_default="pending_contact",
    )
    acknowledgement_status: Mapped[str] = mapped_column(
        String(28),
        nullable=False,
        default=RecallAcknowledgementStatus.PENDING.value,
        server_default="pending",
    )
    first_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contact_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_to: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)


class MedicineRecallAcknowledgement(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "medicine_recall_acknowledgements"
    __table_args__ = (
        CheckConstraint(
            "channel in ('portal', 'phone', 'manual')", name="ck_medicine_recall_ack_channel"
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        UniqueConstraint(
            "tenant_id",
            "recipient_id",
            "idempotency_key",
            name="uq_medicine_recall_ack_idempotency",
        ),
        Index("ix_medicine_recall_ack_tenant_recipient", "tenant_id", "recipient_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    acknowledged_by_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    acknowledged_by_portal_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    remaining_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class MedicineRecallReturn(IDMixin, TimestampMixin, Base):
    __tablename__ = "medicine_recall_returns"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_medicine_recall_returns_quantity"),
        CheckConstraint(
            "status in ('received', 'quarantined')", name="ck_medicine_recall_returns_status"
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["location_id"], ["stock_locations.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "tenant_id",
            "recipient_id",
            "idempotency_key",
            name="uq_medicine_recall_returns_idempotency",
        ),
        Index("ix_medicine_recall_returns_tenant_case", "tenant_id", "recall_case_id"),
        Index("ix_medicine_recall_returns_tenant_batch", "tenant_id", "batch_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recall_case_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=RecallReturnStatus.QUARANTINED.value,
        server_default="quarantined",
    )
    received_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicineRecallFinancialLink(IDMixin, TimestampMixin, Base):
    __tablename__ = "medicine_recall_financial_links"
    __table_args__ = (
        CheckConstraint(
            "status in ('none', 'pending_review', 'credit_note_pending', 'credit_note_issued', "
            "'refund_external', 'resolved')",
            name="ck_medicine_recall_financial_status",
        ),
        CheckConstraint("amount >= 0", name="ck_medicine_recall_financial_amount"),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["recipient_id"], ["medicine_recall_recipients.id"], ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(["credit_note_id"], ["credit_notes.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "recipient_id",
            name="uq_medicine_recall_financial_recipient",
        ),
        UniqueConstraint(
            "tenant_id",
            "recall_case_id",
            "idempotency_key",
            name="uq_medicine_recall_financial_idempotency",
        ),
        Index("ix_medicine_recall_financial_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recall_case_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recipient_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    credit_note_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    external_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class MedicineRecallTimeline(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "medicine_recall_timeline"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["recall_case_id"], ["medicine_recall_cases.id"], ondelete="RESTRICT"),
        Index(
            "ix_medicine_recall_timeline_tenant_case", "tenant_id", "recall_case_id", "created_at"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    recall_case_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    details: Mapped[dict] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), nullable=False, default=dict, server_default="{}"
    )
