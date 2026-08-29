from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin


class CommunicationStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    RETRY_PENDING = "retry_pending"
    SENT = "sent"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class CommunicationChannel(StrEnum):
    EMAIL = "email"


class CommunicationDelivery(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "communication_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending', 'processing', 'retry_pending', 'sent', 'failed', 'dead_letter')",
            name="ck_communication_delivery_status",
        ),
        CheckConstraint("channel in ('email')", name="ck_communication_delivery_channel"),
        CheckConstraint("attempt_count >= 0", name="ck_communication_delivery_attempts"),
        Index("ix_communication_deliveries_status_next", "status", "next_attempt_at"),
        Index("ix_communication_deliveries_lease", "status", "lease_expires_at"),
        Index(
            "ix_communication_deliveries_recipient",
            "recipient_type",
            "recipient_id",
            "created_at",
        ),
        Index("ix_communication_deliveries_deduplication", "deduplication_key", unique=True),
    )

    tenant_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=True
    )
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    template_key: Mapped[str] = mapped_column(String(80), nullable=False)
    deduplication_key: Mapped[str] = mapped_column(String(180), nullable=False)
    channel: Mapped[str] = mapped_column(
        String(16), nullable=False, default=CommunicationChannel.EMAIL.value, server_default="email"
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, server_default="disabled")
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=CommunicationStatus.PENDING.value,
        server_default="pending",
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    encrypted_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
