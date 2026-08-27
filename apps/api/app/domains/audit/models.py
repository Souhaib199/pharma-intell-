from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKeyConstraint, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, utc_now


class AuditEvent(IDMixin, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "action_code ~ '^[a-z][a-z_]*(\\.[a-z][a-z_]*)+$'",
            name="ck_audit_events_action_code_format",
        ),
        CheckConstraint(
            "target_type ~ '^[a-z][a-z_]*(\\.[a-z][a-z_]*)*$'",
            name="ck_audit_events_target_type_format",
        ),
        ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_audit_events_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        Index("ix_audit_events_tenant_occurred_at", "tenant_id", "occurred_at"),
        Index(
            "ix_audit_events_tenant_action_occurred_at",
            "tenant_id",
            "action_code",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_tenant_actor_occurred_at",
            "tenant_id",
            "actor_user_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_tenant_target_occurred_at",
            "tenant_id",
            "target_type",
            "target_id",
            "occurred_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    # This is a historical identifier by design, so actor deletion cannot erase or null it.
    actor_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    action_code: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default="now()",
    )
    event_metadata: Mapped[dict[str, str]] = mapped_column(
        "metadata",
        JSONB().with_variant(JSON(), "sqlite"),
        nullable=False,
        default=dict,
        server_default="{}",
    )
