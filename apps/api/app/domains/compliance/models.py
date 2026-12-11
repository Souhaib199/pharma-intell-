"""The house's own papers that expire: licences and cahiers des charges.

A wholesaler's authorisation is renewed every two years and its cahier des
charges is updated and approved every year by the technical director. Miss
either date and the business is trading without the paper an inspector asks
for first. Nothing in the platform recorded them, so nothing could warn.

Each row is one paper as issued, with the expiry date printed on it and how
many days ahead someone wants to be told. The warning period is set per
paper by whoever records it: how long a renewal takes depends on the
administration and the file, and the platform has no figure for that.

A renewed paper is a new row that replaces the old one, so the history of
every version stays. Nothing is deleted: a paper that no longer applies is
withdrawn with a reason.
"""

from datetime import date
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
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
from app.db.mixins import IDMixin, TimestampMixin


class RegulatoryDocumentType(StrEnum):
    LICENCE = "licence"
    CAHIER_DES_CHARGES = "cahier_des_charges"
    OTHER = "other"


class RegulatoryDocumentStatus(StrEnum):
    CURRENT = "current"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class RegulatoryDocument(IDMixin, TimestampMixin, Base):
    __tablename__ = "regulatory_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type in ('licence', 'cahier_des_charges', 'other')",
            name="ck_regulatory_documents_type",
        ),
        CheckConstraint(
            "status in ('current', 'superseded', 'withdrawn')",
            name="ck_regulatory_documents_status",
        ),
        CheckConstraint(
            "notice_days > 0 and notice_days <= 3650", name="ck_regulatory_documents_notice"
        ),
        CheckConstraint(
            "issued_on is null or issued_on <= expires_on",
            name="ck_regulatory_documents_dates",
        ),
        CheckConstraint(
            "(status = 'superseded') = (superseded_by_id is not null)",
            name="ck_regulatory_documents_superseded",
        ),
        CheckConstraint(
            "(status = 'withdrawn') = (withdrawn_reason is not null)",
            name="ck_regulatory_documents_withdrawn",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_regulatory_documents_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "superseded_by_id"],
            ["regulatory_documents.tenant_id", "regulatory_documents.id"],
            name="fk_regulatory_documents_superseded_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_regulatory_documents_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "updated_by"],
            ["users.tenant_id", "users.id"],
            name="fk_regulatory_documents_updater",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_regulatory_documents_tenant_id_id"),
        Index("ix_regulatory_documents_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    #: The depot the paper covers, or empty when it covers the whole company.
    warehouse_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    document_type: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    #: The number printed on the paper, as typed.
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_on: Mapped[date] = mapped_column(Date, nullable=False)
    #: How many days before `expires_on` the Action is raised. Set per paper.
    notice_days: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=RegulatoryDocumentStatus.CURRENT.value
    )
    superseded_by_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    withdrawn_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: The scanned paper, kept in the same document store as quality
    #: certificates. All four are empty until a scan is attached.
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    updated_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
