from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin
from app.domains.tenants.models import Tenant


class ProductCategory(StrEnum):
    MEDICINE = "medicine"
    MEDICAL_DEVICE = "medical_device"
    CONSUMABLE = "consumable"
    PARA_PHARMACEUTICAL = "para_pharmaceutical"


class DosageForm(StrEnum):
    TABLET = "tablet"
    CAPSULE = "capsule"
    SYRUP = "syrup"
    SOLUTION = "solution"
    INJECTION = "injection"
    CREAM = "cream"
    OINTMENT = "ointment"
    DROPS = "drops"
    INHALATION = "inhalation"
    POWDER = "powder"


class StorageClass(StrEnum):
    AMBIENT = "ambient"
    REFRIGERATED = "refrigerated"
    FROZEN = "frozen"
    CONTROLLED = "controlled"


class ProductStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DISCONTINUED = "discontinued"


class ManufacturerStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class SupplierStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class Manufacturer(IDMixin, TimestampMixin, Base):
    __tablename__ = "manufacturers"
    __table_args__ = (
        CheckConstraint("status in ('active', 'inactive')", name="ck_manufacturers_status"),
        CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_manufacturers_country_code_format",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_manufacturers_tenant_id_id"),
        UniqueConstraint("tenant_id", "name", name="uq_manufacturers_tenant_id_name"),
        Index("ix_manufacturers_tenant_id", "tenant_id"),
        Index("ix_manufacturers_tenant_id_status", "tenant_id", "status"),
        Index("ix_manufacturers_tenant_id_name", "tenant_id", "name"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    country_code: Mapped[str] = mapped_column(
        String(2), nullable=False, default="DZ", server_default="DZ"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ManufacturerStatus.ACTIVE.value,
        server_default=ManufacturerStatus.ACTIVE.value,
    )

    tenant: Mapped[Tenant] = relationship()


class Supplier(IDMixin, TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint("status in ('active', 'inactive')", name="ck_suppliers_status"),
        CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_suppliers_country_code_format",
        ),
        CheckConstraint(
            "supplier_code = upper(supplier_code) and supplier_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_suppliers_code_format",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_suppliers_tenant_id_id"),
        UniqueConstraint("tenant_id", "supplier_code", name="uq_suppliers_tenant_id_code"),
        Index("ix_suppliers_tenant_id", "tenant_id"),
        Index("ix_suppliers_tenant_id_status", "tenant_id", "status"),
        Index("ix_suppliers_tenant_id_name", "tenant_id", "legal_name"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_code: Mapped[str] = mapped_column(String(32), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country_code: Mapped[str] = mapped_column(
        String(2), nullable=False, default="DZ", server_default="DZ"
    )
    business_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    business_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=SupplierStatus.ACTIVE.value,
        server_default=SupplierStatus.ACTIVE.value,
    )

    tenant: Mapped[Tenant] = relationship()


class Product(IDMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "status in ('active', 'inactive', 'discontinued')", name="ck_products_status"
        ),
        CheckConstraint(
            "category in ('medicine', 'medical_device', 'consumable', 'para_pharmaceutical')",
            name="ck_products_category",
        ),
        CheckConstraint(
            "dosage_form in ("
            "'tablet', 'capsule', 'syrup', 'solution', 'injection', 'cream', "
            "'ointment', 'drops', 'inhalation', 'powder')",
            name="ck_products_dosage_form",
        ),
        CheckConstraint(
            "storage_class in ('ambient', 'refrigerated', 'frozen', 'controlled')",
            name="ck_products_storage_class",
        ),
        CheckConstraint(
            "country_of_manufacture is null or ("
            "country_of_manufacture = upper(country_of_manufacture) and "
            "length(country_of_manufacture) = 2)",
            name="ck_products_country_of_manufacture_format",
        ),
        CheckConstraint(
            "barcode_gtin is null or barcode_gtin ~ '^[0-9]{8,14}$'",
            name="ck_products_barcode_format",
        ),
        CheckConstraint(
            "pharmacy_shelf_days is null or pharmacy_shelf_days >= 0",
            name="ck_products_pharmacy_shelf_nonnegative",
        ),
        CheckConstraint(
            "typed_cost is null or typed_cost >= 0", name="ck_products_typed_cost_nonnegative"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "manufacturer_id"],
            ["manufacturers.tenant_id", "manufacturers.id"],
            name="fk_products_tenant_manufacturer",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_products_tenant_id_id"),
        UniqueConstraint("tenant_id", "product_code", name="uq_products_tenant_id_code"),
        Index("ix_products_tenant_id", "tenant_id"),
        Index("ix_products_tenant_id_status", "tenant_id", "status"),
        Index("ix_products_tenant_id_category", "tenant_id", "category"),
        Index("ix_products_tenant_id_manufacturer", "tenant_id", "manufacturer_id"),
        Index("ix_products_tenant_id_barcode", "tenant_id", "barcode_gtin"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    manufacturer_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    commercial_name: Mapped[str] = mapped_column(String(255), nullable=False)
    generic_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(32), nullable=True)
    presentation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country_of_manufacture: Mapped[str | None] = mapped_column(String(2), nullable=True)
    barcode_gtin: Mapped[str | None] = mapped_column(String(14), nullable=True)
    registration_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    #: Overrides the tenant's pharmacy shelf time for this product. Null
    #: means "use the tenant's figure".
    pharmacy_shelf_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: A purchase cost typed by hand, for stock with no purchase recorded
    #: here (an opening balance). The last received purchase cost wins.
    typed_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    storage_class: Mapped[str] = mapped_column(
        String(24), nullable=False, default=StorageClass.AMBIENT.value, server_default="ambient"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ProductStatus.ACTIVE.value,
        server_default=ProductStatus.ACTIVE.value,
    )

    tenant: Mapped[Tenant] = relationship()


class ProductSupplier(TimestampMixin, Base):
    __tablename__ = "product_suppliers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_product_suppliers_tenant_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_product_suppliers_tenant_supplier",
            ondelete="RESTRICT",
        ),
        Index("ix_product_suppliers_tenant_product", "tenant_id", "product_id"),
        Index("ix_product_suppliers_tenant_supplier", "tenant_id", "supplier_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    supplier_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    supplier_product_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_preferred: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="false"
    )
