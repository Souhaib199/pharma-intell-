from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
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
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin, utc_now
from app.domains.inventory.gates import TemperatureClass


class WarehouseStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class LocationStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class LocationType(StrEnum):
    STORAGE = "storage"
    COLD_ROOM = "cold_room"
    QUARANTINE = "quarantine"
    RETURNS = "returns"
    STAGING = "staging"


class BatchStatus(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"


class BatchQualityStatus(StrEnum):
    QUARANTINED = "quarantined"
    UNDER_REVIEW = "under_review"
    RELEASED = "released"
    REJECTED = "rejected"


class MovementType(StrEnum):
    RECEIPT = "receipt"
    ADJUSTMENT_IN = "adjustment_in"
    ADJUSTMENT_OUT = "adjustment_out"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"
    ORDER_FULFILLMENT = "order_fulfillment"
    RETURN_RECEIPT = "return_receipt"
    RETURN_RESTOCK_OUT = "return_restock_out"
    RETURN_RESTOCK_IN = "return_restock_in"
    SUPPLIER_QUALITY_RETURN = "supplier_quality_return"
    DESTRUCTION = "destruction"


class Warehouse(IDMixin, TimestampMixin, Base):
    __tablename__ = "warehouses"
    __table_args__ = (
        CheckConstraint(
            "warehouse_code = upper(warehouse_code) and warehouse_code ~ "
            "'^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_warehouses_code_format",
        ),
        CheckConstraint("status in ('active', 'inactive')", name="ck_warehouses_status"),
        CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_warehouses_country_code_format",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_warehouses_tenant_id_id"),
        UniqueConstraint("tenant_id", "warehouse_code", name="uq_warehouses_tenant_id_code"),
        Index("ix_warehouses_tenant_id", "tenant_id"),
        Index("ix_warehouses_tenant_id_status", "tenant_id", "status"),
        Index("ix_warehouses_tenant_id_region", "tenant_id", "region_code"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=WarehouseStatus.ACTIVE.value, server_default="active"
    )
    country_code: Mapped[str] = mapped_column(
        String(2), nullable=False, default="DZ", server_default="DZ"
    )
    region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)


class StockLocation(IDMixin, TimestampMixin, Base):
    __tablename__ = "stock_locations"
    __table_args__ = (
        CheckConstraint("status in ('active', 'inactive')", name="ck_stock_locations_status"),
        CheckConstraint(
            "location_type in ('storage', 'cold_room', 'quarantine', 'returns', 'staging')",
            name="ck_stock_locations_type",
        ),
        CheckConstraint(
            "temperature_class in ('ambient', 'refrigerated', 'frozen')",
            name="ck_stock_locations_temperature_class",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_stock_locations_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_stock_locations_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "warehouse_id", "location_code", name="uq_stock_locations_warehouse_code"
        ),
        Index("ix_stock_locations_tenant_id", "tenant_id"),
        Index("ix_stock_locations_tenant_warehouse", "tenant_id", "warehouse_id"),
        Index("ix_stock_locations_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    #: What the location is *for*: picking, quarantine, staging, returns.
    location_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=LocationType.STORAGE.value, server_default="storage"
    )
    #: What the location can *do*, which is a separate question. A cold room
    #: can be a quarantine bay: a batch that fails inspection still has to
    #: be held at 2-8 °C while it waits to go back to the supplier, and with
    #: only `location_type` to work with that was inexpressible.
    temperature_class: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=TemperatureClass.AMBIENT.value,
        server_default="ambient",
    )
    #: Locked storage for psychotropes and stupéfiants. Separate from
    #: temperature because the two conditions are independent.
    secure: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=LocationStatus.ACTIVE.value, server_default="active"
    )


class Batch(IDMixin, TimestampMixin, Base):
    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint("status in ('active', 'blocked')", name="ck_batches_status"),
        CheckConstraint(
            "quality_status in ('quarantined', 'under_review', 'released', 'rejected')",
            name="ck_batches_quality_status",
        ),
        CheckConstraint(
            "manufacture_date is null or manufacture_date <= expiry_date",
            name="ck_batches_manufacture_before_expiry",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_batches_tenant_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_batches_tenant_supplier",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_batches_tenant_id_id"),
        UniqueConstraint("tenant_id", "product_id", "id", name="uq_batches_tenant_product_id"),
        UniqueConstraint(
            "tenant_id", "product_id", "batch_number", name="uq_batches_tenant_product_number"
        ),
        Index("ix_batches_tenant_product", "tenant_id", "product_id"),
        Index("ix_batches_tenant_expiry", "tenant_id", "expiry_date"),
        Index("ix_batches_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_number: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacture_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    supplier_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=BatchStatus.ACTIVE.value, server_default="active"
    )
    quality_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=BatchQualityStatus.QUARANTINED.value,
        server_default=BatchQualityStatus.QUARANTINED.value,
    )


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_inventory_balances_quantity_nonnegative"),
        CheckConstraint(
            "available_quantity >= 0 and available_quantity <= quantity",
            name="ck_inventory_balances_available_quantity_valid",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_inventory_balances_tenant_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_inventory_balances_tenant_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_inventory_balances_tenant_product_batch",
            ondelete="RESTRICT",
        ),
        Index("ix_inventory_balances_tenant_product", "tenant_id", "product_id"),
        Index(
            "ix_inventory_balances_tenant_location_product",
            "tenant_id",
            "location_id",
            "product_id",
        ),
        Index("ix_inventory_balances_tenant_batch", "tenant_id", "batch_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    available_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class StockMovement(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_movements_quantity_positive"),
        CheckConstraint(
            "movement_type in ('receipt', 'adjustment_in', 'adjustment_out', "
            "'transfer_in', 'transfer_out', 'order_fulfillment', 'return_receipt', "
            "'return_restock_out', 'return_restock_in', 'supplier_quality_return', "
            "'destruction')",
            name="ck_stock_movements_type",
        ),
        CheckConstraint(
            "((movement_type in ('receipt', 'adjustment_in', 'transfer_in', "
            "'return_receipt', 'return_restock_in') and "
            "source_location_id is null and destination_location_id is not null) or "
            "(movement_type in ('adjustment_out', 'transfer_out', "
            "'order_fulfillment', 'return_restock_out', 'supplier_quality_return', "
            "'destruction') and "
            "source_location_id is not null and destination_location_id is null))",
            name="ck_stock_movements_location_direction",
        ),
        CheckConstraint(
            "source_location_id is null or destination_location_id is null or "
            "source_location_id <> destination_location_id",
            name="ck_stock_movements_distinct_locations",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_stock_movements_tenant_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_stock_movements_tenant_product_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_stock_movements_tenant_source_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_stock_movements_tenant_destination_location",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_stock_movements_tenant_id_id"),
        Index("ix_stock_movements_tenant_occurred", "tenant_id", "occurred_at"),
        Index("ix_stock_movements_tenant_product_batch", "tenant_id", "product_id", "batch_id"),
        Index("ix_stock_movements_tenant_reference", "tenant_id", "reference"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_location_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    destination_location_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    movement_group_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class ReorderPoint(IDMixin, TimestampMixin, Base):
    """The stock level at which a depot should buy more of a product.

    Set by a person, per product and depot, because the right figure depends
    on the supplier's lead time and how much cover the business wants to
    hold, neither of which the platform records. There is deliberately no
    computed default: a product with no row here is never reported as
    running low, rather than reported against a number nobody chose.
    """

    __tablename__ = "reorder_points"
    __table_args__ = (
        CheckConstraint("reorder_point >= 0", name="ck_reorder_points_point_nonnegative"),
        CheckConstraint(
            "reorder_quantity is null or reorder_quantity > 0",
            name="ck_reorder_points_quantity_positive",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_reorder_points_tenant_product",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_reorder_points_tenant_warehouse",
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_reorder_points_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "product_id", "warehouse_id", name="uq_reorder_points_product_warehouse"
        ),
        Index("ix_reorder_points_tenant_warehouse", "tenant_id", "warehouse_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    warehouse_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    #: At or below this many sellable, unreserved units, the depot should reorder.
    reorder_point: Mapped[int] = mapped_column(Integer, nullable=False)
    #: How much to order when it does, if someone has said. Informational.
    reorder_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class DestructionStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    DESTROYED = "destroyed"
    CANCELLED = "cancelled"


class DestructionReason(StrEnum):
    EXPIRED = "expired"
    REJECTED = "rejected"
    DAMAGED = "damaged"
    RECALLED = "recalled"
    OTHER = "other"


class StockDestruction(IDMixin, TimestampMixin, Base):
    """Stock taken out of a depot to be destroyed, from request to proof.

    Expired, rejected and damaged stock has to leave the books as well as the
    shelf, and the two must agree: an inspector who finds a lot missing from
    the depot expects a record saying who asked for it to go, who signed it
    off, when it was destroyed and under which certificate. So the stock only
    leaves on the last step, through a `destruction` stock movement linked
    here, and nothing about the record is ever deleted. A request that is
    abandoned is cancelled, with the reason, and stays.

    The person who signs off cannot be the person who asked, because one
    person alone should not be able to make stock disappear.
    """

    __tablename__ = "stock_destructions"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_destructions_quantity_positive"),
        CheckConstraint(
            "status in ('requested', 'approved', 'destroyed', 'cancelled')",
            name="ck_stock_destructions_status",
        ),
        CheckConstraint(
            "reason in ('expired', 'rejected', 'damaged', 'recalled', 'other')",
            name="ck_stock_destructions_reason",
        ),
        CheckConstraint(
            "reason <> 'other' or notes is not null", name="ck_stock_destructions_other_notes"
        ),
        CheckConstraint(
            "unit_cost is null or unit_cost >= 0", name="ck_stock_destructions_unit_cost"
        ),
        CheckConstraint(
            "(status in ('requested', 'cancelled') and approved_by is null) or "
            "(approved_by is not null and approved_at is not null "
            "and approved_by <> requested_by)",
            name="ck_stock_destructions_approval",
        ),
        CheckConstraint(
            "(status = 'destroyed') = (destroyed_by is not null and destroyed_at is not null "
            "and destruction_date is not null and certificate_reference is not null "
            "and stock_movement_id is not null)",
            name="ck_stock_destructions_destroyed",
        ),
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_by is not null and cancelled_at is not null "
            "and cancellation_reason is not null)",
            name="ck_stock_destructions_cancelled",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            name="fk_stock_destructions_tenant_warehouse",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            name="fk_stock_destructions_tenant_location",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id", "batch_id"],
            ["batches.tenant_id", "batches.product_id", "batches.id"],
            name="fk_stock_destructions_tenant_product_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "stock_movement_id"],
            ["stock_movements.tenant_id", "stock_movements.id"],
            name="fk_stock_destructions_tenant_movement",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "requested_by"],
            ["users.tenant_id", "users.id"],
            name="fk_stock_destructions_requester",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_stock_destructions_approver",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destroyed_by"],
            ["users.tenant_id", "users.id"],
            name="fk_stock_destructions_recorder",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "cancelled_by"],
            ["users.tenant_id", "users.id"],
            name="fk_stock_destructions_canceller",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_stock_destructions_tenant_id_id"),
        Index("ix_stock_destructions_tenant_status", "tenant_id", "status"),
        Index("ix_stock_destructions_tenant_batch", "tenant_id", "batch_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DestructionStatus.REQUESTED.value
    )
    requested_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    destroyed_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    destroyed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: The day the stock was physically destroyed, as written on the
    #: certificate. Often days after it left the depot.
    destruction_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    #: The reference on the destruction certificate or report, as typed. The
    #: platform does not define what that document must contain.
    certificate_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    #: Who carried it out, for example the disposal contractor. Free text.
    carried_out_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: What the house paid per unit, from the lot's purchase order, frozen at
    #: the moment of destruction so the write-off does not move afterwards.
    #: Empty when the lot came in without a purchase order.
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    stock_movement_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    cancelled_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
