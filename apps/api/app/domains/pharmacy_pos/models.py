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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin, utc_now


class RetailSaleStatus(StrEnum):
    DRAFT = "draft"
    COMPLETED = "completed"
    VOIDED = "voided"


class RetailSalePaymentMethod(StrEnum):
    CASH = "cash"
    CARD = "card"
    OTHER = "other"


class RetailSale(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_retail_sales"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft', 'completed', 'voided')", name="ck_retail_sales_status"
        ),
        CheckConstraint("source in ('walk_in', 'marketplace')", name="ck_retail_sales_source"),
        CheckConstraint(
            "subtotal >= 0 and discount_total >= 0 and total >= 0",
            name="ck_retail_sales_amounts",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_retail_sales_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_retail_sales_scope_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "sale_number", name="uq_retail_sales_number"),
        UniqueConstraint(
            "tenant_id", "pharmacy_id", "idempotency_key", name="uq_retail_sales_idempotency"
        ),
        Index("ix_retail_sales_scope_created", "tenant_id", "pharmacy_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sale_number: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(
        String(24), nullable=False, default="walk_in", server_default="walk_in"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=RetailSaleStatus.DRAFT.value, server_default="draft"
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    discount_total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    payment_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="unpaid", server_default="unpaid"
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    created_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class RetailSaleLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_retail_sale_lines"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0 and unit_price >= 0 and discount >= 0 and line_total >= 0",
            name="ck_retail_sale_lines_amounts",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_retail_sale_lines_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_retail_sale_lines_scope_id"),
        Index("ix_retail_sale_lines_sale", "tenant_id", "pharmacy_id", "sale_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sale_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    barcode_snapshot: Mapped[str | None] = mapped_column(String(14), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    cost_total_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    cost_complete: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="false"
    )


class RetailSalePayment(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_retail_sale_payments"
    __table_args__ = (
        CheckConstraint(
            "method in ('cash', 'card', 'other')", name="ck_retail_sale_payments_method"
        ),
        CheckConstraint("amount > 0", name="ck_retail_sale_payments_amount"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "pharmacy_id", "sale_id", name="uq_retail_sale_one_payment"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sale_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)


class RetailSaleBatchAllocation(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_retail_sale_allocations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_retail_sale_allocations_quantity"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_id"],
            [
                "pharmacy_retail_sales.tenant_id",
                "pharmacy_retail_sales.pharmacy_id",
                "pharmacy_retail_sales.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "sale_line_id"],
            [
                "pharmacy_retail_sale_lines.tenant_id",
                "pharmacy_retail_sale_lines.pharmacy_id",
                "pharmacy_retail_sale_lines.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id", "batch_id"],
            [
                "pharmacy_inventory_batches.tenant_id",
                "pharmacy_inventory_batches.pharmacy_id",
                "pharmacy_inventory_batches.pharmacy_product_id",
                "pharmacy_inventory_batches.id",
            ],
            ondelete="RESTRICT",
        ),
        Index("ix_retail_sale_allocations_sale", "tenant_id", "pharmacy_id", "sale_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sale_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sale_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)


class RetailSaleSequence(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_retail_sale_sequences"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "pharmacy_id", "business_year", name="uq_retail_sale_sequence_scope"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    business_year: Mapped[int] = mapped_column(Integer, nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class RetailClosing(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_retail_closings"
    __table_args__ = (
        CheckConstraint(
            "gross_sales >= 0 and discounts >= 0 and voids >= 0 "
            "and cash_expected >= 0 and card_recorded >= 0",
            name="ck_retail_closings_amounts",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "pharmacy_id", "business_date", name="uq_retail_closing_period"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    sales_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    gross_sales: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    discounts: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    voids: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    cash_expected: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    card_recorded: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    actual_cash: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    variance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    closed_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    closed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default="now()"
    )
