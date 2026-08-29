from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class ReturnCategory(StrEnum):
    MEDICINE = "medicine"
    EQUIPMENT = "equipment"


class ReturnStatus(StrEnum):
    REQUESTED = "requested"
    AUTHORIZED = "authorized"
    RECEIVED = "received"
    QUARANTINED = "quarantined"
    RESTOCK_APPROVED = "restock_approved"
    REJECTED = "rejected"
    DISPOSITION_REQUIRED = "disposition_required"


class ReturnQualityStatus(StrEnum):
    RETURN_QUARANTINE = "return_quarantine"
    RELEASED = "released"
    REJECTED = "rejected"


class CustomerReturn(IDMixin, TimestampMixin, Base):
    __tablename__ = "customer_returns"
    __table_args__ = (
        CheckConstraint(
            "status in ('requested', 'authorized', 'received', 'quarantined', "
            "'restock_approved', 'rejected', 'disposition_required')",
            name="ck_customer_returns_status",
        ),
        CheckConstraint(
            "category in ('medicine', 'equipment')", name="ck_customer_returns_category"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_customer_returns_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_customer_returns_tenant_workspace",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_customer_returns_tenant_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "requested_by_portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_customer_returns_portal_user",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_customer_returns_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "customer_workspace_id",
            "idempotency_key",
            name="uq_customer_returns_workspace_idempotency",
        ),
        CheckConstraint(
            "(pharmacy_id is not null and customer_workspace_id is null) or "
            "(pharmacy_id is null and customer_workspace_id is not null)",
            name="ck_customer_returns_single_customer_owner",
        ),
        Index("ix_customer_returns_tenant_pharmacy_status", "tenant_id", "pharmacy_id", "status"),
        Index(
            "ix_customer_returns_tenant_workspace_status",
            "tenant_id",
            "customer_workspace_id",
            "status",
        ),
        Index("ix_customer_returns_tenant_order", "tenant_id", "order_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    customer_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    category: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ReturnCategory.MEDICINE.value
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ReturnStatus.REQUESTED.value
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    requested_by_portal_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    authorized_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    received_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    approved_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    rejected_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ReturnLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "return_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_return_lines_quantity_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            name="fk_return_lines_return",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_line_id"],
            ["sales_order_lines.tenant_id", "sales_order_lines.id"],
            name="fk_return_lines_order_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_return_lines_product",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_return_lines_tenant_id_id"),
        Index("ix_return_lines_tenant_return", "tenant_id", "return_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    order_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    source_inventory_location_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    source_inventory_batch_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )


class ReturnReceipt(IDMixin, TimestampMixin, Base):
    __tablename__ = "return_receipts"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_return_receipts_quantity_positive"),
        CheckConstraint(
            "sellable_quantity >= 0 and sellable_quantity <= quantity",
            name="ck_return_receipts_sellable_quantity",
        ),
        CheckConstraint(
            "quality_status in ('return_quarantine', 'released', 'rejected')",
            name="ck_return_receipts_quality_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            name="fk_return_receipts_return",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["return_lines.tenant_id", "return_lines.id"],
            name="fk_return_receipts_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_return_receipts_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_return_receipts_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "institution_workspace_id", "institution_inventory_location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            name="fk_return_receipts_institution_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "institution_workspace_id", "institution_inventory_batch_id"],
            [
                "institution_inventory_batches.tenant_id",
                "institution_inventory_batches.workspace_id",
                "institution_inventory_batches.id",
            ],
            name="fk_return_receipts_institution_batch",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "return_id", "idempotency_key", name="uq_return_receipts_idempotency"
        ),
        CheckConstraint(
            "(institution_workspace_id is null and institution_inventory_location_id is null "
            "and institution_inventory_batch_id is null) or "
            "(institution_workspace_id is not null and "
            "institution_inventory_location_id is not null "
            "and institution_inventory_batch_id is not null)",
            name="ck_return_receipts_institution_source",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_return_receipts_tenant_id_id"),
        Index("ix_return_receipts_tenant_return", "tenant_id", "return_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    institution_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    institution_inventory_location_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    institution_inventory_batch_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    quality_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ReturnQualityStatus.RETURN_QUARANTINE.value
    )
    sellable_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    received_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    restocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
