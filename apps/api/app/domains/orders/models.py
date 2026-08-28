from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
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
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class OrderStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    PARTIALLY_FULFILLED = "partially_fulfilled"
    READY = "ready"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class AllocationStatus(StrEnum):
    UNALLOCATED = "unallocated"
    ALLOCATED = "allocated"


class ReservationStatus(StrEnum):
    ACTIVE = "active"
    RELEASED = "released"
    CONSUMED = "consumed"


class ProductPrice(IDMixin, TimestampMixin, Base):
    __tablename__ = "product_prices"
    __table_args__ = (
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_product_prices_currency_code_format",
        ),
        CheckConstraint("unit_price >= 0", name="ck_product_prices_unit_price_nonnegative"),
        CheckConstraint(
            "effective_to is null or effective_to >= effective_from",
            name="ck_product_prices_effective_dates",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_product_prices_tenant_product",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_product_prices_tenant_id_id"),
        Index("ix_product_prices_tenant_product", "tenant_id", "product_id"),
        Index(
            "ix_product_prices_tenant_product_effective",
            "tenant_id",
            "product_id",
            "effective_from",
        ),
        Index("ix_product_prices_tenant_active", "tenant_id", "active"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class OrderNumberCounter(Base):
    __tablename__ = "order_number_counters"

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    counter_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_value: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )


class SalesOrder(IDMixin, TimestampMixin, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (
        CheckConstraint(
            "order_number ~ '^ORD-[0-9]{4}-[0-9]{6,}$'",
            name="ck_sales_orders_order_number_format",
        ),
        CheckConstraint(
            "status in ('draft', 'submitted', 'confirmed', 'preparing', 'partially_fulfilled', "
            "'ready', 'dispatched', 'delivered', 'cancelled')",
            name="ck_sales_orders_status",
        ),
        CheckConstraint(
            "allocation_status in ('unallocated', 'allocated')",
            name="ck_sales_orders_allocation_status",
        ),
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_sales_orders_currency_code_format",
        ),
        CheckConstraint(
            "subtotal >= 0 and grand_total >= 0", name="ck_sales_orders_totals_nonnegative"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_sales_orders_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_sales_orders_tenant_workspace",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(pharmacy_id is not null and customer_workspace_id is null) or "
            "(pharmacy_id is null and customer_workspace_id is not null)",
            name="ck_sales_orders_single_customer_owner",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_sales_orders_tenant_id_id"),
        UniqueConstraint("tenant_id", "order_number", name="uq_sales_orders_tenant_order_number"),
        Index("ix_sales_orders_tenant_pharmacy", "tenant_id", "pharmacy_id"),
        Index("ix_sales_orders_tenant_status", "tenant_id", "status"),
        Index("ix_sales_orders_tenant_created", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    customer_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    order_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=OrderStatus.DRAFT.value, server_default="draft"
    )
    allocation_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=AllocationStatus.UNALLOCATED.value,
        server_default="unallocated",
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    grand_total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    customer_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SalesOrderLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "sales_order_lines"
    __table_args__ = (
        CheckConstraint("requested_quantity > 0", name="ck_sales_order_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sales_order_lines_unit_price_nonnegative"),
        CheckConstraint("line_subtotal >= 0", name="ck_sales_order_lines_subtotal_nonnegative"),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_sales_order_lines_tenant_order",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_sales_order_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_sales_order_lines_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "order_id", "id", name="uq_sales_order_lines_tenant_order_id"
        ),
        UniqueConstraint(
            "tenant_id", "order_id", "product_id", name="uq_sales_order_lines_order_product"
        ),
        Index("ix_sales_order_lines_tenant_order", "tenant_id", "order_id"),
        Index("ix_sales_order_lines_tenant_product", "tenant_id", "product_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)


class InventoryReservation(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "inventory_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inventory_reservations_quantity_positive"),
        CheckConstraint(
            "status in ('active', 'released', 'consumed')", name="ck_inventory_reservations_status"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_inventory_reservations_tenant_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id", "order_line_id"],
            ["sales_order_lines.tenant_id", "sales_order_lines.order_id", "sales_order_lines.id"],
            name="fk_inventory_reservations_tenant_order_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_inventory_reservations_tenant_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_inventory_reservations_tenant_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_inventory_reservations_tenant_location",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_inventory_reservations_tenant_id_id"),
        Index("ix_inventory_reservations_tenant_order", "tenant_id", "order_id"),
        Index(
            "ix_inventory_reservations_tenant_product_status",
            "tenant_id",
            "product_id",
            "status",
        ),
        Index(
            "ix_inventory_reservations_tenant_batch_location_status",
            "tenant_id",
            "batch_id",
            "location_id",
            "status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    order_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ReservationStatus.ACTIVE.value, server_default="active"
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
