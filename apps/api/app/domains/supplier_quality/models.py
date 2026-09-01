from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class QualityDispositionStatus(StrEnum):
    ACCEPTED = "accepted"
    PARTIALLY_ACCEPTED = "partially_accepted"
    REJECTED = "rejected"


class RejectionReason(StrEnum):
    TRANSPORT_DAMAGE = "transport_damage"
    STORAGE_DAMAGE = "storage_damage"
    QUALITY_TEST_FAILURE = "quality_test_failure"
    PACKAGING_DAMAGE = "packaging_damage"
    QUANTITY_NONCONFORMITY = "quantity_nonconformity"
    WRONG_PRODUCT = "wrong_product"
    WRONG_BATCH = "wrong_batch"
    OTHER = "other"


class SupplierReturnStatus(StrEnum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    READY_TO_RETURN = "ready_to_return"
    DISPATCHED = "dispatched"
    SUPPLIER_RECEIVED = "supplier_received"
    RECONCILING = "reconciling"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class SupplierClaimStatus(StrEnum):
    OPEN = "open"
    SUBMITTED = "submitted"
    SUPPLIER_ACKNOWLEDGED = "supplier_acknowledged"
    UNDER_REVIEW = "under_review"
    RESOLUTION_AGREED = "resolution_agreed"
    RESOLVED = "resolved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ClaimResolution(StrEnum):
    CREDIT_NOTE = "credit_note"
    REPLACEMENT = "replacement"
    REFUND_EXTERNAL = "refund_external"
    PARTIAL_CREDIT = "partial_credit"
    PARTIAL_REPLACEMENT = "partial_replacement"
    OTHER = "other"


class SupplierQualityDisposition(IDMixin, TimestampMixin, Base):
    __tablename__ = "supplier_quality_dispositions"
    __table_args__ = (
        CheckConstraint("received_quantity > 0", name="ck_supplier_quality_dispositions_received"),
        CheckConstraint(
            "accepted_quantity >= 0 and rejected_quantity >= 0 and "
            "accepted_quantity + rejected_quantity = received_quantity",
            name="ck_supplier_quality_dispositions_reconcile",
        ),
        CheckConstraint(
            "rejected_quantity = 0 or (rejection_reason is not null and "
            "(rejection_reason <> 'other' or rejection_notes is not null))",
            name="ck_supplier_quality_dispositions_rejection_reason",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_line_id"],
            ["purchase_receipt_lines.tenant_id", "purchase_receipt_lines.id"],
            name="fk_supplier_quality_dispositions_receipt_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "inspection_id"],
            ["quality_inspections.tenant_id", "quality_inspections.id"],
            name="fk_supplier_quality_dispositions_inspection",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_supplier_quality_dispositions_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["batches.tenant_id", "batches.id"],
            name="fk_supplier_quality_dispositions_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_supplier_quality_dispositions_warehouse",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_supplier_quality_dispositions_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_quality_dispositions_creator",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_dispositions_tenant_id"),
        UniqueConstraint(
            "tenant_id", "receipt_line_id", name="uq_supplier_quality_dispositions_receipt_line"
        ),
        Index("ix_supplier_quality_dispositions_tenant_status", "tenant_id", "status"),
        Index("ix_supplier_quality_dispositions_tenant_batch", "tenant_id", "batch_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    receipt_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    inspection_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    warehouse_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    rejected_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rejection_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    original_acquisition_unit_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class SupplierQualityReturn(IDMixin, TimestampMixin, Base):
    __tablename__ = "supplier_quality_returns"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_supplier_quality_returns_supplier",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_supplier_quality_returns_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["purchase_receipts.tenant_id", "purchase_receipts.id"],
            name="fk_supplier_quality_returns_receipt",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_quality_returns_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_quality_returns_approver",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_returns_tenant_id"),
        UniqueConstraint("tenant_id", "reference", name="uq_supplier_quality_returns_reference"),
        UniqueConstraint(
            "tenant_id",
            "creation_idempotency_key",
            name="uq_supplier_quality_returns_creation_idempotency",
        ),
        Index("ix_supplier_quality_returns_tenant_status", "tenant_id", "status"),
        Index("ix_supplier_quality_returns_tenant_supplier", "tenant_id", "supplier_id"),
        CheckConstraint(
            "status in ('draft','under_review','approved','ready_to_return',"
            "'dispatched','supplier_received','reconciling','closed','cancelled')",
            name="ck_supplier_quality_returns_status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    reference: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=SupplierReturnStatus.DRAFT.value, server_default="draft"
    )
    supplier_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    receipt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    creation_idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    supplier_received_idempotency_key: Mapped[str | None] = mapped_column(
        String(128), nullable=True
    )
    close_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    supplier_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupplierQualityReturnLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "supplier_quality_return_lines"
    __table_args__ = (
        CheckConstraint("rejected_quantity > 0", name="ck_supplier_quality_return_lines_rejected"),
        CheckConstraint(
            "returned_quantity >= 0 and returned_quantity <= rejected_quantity",
            name="ck_supplier_quality_return_lines_returned",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            name="fk_supplier_quality_return_lines_return",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "disposition_id"],
            ["supplier_quality_dispositions.tenant_id", "supplier_quality_dispositions.id"],
            name="fk_supplier_quality_return_lines_disposition",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_line_id"],
            ["purchase_receipt_lines.tenant_id", "purchase_receipt_lines.id"],
            name="fk_supplier_quality_return_lines_receipt_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_supplier_quality_return_lines_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["batches.tenant_id", "batches.id"],
            name="fk_supplier_quality_return_lines_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_supplier_quality_return_lines_warehouse",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_supplier_quality_return_lines_location",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_return_lines_tenant_id"),
        UniqueConstraint(
            "tenant_id",
            "return_id",
            "disposition_id",
            name="uq_supplier_quality_return_lines_disposition",
        ),
        Index("ix_supplier_quality_return_lines_tenant_batch", "tenant_id", "batch_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    disposition_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    receipt_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    warehouse_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    rejected_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rejection_reason: Mapped[str] = mapped_column(String(32), nullable=False)
    inspection_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    original_acquisition_unit_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)


class SupplierQualityReturnShipment(IDMixin, TimestampMixin, Base):
    __tablename__ = "supplier_quality_return_shipments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            name="fk_supplier_quality_return_shipments_return",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_quality_return_shipments_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "received_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_quality_return_shipments_receiver",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_return_shipments_tenant_id"),
        UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_supplier_quality_return_shipments_idempotency"
        ),
        CheckConstraint(
            "status in ('dispatched','supplier_received')",
            name="ck_supplier_quality_return_shipments_status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shipment_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="dispatched", server_default="dispatched"
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    received_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    dispatched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    supplier_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SupplierQualityReturnShipmentLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "supplier_quality_return_shipment_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_supplier_quality_return_shipment_lines_quantity"),
        ForeignKeyConstraint(
            ["tenant_id", "shipment_id"],
            ["supplier_quality_return_shipments.tenant_id", "supplier_quality_return_shipments.id"],
            name="fk_supplier_quality_return_shipment_lines_shipment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["supplier_quality_return_lines.tenant_id", "supplier_quality_return_lines.id"],
            name="fk_supplier_quality_return_shipment_lines_return_line",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "shipment_id",
            "return_line_id",
            name="uq_supplier_quality_return_shipment_lines_line",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shipment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)


class SupplierClaim(IDMixin, TimestampMixin, Base):
    __tablename__ = "supplier_claims"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            name="fk_supplier_claims_return",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_claims_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "submitted_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_claims_submitter",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "resolved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_supplier_claims_resolver",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "replacement_receipt_id"],
            ["purchase_receipts.tenant_id", "purchase_receipts.id"],
            name="fk_supplier_claims_replacement_receipt",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "return_id", name="uq_supplier_claims_return"),
        UniqueConstraint("tenant_id", "reference", name="uq_supplier_claims_reference"),
        Index("ix_supplier_claims_tenant_status", "tenant_id", "status"),
        CheckConstraint(
            "status in ('open','submitted','supplier_acknowledged','under_review',"
            "'resolution_agreed','resolved','rejected','cancelled')",
            name="ck_supplier_claims_status",
        ),
        CheckConstraint(
            "resolution_type is null or resolution_type in ("
            "'credit_note','replacement','refund_external','partial_credit',"
            "'partial_replacement','other')",
            name="ck_supplier_claims_resolution",
        ),
        CheckConstraint("claimed_quantity > 0", name="ck_supplier_claims_quantity"),
        CheckConstraint(
            "replacement_expected_quantity >= 0 and replacement_received_quantity >= 0 "
            "and replacement_received_quantity <= replacement_expected_quantity",
            name="ck_supplier_claims_replacement_quantities",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    reference: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=SupplierClaimStatus.OPEN.value, server_default="open"
    )
    claimed_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    claim_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    resolution_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    resolution_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    replacement_expected_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    replacement_received_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    replacement_receipt_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    submitted_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    resolved_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    submit_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    resolution_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    replacement_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
