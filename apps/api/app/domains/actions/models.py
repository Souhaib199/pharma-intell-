"""Action Center.

An exception that nobody owns is an exception that does not get fixed. Every
divergence the system detects — a batch shelved without release, an invoice
that does not match its receipt, a count variance, a payment past term —
becomes an Action with an owner, a due date, required evidence and a
controlled closure.

Three things this model insists on:

- **Overdue is computed, not stored.** An action can be In Progress *and*
  overdue; those are different facts. A status column cannot hold both, and
  the KPI needs to tell "late" apart from "abandoned".

- **Nothing is deleted.** Rejected and reopened work keeps its history. The
  transition log is the record of who did what and when, and it is what the
  performance score is computed from.

- **Creation is idempotent.** A detection that repeats every time a cycle
  count runs must update one Action, not spawn a hundred. That is what
  `dedupe_key` is for.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin, as_utc

ACTION_STATUSES = (
    "open",
    "assigned",
    "acknowledged",
    "in_progress",
    "pending_review",
    "closed",
    "rejected",
)

ACTION_SEVERITIES = ("low", "normal", "high", "critical")


class Action(IDMixin, TimestampMixin, Base):
    __tablename__ = "actions"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        CheckConstraint(
            "status in ('open','assigned','acknowledged','in_progress',"
            "'pending_review','closed','rejected')",
            name="ck_actions_status",
        ),
        CheckConstraint(
            "severity in ('low','normal','high','critical')", name="ck_actions_severity"
        ),
        # One open Action per detected condition. A repeating detection
        # updates the existing row instead of creating another.
        UniqueConstraint("tenant_id", "dedupe_key", name="uq_actions_tenant_dedupe"),
        Index("ix_actions_tenant_status", "tenant_id", "status"),
        Index("ix_actions_tenant_assignee", "tenant_id", "assigned_user_id"),
        Index("ix_actions_tenant_due", "tenant_id", "due_at"),
        UniqueConstraint("tenant_id", "id", name="uq_actions_tenant_id_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    reference: Mapped[str] = mapped_column(String(32), nullable=False)

    trigger_code: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: The record that caused this, so the Action links back to the batch,
    #: invoice or delivery it is about.
    source_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    source_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)

    #: Stable identity of the detected condition, for idempotent creation.
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)

    #: Who should deal with it. The role is the durable answer; the person
    #: is who it currently sits with.
    assigned_role: Mapped[str] = mapped_column(String(60), nullable=False)
    assigned_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    requires_evidence: Mapped[bool] = mapped_column(nullable=False, default=False)
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    closure_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: Reopened work counts against quality, so it is kept on the row rather
    #: than recomputed from the log every time a score is produced.
    reopened_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    #: Delay the owner did not control — waiting on a supplier, say. Excluded
    #: from the resolution time in the performance score.
    excused_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    def is_overdue_at(self, now: datetime) -> bool:
        """Overdue is a computed flag, never a status.

        An action can be in progress and overdue at the same time, and the
        KPI needs to tell late apart from abandoned.
        """
        if self.due_at is None or self.closed_at is not None:
            return False
        return as_utc(self.due_at) < as_utc(now)


class ActionTransition(IDMixin, Base):
    """Append-only history. This is what the performance score reads."""

    __tablename__ = "action_transitions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "action_id"],
            ["actions.tenant_id", "actions.id"],
            ondelete="CASCADE",
        ),
        # The order of the history must not depend on clock resolution. A
        # detection that raises and immediately assigns writes two rows in
        # the same instant, and a UUID primary key breaks that tie at random.
        # Unique rather than merely indexed: if two people move the same
        # action at once, one transaction loses, which is the correct outcome.
        UniqueConstraint(
            "tenant_id", "action_id", "sequence", name="uq_action_transitions_sequence"
        ),
        Index("ix_action_transitions_action", "tenant_id", "action_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    action_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ActionEvidence(IDMixin, TimestampMixin, Base):
    """What proves the work was done. Required before closing where policy says so."""

    __tablename__ = "action_evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "action_id"],
            ["actions.tenant_id", "actions.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(document_id is not null) or (note is not null)",
            name="ck_action_evidence_has_content",
        ),
        Index("ix_action_evidence_action", "tenant_id", "action_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    action_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    document_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
