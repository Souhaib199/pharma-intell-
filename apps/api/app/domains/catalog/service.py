"""Tenant-scoped product master, supplier, and manufacturer operations."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import (
    Manufacturer,
    ManufacturerStatus,
    Product,
    ProductCategory,
    ProductStatus,
    ProductSupplier,
    StorageClass,
    Supplier,
    SupplierStatus,
)
from app.domains.catalog.schemas import (
    ManufacturerCreate,
    ManufacturerUpdate,
    ProductCreate,
    ProductSupplierCreate,
    ProductUpdate,
    SupplierCreate,
    SupplierUpdate,
)
from app.domains.inventory.models import InventoryBalance
from app.services.audit import AuditService

CATALOG_PAGE_SIZE_MAX = 100


class CatalogNotFound(Exception):
    """A catalog resource is absent or outside the current tenant."""


class CatalogConflict(Exception):
    """A catalog operation conflicts with existing tenant state."""


@dataclass(frozen=True, slots=True)
class ProductRecord:
    product: Product
    manufacturer_name: str | None
    supplier_count: int
    stock_units: int = 0
    available_units: int = 0


@dataclass(frozen=True, slots=True)
class SupplierRecord:
    supplier: Supplier
    product_count: int


@dataclass(frozen=True, slots=True)
class ProductPageResult:
    items: list[ProductRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class SupplierPageResult:
    items: list[SupplierRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class ManufacturerPageResult:
    items: list[Manufacturer]
    page: int
    page_size: int
    total: int


class CatalogService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def create_manufacturer(self, tenant_id: UUID, data: ManufacturerCreate) -> Manufacturer:
        try:
            manufacturer = Manufacturer(tenant_id=tenant_id, **data.model_dump())
            self.session.add(manufacturer)
            await self.session.flush()
            await self.session.refresh(manufacturer)
        except IntegrityError as exc:
            await self.session.rollback()
            raise CatalogConflict("A manufacturer with that name already exists.") from exc
        await self._record(tenant_id, AuditActionCode.MANUFACTURER_CREATED, manufacturer.id)
        return manufacturer

    async def get_manufacturer(self, tenant_id: UUID, manufacturer_id: UUID) -> Manufacturer:
        manufacturer = await self.session.scalar(
            select(Manufacturer).where(
                Manufacturer.tenant_id == tenant_id,
                Manufacturer.id == manufacturer_id,
            )
        )
        if manufacturer is None:
            raise CatalogNotFound
        return manufacturer

    async def list_manufacturers(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        status: ManufacturerStatus | None = None,
    ) -> ManufacturerPageResult:
        self._validate_pagination(page, page_size)
        statement = select(Manufacturer).where(Manufacturer.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(Manufacturer.status == status.value)
        if search and (term := search.strip()):
            statement = statement.where(
                or_(Manufacturer.name.ilike(f"%{term}%"), Manufacturer.country_code == term.upper())
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(Manufacturer.name, Manufacturer.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return ManufacturerPageResult(list(result.scalars().all()), page, page_size, total)

    async def update_manufacturer(
        self, tenant_id: UUID, manufacturer_id: UUID, data: ManufacturerUpdate
    ) -> Manufacturer:
        manufacturer = await self.get_manufacturer(tenant_id, manufacturer_id)
        previous_status = manufacturer.status
        update_data = data.model_dump(exclude_unset=True, exclude_none=False)
        if update_data.get("status") is not None:
            update_data["status"] = update_data["status"].value
        for field, value in update_data.items():
            setattr(manufacturer, field, value)
        await self.session.flush()
        await self.session.refresh(manufacturer)
        if previous_status != manufacturer.status:
            action = (
                AuditActionCode.MANUFACTURER_ACTIVATED
                if manufacturer.status == ManufacturerStatus.ACTIVE.value
                else AuditActionCode.MANUFACTURER_DEACTIVATED
            )
            await self._record(tenant_id, action, manufacturer.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.MANUFACTURER_UPDATED, manufacturer.id)
        return manufacturer

    async def create_supplier(self, tenant_id: UUID, data: SupplierCreate) -> Supplier:
        try:
            supplier = Supplier(tenant_id=tenant_id, **data.model_dump())
            self.session.add(supplier)
            await self.session.flush()
            await self.session.refresh(supplier)
        except IntegrityError as exc:
            await self.session.rollback()
            raise CatalogConflict("A supplier with that code already exists.") from exc
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CREATED, supplier.id)
        return supplier

    async def get_supplier(self, tenant_id: UUID, supplier_id: UUID) -> Supplier:
        supplier = await self.session.scalar(
            select(Supplier).where(Supplier.tenant_id == tenant_id, Supplier.id == supplier_id)
        )
        if supplier is None:
            raise CatalogNotFound
        return supplier

    async def list_suppliers(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        status: SupplierStatus | None = None,
    ) -> SupplierPageResult:
        self._validate_pagination(page, page_size)
        product_count = (
            select(func.count(ProductSupplier.product_id))
            .where(
                ProductSupplier.tenant_id == tenant_id,
                ProductSupplier.supplier_id == Supplier.id,
            )
            .correlate(Supplier)
            .scalar_subquery()
        )
        statement = select(Supplier, product_count).where(Supplier.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(Supplier.status == status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Supplier.supplier_code.ilike(pattern.upper()),
                    Supplier.legal_name.ilike(pattern),
                    Supplier.display_name.ilike(pattern),
                    Supplier.business_email.ilike(pattern.lower()),
                    Supplier.business_phone.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(Supplier.created_at.desc(), Supplier.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return SupplierPageResult(
            [SupplierRecord(supplier, int(count)) for supplier, count in result.all()],
            page,
            page_size,
            total,
        )

    async def update_supplier(
        self, tenant_id: UUID, supplier_id: UUID, data: SupplierUpdate
    ) -> Supplier:
        supplier = await self.get_supplier(tenant_id, supplier_id)
        previous_status = supplier.status
        update_data = data.model_dump(exclude_unset=True, exclude_none=False)
        if update_data.get("status") is not None:
            update_data["status"] = update_data["status"].value
        for field, value in update_data.items():
            setattr(supplier, field, value)
        await self.session.flush()
        await self.session.refresh(supplier)
        if previous_status != supplier.status:
            action = (
                AuditActionCode.SUPPLIER_ACTIVATED
                if supplier.status == SupplierStatus.ACTIVE.value
                else AuditActionCode.SUPPLIER_DEACTIVATED
            )
            await self._record(tenant_id, action, supplier.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.SUPPLIER_UPDATED, supplier.id)
        return supplier

    async def create_product(self, tenant_id: UUID, data: ProductCreate) -> Product:
        if data.manufacturer_id is not None:
            await self.get_manufacturer(tenant_id, data.manufacturer_id)
        try:
            product = Product(tenant_id=tenant_id, **data.model_dump())
            self.session.add(product)
            await self.session.flush()
            await self.session.refresh(product)
        except IntegrityError as exc:
            await self.session.rollback()
            raise CatalogConflict("A product with that code already exists.") from exc
        await self._record(tenant_id, AuditActionCode.PRODUCT_CREATED, product.id)
        return product

    async def get_product(self, tenant_id: UUID, product_id: UUID) -> ProductRecord:
        record = await self._product_statement(tenant_id, product_id=product_id)
        if record is None:
            raise CatalogNotFound
        return record

    async def list_products(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        status: ProductStatus | None = None,
        category: ProductCategory | None = None,
        manufacturer_id: UUID | None = None,
        dosage_form: str | None = None,
        storage_class: StorageClass | None = None,
        supplier_id: UUID | None = None,
    ) -> ProductPageResult:
        self._validate_pagination(page, page_size)
        statement = self._product_query(tenant_id)
        if status is not None:
            statement = statement.where(Product.status == status.value)
        if category is not None:
            statement = statement.where(Product.category == category.value)
        if manufacturer_id is not None:
            statement = statement.where(Product.manufacturer_id == manufacturer_id)
        if dosage_form:
            statement = statement.where(Product.dosage_form == dosage_form)
        if storage_class is not None:
            statement = statement.where(Product.storage_class == storage_class.value)
        if supplier_id is not None:
            statement = statement.where(
                Product.id.in_(
                    select(ProductSupplier.product_id).where(
                        ProductSupplier.tenant_id == tenant_id,
                        ProductSupplier.supplier_id == supplier_id,
                    )
                )
            )
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Product.product_code.ilike(pattern.upper()),
                    Product.commercial_name.ilike(pattern),
                    Product.generic_name.ilike(pattern),
                    Product.strength.ilike(pattern),
                    Product.presentation.ilike(pattern),
                    Product.barcode_gtin.ilike(pattern),
                    Product.registration_reference.ilike(pattern),
                )
            )
        total_statement = select(func.count()).select_from(statement.subquery())
        total = int(await self.session.scalar(total_statement) or 0)
        result = await self.session.execute(
            statement.order_by(Product.created_at.desc(), Product.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return ProductPageResult(
            [
                ProductRecord(product, manufacturer_name, int(count), int(units), int(available))
                for product, manufacturer_name, count, units, available in result.all()
            ],
            page,
            page_size,
            total,
        )

    async def update_product(
        self, tenant_id: UUID, product_id: UUID, data: ProductUpdate
    ) -> Product:
        record = await self.get_product(tenant_id, product_id)
        if "manufacturer_id" in data.model_fields_set and data.manufacturer_id is not None:
            await self.get_manufacturer(tenant_id, data.manufacturer_id)
        previous_status = record.product.status
        update_data = data.model_dump(exclude_unset=True, exclude_none=False)
        for field in ("category", "dosage_form", "storage_class", "status"):
            if update_data.get(field) is not None and hasattr(update_data[field], "value"):
                update_data[field] = update_data[field].value
        for field, value in update_data.items():
            setattr(record.product, field, value)
        await self.session.flush()
        await self.session.refresh(record.product)
        if previous_status != record.product.status:
            action = {
                ProductStatus.ACTIVE.value: AuditActionCode.PRODUCT_ACTIVATED,
                ProductStatus.INACTIVE.value: AuditActionCode.PRODUCT_DEACTIVATED,
                ProductStatus.DISCONTINUED.value: AuditActionCode.PRODUCT_DISCONTINUED,
            }[record.product.status]
            await self._record(tenant_id, action, record.product.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.PRODUCT_UPDATED, record.product.id)
        return record.product

    async def list_product_suppliers(
        self, tenant_id: UUID, product_id: UUID
    ) -> list[tuple[ProductSupplier, Supplier]]:
        await self.get_product(tenant_id, product_id)
        result = await self.session.execute(
            select(ProductSupplier, Supplier)
            .join(
                Supplier,
                and_(
                    Supplier.tenant_id == ProductSupplier.tenant_id,
                    Supplier.id == ProductSupplier.supplier_id,
                ),
            )
            .where(
                ProductSupplier.tenant_id == tenant_id,
                ProductSupplier.product_id == product_id,
            )
            .order_by(ProductSupplier.is_preferred.desc(), Supplier.legal_name, Supplier.id)
        )
        return list(result.all())

    async def assign_supplier(
        self, tenant_id: UUID, product_id: UUID, supplier_id: UUID, data: ProductSupplierCreate
    ) -> ProductSupplier:
        await self.get_product(tenant_id, product_id)
        await self.get_supplier(tenant_id, supplier_id)
        existing = await self.session.scalar(
            select(ProductSupplier).where(
                ProductSupplier.tenant_id == tenant_id,
                ProductSupplier.product_id == product_id,
                ProductSupplier.supplier_id == supplier_id,
            )
        )
        if existing is not None:
            raise CatalogConflict("That supplier is already linked to the product.")
        if data.is_preferred:
            await self.session.execute(
                update(ProductSupplier)
                .where(
                    ProductSupplier.tenant_id == tenant_id,
                    ProductSupplier.product_id == product_id,
                )
                .values(is_preferred=False)
            )
        link = ProductSupplier(
            tenant_id=tenant_id,
            product_id=product_id,
            supplier_id=supplier_id,
            **data.model_dump(),
        )
        self.session.add(link)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PRODUCT_SUPPLIER_ASSIGNED, product_id)
        return link

    async def remove_supplier(self, tenant_id: UUID, product_id: UUID, supplier_id: UUID) -> None:
        await self.get_product(tenant_id, product_id)
        link = await self.session.scalar(
            select(ProductSupplier).where(
                ProductSupplier.tenant_id == tenant_id,
                ProductSupplier.product_id == product_id,
                ProductSupplier.supplier_id == supplier_id,
            )
        )
        if link is None:
            raise CatalogNotFound
        await self.session.delete(link)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PRODUCT_SUPPLIER_REMOVED, product_id)

    async def list_supplier_products(
        self, tenant_id: UUID, supplier_id: UUID
    ) -> list[ProductRecord]:
        await self.get_supplier(tenant_id, supplier_id)
        statement = self._product_query(tenant_id).where(
            Product.id.in_(
                select(ProductSupplier.product_id).where(
                    ProductSupplier.tenant_id == tenant_id,
                    ProductSupplier.supplier_id == supplier_id,
                )
            )
        )
        result = await self.session.execute(statement.order_by(Product.commercial_name, Product.id))
        return [
            ProductRecord(product, manufacturer_name, int(count), int(units), int(available))
            for product, manufacturer_name, count, units, available in result.all()
        ]

    def _product_query(self, tenant_id: UUID):
        supplier_count = (
            select(func.count(ProductSupplier.supplier_id))
            .where(
                ProductSupplier.tenant_id == tenant_id,
                ProductSupplier.product_id == Product.id,
            )
            .correlate(Product)
            .scalar_subquery()
        )
        # Units across every depot, so the catalogue can say at a glance what
        # is in stock without a second request per row.
        stock_units, available_units = (
            select(func.coalesce(func.sum(column), 0))
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.product_id == Product.id,
            )
            .correlate(Product)
            .scalar_subquery()
            for column in (InventoryBalance.quantity, InventoryBalance.available_quantity)
        )
        return (
            select(Product, Manufacturer.name, supplier_count, stock_units, available_units)
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.tenant_id == Product.tenant_id,
                    Manufacturer.id == Product.manufacturer_id,
                ),
            )
            .where(Product.tenant_id == tenant_id)
        )

    async def _product_statement(
        self, tenant_id: UUID, *, product_id: UUID
    ) -> ProductRecord | None:
        result = await self.session.execute(
            self._product_query(tenant_id).where(Product.id == product_id)
        )
        row = result.first()
        if not row:
            return None
        return ProductRecord(row[0], row[1], int(row[2]), int(row[3]), int(row[4]))

    async def _record(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=action_code.value.split(".")[0],
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > CATALOG_PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
