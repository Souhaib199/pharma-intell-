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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin, utc_now


class PharmacyStockMovementType(StrEnum):
    OPENING_BALANCE = "opening_balance"
    RECEIPT = "receipt"
    DELIVERY_IMPORT = "delivery_import"
    SALE = "sale"
    MANUAL_OUT = "manual_out"
    DAMAGED = "damaged"
    EXPIRED = "expired"
    RETURN_TO_SUPPLIER = "return_to_supplier"
    ADJUSTMENT_IN = "adjustment_in"
    ADJUSTMENT_OUT = "adjustment_out"


class PharmacyStockOutputType(StrEnum):
    SALE = "sale"
    MANUAL_OUT = "manual_out"
    DAMAGED = "damaged"
    EXPIRED = "expired"
    RETURN_TO_SUPPLIER = "return_to_supplier"
    ADJUSTMENT = "adjustment"


class PharmacyProduct(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_products"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_products_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "catalog_product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_pharmacy_products_catalog",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_products_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_products_scope_id"),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "catalog_product_id",
            name="uq_pharmacy_products_catalog_link",
        ),
        Index("ix_pharmacy_products_scope_name", "tenant_id", "pharmacy_id", "name"),
        Index("ix_pharmacy_products_scope_barcode", "tenant_id", "pharmacy_id", "barcode_gtin"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    catalog_product_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    barcode_gtin: Mapped[str | None] = mapped_column(String(14), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pack_size: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stock_unit: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unit", server_default="unit"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    retail_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)


class PharmacyInventoryBatch(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_inventory_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_batches_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_batches_product",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_batches_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_batches_scope_id"),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "id",
            name="uq_pharmacy_batches_product_scope_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "batch_key",
            name="uq_pharmacy_batches_key",
        ),
        Index("ix_pharmacy_batches_scope_expiry", "tenant_id", "pharmacy_id", "expiry_date"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    lot_number: Mapped[str] = mapped_column(String(120), nullable=False)
    batch_key: Mapped[str] = mapped_column(String(180), nullable=False)
    manufacture_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(180), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    disposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disposed_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )


class PharmacyInventoryBalance(Base):
    __tablename__ = "pharmacy_inventory_balances"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_pharmacy_balances_nonnegative"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_balances_product",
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
            name="fk_pharmacy_balances_batch",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_pharmacy_balances_scope_product", "tenant_id", "pharmacy_id", "pharmacy_product_id"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    pharmacy_product_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), primary_key=True
    )
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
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


class PharmacyStockReceipt(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_stock_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_receipts_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_fulfillment_id"],
            ["fulfillments.tenant_id", "fulfillments.id"],
            name="fk_pharmacy_receipts_fulfillment",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_receipts_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", "id", name="uq_pharmacy_receipts_scope_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_pharmacy_receipts_idempotency"),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "source_fulfillment_id",
            name="uq_pharmacy_receipts_fulfillment",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    source_fulfillment_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    purchase_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class PharmacyStockReceiptLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_stock_receipt_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pharmacy_receipt_lines_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["pharmacy_stock_receipts.tenant_id", "pharmacy_stock_receipts.id"],
            name="fk_pharmacy_receipt_lines_receipt",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_receipt_lines_product",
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
            name="fk_pharmacy_receipt_lines_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "movement_id"],
            ["pharmacy_stock_movements.tenant_id", "pharmacy_stock_movements.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_receipt_lines_tenant_id_id"),
        UniqueConstraint("tenant_id", "movement_id", name="uq_pharmacy_receipt_lines_movement"),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    receipt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    movement_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)


class PharmacyStockMovement(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "pharmacy_stock_movements"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pharmacy_movements_positive"),
        CheckConstraint("direction in ('in', 'out')", name="ck_pharmacy_movements_direction"),
        CheckConstraint(
            "movement_type in ('opening_balance', 'receipt', 'delivery_import', 'sale', "
            "'manual_out', 'damaged', 'expired', 'return_to_supplier', "
            "'adjustment_in', 'adjustment_out')",
            name="ck_pharmacy_movements_type",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_movements_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_movements_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_movements_product",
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
            name="fk_pharmacy_movements_batch",
            ondelete="RESTRICT",
        ),
        Index("ix_pharmacy_movements_scope_created", "tenant_id", "pharmacy_id", "created_at"),
        Index(
            "ix_pharmacy_movements_scope_product", "tenant_id", "pharmacy_id", "pharmacy_product_id"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(4), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(180), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    actor_portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    retail_sale_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    retail_sale_line_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class PharmacyReorderPolicy(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_reorder_policies"
    __table_args__ = (
        CheckConstraint(
            "reorder_point >= 0 and target_stock >= reorder_point",
            name="ck_pharmacy_reorder_policy_values",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_reorder_policy_product",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            name="uq_pharmacy_reorder_policy_product",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    reorder_point: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    target_stock: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class PharmacyInventoryCondition(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_inventory_conditions"
    __table_args__ = (
        CheckConstraint(
            "condition_type in ('low_stock', 'out_of_stock')", name="ck_pharmacy_conditions_type"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_pharmacy_conditions_product",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "pharmacy_product_id",
            "condition_type",
            name="uq_pharmacy_condition_product",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    condition_type: Mapped[str] = mapped_column(String(24), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PharmacyInventorySettings(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_inventory_settings"
    __table_args__ = (
        CheckConstraint(
            "expiry_warning_days between 1 and 365", name="ck_pharmacy_settings_expiry_days"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_settings_pharmacy",
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "pharmacy_id", name="uq_pharmacy_inventory_settings_scope"),
        CheckConstraint(
            "market_visibility in ('private', 'market_availability_only')",
            name="ck_pharmacy_settings_market_visibility",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    expiry_warning_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    market_visibility: Mapped[str] = mapped_column(
        String(32), nullable=False, default="private", server_default="private"
    )
