from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class EquipmentCommercialMode(StrEnum):
    DIRECT_ORDER = "direct_order"
    QUOTE_REQUIRED = "quote_required"


class EquipmentRequestStatus(StrEnum):
    REQUESTED = "requested"
    UNDER_REVIEW = "under_review"
    QUOTED = "quoted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    FULFILLMENT_PLANNING = "fulfillment_planning"
    DELIVERED = "delivered"
    INSTALLATION_PENDING = "installation_pending"
    INSTALLED = "installed"
    COMMISSIONED = "commissioned"


class EquipmentMilestoneType(StrEnum):
    DELIVERY = "delivery"
    INSTALLATION = "installation"
    COMMISSIONING = "commissioning"
    TRAINING = "training"


class EquipmentMilestoneStatus(StrEnum):
    PLANNED = "planned"
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SupportTicketStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    WAITING_CUSTOMER = "waiting_customer"
    RESOLVED = "resolved"
    CLOSED = "closed"


class EquipmentCatalogItem(IDMixin, TimestampMixin, Base):
    __tablename__ = "equipment_catalog_items"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_equipment_catalog_scope_id"),
        Index("ix_equipment_catalog_tenant_category", "tenant_id", "category", "active"),
        CheckConstraint(
            "commercial_mode in ('direct_order', 'quote_required')", name="ck_equipment_mode"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    model: Mapped[str | None] = mapped_column(String(160), nullable=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    technical_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    installation_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_available: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="false"
    )
    warranty_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    training_available: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="false"
    )
    maintenance_available: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="false"
    )
    availability_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="available", server_default="available"
    )
    commercial_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default="quote_required", server_default="quote_required"
    )
    active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")


class EquipmentInquiry(IDMixin, TimestampMixin, Base):
    __tablename__ = "equipment_inquiries"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_equipment_inquiries_scope_id"),
        CheckConstraint("quantity > 0", name="ck_equipment_inquiry_quantity"),
        CheckConstraint(
            "status in ('requested', 'under_review', 'quoted', 'accepted', 'rejected', "
            "'cancelled', 'fulfillment_planning', 'delivered', 'installation_pending', "
            "'installed', 'commissioned')",
            name="ck_equipment_inquiry_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_equipment_inquiry_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "equipment_id"],
            ["equipment_catalog_items.tenant_id", "equipment_catalog_items.id"],
            name="fk_equipment_inquiry_equipment",
            ondelete="RESTRICT",
        ),
        Index("ix_equipment_inquiries_workspace_status", "tenant_id", "workspace_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    equipment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    requested_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    quantity: Mapped[int] = mapped_column(nullable=False, default=1, server_default="1")
    delivery_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    planned_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="requested", server_default="requested"
    )


class EquipmentQuotation(IDMixin, TimestampMixin, Base):
    __tablename__ = "equipment_quotations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            name="fk_equipment_quotations_inquiry",
            ondelete="CASCADE",
        ),
        CheckConstraint("quantity > 0", name="ck_equipment_quote_quantity"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    inquiry_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False, default=1, server_default="1")
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="DZD", server_default="DZD"
    )
    equipment_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    transport_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    installation_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    training_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    maintenance_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="issued", server_default="issued"
    )


class EquipmentMilestone(IDMixin, TimestampMixin, Base):
    __tablename__ = "equipment_milestones"
    __table_args__ = (
        CheckConstraint(
            "milestone_type in ('delivery', 'installation', 'commissioning', 'training')",
            name="ck_equipment_milestone_type",
        ),
        CheckConstraint(
            "status in ('planned', 'scheduled', 'completed', 'cancelled')",
            name="ck_equipment_milestone_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            name="fk_equipment_milestones_inquiry",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    inquiry_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    milestone_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="planned", server_default="planned"
    )
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_safe_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class EquipmentAsset(IDMixin, TimestampMixin, Base):
    __tablename__ = "equipment_assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_equipment_assets_scope_id"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_equipment_assets_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "equipment_id"],
            ["equipment_catalog_items.tenant_id", "equipment_catalog_items.id"],
            name="fk_equipment_assets_equipment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "inquiry_id"],
            ["equipment_inquiries.tenant_id", "equipment_inquiries.id"],
            name="fk_equipment_assets_inquiry",
            ondelete="RESTRICT",
        ),
        Index("ix_equipment_assets_workspace_status", "tenant_id", "workspace_id", "status"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_equipment_assets_department",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    equipment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    inquiry_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(160), nullable=True)
    installation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="installed", server_default="installed"
    )
    department_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    location_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    maintenance_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="current", server_default="current"
    )
    next_maintenance_due: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_maintenance_completed: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SupportTicket(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_support_tickets"
    __table_args__ = (
        CheckConstraint(
            "status in ('open', 'acknowledged', 'in_progress', 'waiting_customer', "
            "'resolved', 'closed')",
            name="ck_support_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_support_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "asset_id"],
            ["equipment_assets.tenant_id", "equipment_assets.id"],
            name="fk_support_asset",
            ondelete="RESTRICT",
        ),
        Index("ix_support_workspace_status", "tenant_id", "workspace_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    created_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="normal", server_default="normal"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="open", server_default="open"
    )
