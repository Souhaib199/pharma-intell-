from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_catalog_service,
    get_deletion_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.catalog.models import (
    DosageForm,
    ManufacturerStatus,
    ProductCategory,
    ProductStatus,
    StorageClass,
    SupplierStatus,
)
from app.domains.catalog.schemas import (
    ManufacturerCreate,
    ManufacturerPage,
    ManufacturerRead,
    ManufacturerUpdate,
    ProductCreate,
    ProductPage,
    ProductRead,
    ProductSupplierCreate,
    ProductSupplierRead,
    ProductUpdate,
    SupplierCreate,
    SupplierPage,
    SupplierRead,
    SupplierUpdate,
)
from app.domains.catalog.service import (
    CatalogConflict,
    CatalogNotFound,
    CatalogService,
    ProductRecord,
    SupplierRecord,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

router = APIRouter(tags=["Catalog"])


def _raise_catalog_error(exc: Exception) -> None:
    if isinstance(exc, CatalogNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, CatalogConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


def _product_read(record: ProductRecord) -> ProductRead:
    return ProductRead.model_validate(record.product).model_copy(
        update={
            "manufacturer_name": record.manufacturer_name,
            "supplier_count": record.supplier_count,
            "stock_units": record.stock_units,
            "available_units": record.available_units,
        }
    )


def _supplier_read(record: SupplierRecord) -> SupplierRead:
    return SupplierRead.model_validate(record.supplier).model_copy(
        update={"product_count": record.product_count}
    )


def _manufacturer_read(manufacturer) -> ManufacturerRead:
    return ManufacturerRead.model_validate(manufacturer)


def _link_read(link, supplier) -> ProductSupplierRead:
    return ProductSupplierRead(
        supplier_id=supplier.id,
        supplier_code=supplier.supplier_code,
        supplier_name=supplier.display_name or supplier.legal_name,
        supplier_product_code=link.supplier_product_code,
        is_preferred=link.is_preferred,
    )


@router.get("/manufacturers", response_model=ManufacturerPage)
async def list_manufacturers(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    status: ManufacturerStatus | None = None,
) -> ManufacturerPage:
    try:
        result = await service.list_manufacturers(
            current_tenant_id(actor), page=page, page_size=page_size, search=search, status=status
        )
    except Exception as exc:
        _raise_catalog_error(exc)
    return ManufacturerPage(
        items=[_manufacturer_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/manufacturers", response_model=ManufacturerRead, status_code=201)
async def create_manufacturer(
    data: ManufacturerCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ManufacturerRead:
    try:
        manufacturer = await service.create_manufacturer(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _manufacturer_read(manufacturer)


@router.get("/manufacturers/{manufacturer_id}", response_model=ManufacturerRead)
async def get_manufacturer(
    manufacturer_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> ManufacturerRead:
    try:
        manufacturer = await service.get_manufacturer(current_tenant_id(actor), manufacturer_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _manufacturer_read(manufacturer)


@router.patch("/manufacturers/{manufacturer_id}", response_model=ManufacturerRead)
async def update_manufacturer(
    manufacturer_id: UUID,
    data: ManufacturerUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ManufacturerRead:
    try:
        manufacturer = await service.update_manufacturer(
            current_tenant_id(actor), manufacturer_id, data
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _manufacturer_read(manufacturer)


@router.delete("/manufacturers/{manufacturer_id}", status_code=204)
async def delete_manufacturer(
    manufacturer_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_manufacturer(current_tenant_id(actor), manufacturer_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.get("/products", response_model=ProductPage)
async def list_products(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    status: ProductStatus | None = None,
    category: ProductCategory | None = None,
    manufacturer_id: UUID | None = None,
    dosage_form: DosageForm | None = None,
    storage_class: StorageClass | None = None,
    supplier_id: UUID | None = None,
) -> ProductPage:
    try:
        result = await service.list_products(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            search=search,
            status=status,
            category=category,
            manufacturer_id=manufacturer_id,
            dosage_form=dosage_form.value if dosage_form else None,
            storage_class=storage_class,
            supplier_id=supplier_id,
        )
    except Exception as exc:
        _raise_catalog_error(exc)
    return ProductPage(
        items=[_product_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/products", response_model=ProductRead, status_code=201)
async def create_product(
    data: ProductCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProductRead:
    tenant_id = current_tenant_id(actor)
    try:
        product = await service.create_product(tenant_id, data)
        await commit_or_raise(service.session)
        record = await service.get_product(tenant_id, product.id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _product_read(record)


@router.get("/products/{product_id}/suppliers", response_model=list[ProductSupplierRead])
async def list_product_suppliers(
    product_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> list[ProductSupplierRead]:
    try:
        links = await service.list_product_suppliers(current_tenant_id(actor), product_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return [_link_read(link, supplier) for link, supplier in links]


@router.post(
    "/products/{product_id}/suppliers/{supplier_id}",
    response_model=ProductSupplierRead,
    status_code=201,
)
async def assign_product_supplier(
    product_id: UUID,
    supplier_id: UUID,
    data: ProductSupplierCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProductSupplierRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.assign_supplier(tenant_id, product_id, supplier_id, data)
        await commit_or_raise(service.session)
        links = await service.list_product_suppliers(tenant_id, product_id)
        link = next((item for item in links if item[0].supplier_id == supplier_id), None)
        if link is None:
            raise CatalogNotFound
    except Exception as exc:
        _raise_catalog_error(exc)
    return _link_read(*link)


@router.delete("/products/{product_id}/suppliers/{supplier_id}", status_code=204)
async def remove_product_supplier(
    product_id: UUID,
    supplier_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.remove_supplier(current_tenant_id(actor), product_id, supplier_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_catalog_error(exc)
    return Response(status_code=204)


@router.get("/products/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> ProductRead:
    try:
        record = await service.get_product(current_tenant_id(actor), product_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _product_read(record)


@router.patch("/products/{product_id}", response_model=ProductRead)
async def update_product(
    product_id: UUID,
    data: ProductUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProductRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.update_product(tenant_id, product_id, data)
        await commit_or_raise(service.session)
        record = await service.get_product(tenant_id, product_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _product_read(record)


@router.delete("/products/{product_id}", status_code=204)
async def delete_product(
    product_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRODUCTS_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_product(current_tenant_id(actor), product_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.get("/suppliers", response_model=SupplierPage)
async def list_suppliers(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    status: SupplierStatus | None = None,
) -> SupplierPage:
    try:
        result = await service.list_suppliers(
            current_tenant_id(actor), page=page, page_size=page_size, search=search, status=status
        )
    except Exception as exc:
        _raise_catalog_error(exc)
    return SupplierPage(
        items=[_supplier_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/suppliers", response_model=SupplierRead, status_code=201)
async def create_supplier(
    data: SupplierCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierRead:
    try:
        supplier = await service.create_supplier(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _supplier_read(SupplierRecord(supplier, 0))


@router.get("/suppliers/{supplier_id}/products", response_model=list[ProductRead])
async def list_supplier_products(
    supplier_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> list[ProductRead]:
    try:
        products = await service.list_supplier_products(current_tenant_id(actor), supplier_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return [_product_read(item) for item in products]


@router.get("/suppliers/{supplier_id}", response_model=SupplierRead)
async def get_supplier(
    supplier_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_READ))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> SupplierRead:
    try:
        supplier = await service.get_supplier(current_tenant_id(actor), supplier_id)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _supplier_read(SupplierRecord(supplier, 0))


@router.patch("/suppliers/{supplier_id}", response_model=SupplierRead)
async def update_supplier(
    supplier_id: UUID,
    data: SupplierUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_MANAGE))],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierRead:
    try:
        supplier = await service.update_supplier(current_tenant_id(actor), supplier_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_catalog_error(exc)
    return _supplier_read(SupplierRecord(supplier, 0))


@router.delete("/suppliers/{supplier_id}", status_code=204)
async def delete_supplier(
    supplier_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIERS_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_supplier(current_tenant_id(actor), supplier_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)
