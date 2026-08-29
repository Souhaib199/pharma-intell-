from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin, utc_now


class EventStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"


class NotificationSeverity(StrEnum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    CRITICAL = "critical"


class NotificationAudience(StrEnum):
    INTERNAL = "internal"
    PORTAL = "portal"


class ApplicationEvent(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "application_events"
    __table_args__ = (
        CheckConstraint("length(event_type) between 1 and 120", name="ck_application_events_type"),
        CheckConstraint(
            "length(aggregate_type) between 1 and 64", name="ck_application_events_aggregate_type"
        ),
        CheckConstraint("status in ('pending', 'processed')", name="ck_application_events_status"),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "tenant_id", "deduplication_key", name="uq_application_events_tenant_dedup"
        ),
        Index("ix_application_events_tenant_occurred", "tenant_id", "occurred_at"),
        Index("ix_application_events_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    deduplication_key: Mapped[str] = mapped_column(String(180), nullable=False)
    event_metadata: Mapped[dict] = mapped_column(
        "metadata",
        JSONB().with_variant(JSON(), "sqlite"),
        nullable=False,
        default=dict,
        server_default="{}",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=EventStatus.PENDING.value,
        server_default=EventStatus.PENDING.value,
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Notification(IDMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "length(notification_type) between 1 and 120", name="ck_notifications_type"
        ),
        CheckConstraint("length(title) between 1 and 160", name="ck_notifications_title"),
        CheckConstraint("length(message) between 1 and 500", name="ck_notifications_message"),
        CheckConstraint(
            "severity in ('info', 'success', 'warning', 'critical')",
            name="ck_notifications_severity",
        ),
        CheckConstraint("audience in ('internal', 'portal')", name="ck_notifications_audience"),
        CheckConstraint(
            "audience = 'internal' or (audience = 'portal' and "
            "portal_user_id is not null and ((pharmacy_id is not null and "
            "institution_workspace_id is null) or (pharmacy_id is null and "
            "institution_workspace_id is not null)))",
            name="ck_notifications_audience_scope",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"], ["users.tenant_id", "users.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_notifications_tenant_portal_user",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_notifications_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "institution_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_notifications_tenant_institution_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "deduplication_key", name="uq_notifications_tenant_dedup"),
        Index("ix_notifications_tenant_created", "tenant_id", "created_at"),
        Index("ix_notifications_tenant_read", "tenant_id", "read_at"),
        Index("ix_notifications_tenant_user_created", "tenant_id", "user_id", "created_at"),
        Index(
            "ix_notifications_portal_scope",
            "tenant_id",
            "institution_workspace_id",
            "pharmacy_id",
            "portal_user_id",
            "created_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    notification_type: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=NotificationSeverity.INFO.value,
        server_default=NotificationSeverity.INFO.value,
    )
    audience: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=NotificationAudience.INTERNAL.value,
        server_default="internal",
    )
    required_permission: Mapped[str] = mapped_column(String(120), nullable=False)
    portal_user_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    institution_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    deduplication_key: Mapped[str] = mapped_column(String(180), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"


class MarketplaceConsumerNotificationPreference(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_consumer_notification_preferences"
    __table_args__ = (
        ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="CASCADE"),
        CheckConstraint("channel in ('in_app', 'email')", name="ck_market_pref_channel"),
        UniqueConstraint(
            "consumer_id", "notification_type", "channel", name="uq_market_pref_channel"
        ),
        Index("ix_market_pref_consumer", "consumer_id"),
    )

    consumer_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(80), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
