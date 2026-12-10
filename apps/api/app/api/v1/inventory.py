from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_deletion_service,
    get_inventory_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.inventory.models import MovementType, WarehouseStatus
from app.domains.inventory.schemas import (
    BatchCreate,
    BatchPage,
    BatchRead,
    ExpiryBucket,
    InventoryOperation,
    InventoryPage,
    InventoryRead,
    InventoryStatus,
    InventorySummary,
    LocationCreate,
    LocationPage,
    LocationRead,
    LocationUpdate,
    PutAwayCandidate,
    PutAwayCreate,
    PutAwayQueue,
    StockAdjustmentCreate,
    StockMovementPage,
    StockMovementRead,
    StockReceiptCreate,
    StockTransferCreate,
    WarehouseCreate,
    WarehousePage,
    WarehouseRead,
    WarehouseUpdate,
)
from app.domains.inventory.schemas import (
    BatchStatus as BatchStatusSchema,
)
from app.domains.inventory.service import (
    BatchRecord,
    InventoryConflict,
    InventoryNotFound,
    InventoryRecord,
    InventoryService,
    WarehouseRecord,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

router = APIRouter(tags=["Inventory"])


def _raise_inventory_error(exc: Exception) -> None:
    if isinstance(exc, InventoryNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, InventoryConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        ) from exc
    raise exc


def _warehouse_read(record: WarehouseRecord) -> WarehouseRead:
    return WarehouseRead.model_validate(record.warehouse).model_copy(
        update={"location_count": record.location_count}
    )


def _expiry_details(expiry_date: date) -> tuple[int, ExpiryBucket]:
    days = (expiry_date - date.today()).days
    if days < 0:
        bucket = ExpiryBucket.EXPIRED
    elif days <= 30:
        bucket = ExpiryBucket.WITHIN_30_DAYS
    elif days <= 60:
        bucket = ExpiryBucket.WITHIN_60_DAYS
    elif days <= 90:
        bucket = ExpiryBucket.WITHIN_90_DAYS
    else:
        bucket = ExpiryBucket.OVER_90_DAYS
    return days, bucket


def _batch_read(record: BatchRecord) -> BatchRead:
    expiry_days, expiry_bucket = _expiry_details(record.batch.expiry_date)
    return BatchRead(
        id=record.batch.id,
        tenant_id=record.batch.tenant_id,
        product_id=record.batch.product_id,
        product_code=record.product.product_code,
        product_name=record.product.commercial_name,
        batch_number=record.batch.batch_number,
        manufacture_date=record.batch.manufacture_date,
        expiry_date=record.batch.expiry_date,
        supplier_id=record.batch.supplier_id,
        supplier_name=record.supplier_name,
        received_date=record.batch.received_date,
        status=record.batch.status,
        quality_status=record.batch.quality_status or "released",
        quantity=record.quantity,
        expiry_days=expiry_days,
        expiry_bucket=expiry_bucket,
        created_at=record.batch.created_at,
        updated_at=record.batch.updated_at,
    )


def _inventory_read(record: InventoryRecord) -> InventoryRead:
    expiry_days, expiry_bucket = _expiry_details(record.batch.expiry_date)
    if record.balance.available_quantity == 0:
        status = InventoryStatus.OUT_OF_STOCK
    elif expiry_days < 0:
        status = InventoryStatus.EXPIRED
    elif expiry_days <= 30:
        status = InventoryStatus.NEAR_EXPIRY
    else:
        status = InventoryStatus.AVAILABLE
    return InventoryRead(
        tenant_id=record.balance.tenant_id,
        location_id=record.balance.location_id,
        warehouse_id=record.warehouse.id,
        product_id=record.balance.product_id,
        batch_id=record.balance.batch_id,
        warehouse_code=record.warehouse.warehouse_code,
        warehouse_name=record.warehouse.name,
        location_code=record.location.location_code,
        location_name=record.location.name,
        product_code=record.product.product_code,
        product_name=record.product.commercial_name,
        batch_number=record.batch.batch_number,
        expiry_date=record.batch.expiry_date,
        quantity=record.balance.quantity,
        available_quantity=record.balance.available_quantity,
        status=status,
        quality_status=record.batch.quality_status or "released",
        expiry_days=expiry_days,
        expiry_bucket=expiry_bucket,
    )


def _operation_read(result) -> InventoryOperation:
    return InventoryOperation(
        balances=[_inventory_read(item) for item in result.balances],
        movements=[StockMovementRead.model_validate(item) for item in result.movements],
    )


@router.get("/warehouses", response_model=WarehousePage)
async def list_warehouses(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    status: WarehouseStatus | None = None,
) -> WarehousePage:
    try:
        result = await service.list_warehouses(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            search=search,
            status=status,
        )
    except Exception as exc:
        _raise_inventory_error(exc)
    return WarehousePage(
        items=[_warehouse_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/warehouses", response_model=WarehouseRead, status_code=201)
async def create_warehouse(
    data: WarehouseCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> WarehouseRead:
    try:
        warehouse = await service.create_warehouse(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        record = await service.get_warehouse(current_tenant_id(actor), warehouse.id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _warehouse_read(record)


@router.get("/warehouses/{warehouse_id}", response_model=WarehouseRead)
async def get_warehouse(
    warehouse_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> WarehouseRead:
    try:
        record = await service.get_warehouse(current_tenant_id(actor), warehouse_id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _warehouse_read(record)


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseRead)
async def update_warehouse(
    warehouse_id: UUID,
    data: WarehouseUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> WarehouseRead:
    try:
        await service.update_warehouse(current_tenant_id(actor), warehouse_id, data)
        await commit_or_raise(service.session)
        record = await service.get_warehouse(current_tenant_id(actor), warehouse_id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _warehouse_read(record)


@router.delete("/warehouses/{warehouse_id}", status_code=204)
async def delete_warehouse(
    warehouse_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_warehouse(current_tenant_id(actor), warehouse_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.get("/warehouses/{warehouse_id}/locations", response_model=LocationPage)
async def list_locations(
    warehouse_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=100),
) -> LocationPage:
    try:
        result = await service.list_locations(
            current_tenant_id(actor), warehouse_id, page=page, page_size=page_size
        )
    except Exception as exc:
        _raise_inventory_error(exc)
    return LocationPage(
        items=[LocationRead.model_validate(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/warehouses/{warehouse_id}/locations", response_model=LocationRead, status_code=201)
async def create_location(
    warehouse_id: UUID,
    data: LocationCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> LocationRead:
    try:
        location = await service.create_location(current_tenant_id(actor), warehouse_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return LocationRead.model_validate(location)


@router.get("/locations/{location_id}", response_model=LocationRead)
async def get_location(
    location_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> LocationRead:
    try:
        location = await service.get_location(current_tenant_id(actor), location_id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return LocationRead.model_validate(location)


@router.patch("/locations/{location_id}", response_model=LocationRead)
async def update_location(
    location_id: UUID,
    data: LocationUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> LocationRead:
    try:
        location = await service.update_location(current_tenant_id(actor), location_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return LocationRead.model_validate(location)


@router.delete("/locations/{location_id}", status_code=204)
async def delete_location(
    location_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.WAREHOUSES_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_location(current_tenant_id(actor), location_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.get("/inventory/batches", response_model=BatchPage)
async def list_batches(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    product_id: UUID | None = None,
    status: BatchStatusSchema | None = None,
    expiry_bucket: ExpiryBucket | None = None,
) -> BatchPage:
    try:
        result = await service.list_batches(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            search=search,
            product_id=product_id,
            status=status,
            expiry_bucket=expiry_bucket,
        )
    except Exception as exc:
        _raise_inventory_error(exc)
    return BatchPage(
        items=[_batch_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/inventory/batches", response_model=BatchRead, status_code=201)
async def create_batch(
    data: BatchCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> BatchRead:
    try:
        batch = await service.create_batch(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        record = await service.get_batch(current_tenant_id(actor), batch.id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _batch_read(record)


@router.get("/inventory/batches/{batch_id}", response_model=BatchRead)
async def get_batch(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> BatchRead:
    try:
        record = await service.get_batch(current_tenant_id(actor), batch_id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _batch_read(record)


@router.get("/inventory", response_model=InventoryPage)
async def list_inventory(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    product_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    location_id: UUID | None = None,
    batch_id: UUID | None = None,
    status: InventoryStatus | None = None,
) -> InventoryPage:
    try:
        result = await service.list_inventory(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            search=search,
            product_id=product_id,
            warehouse_id=warehouse_id,
            location_id=location_id,
            batch_id=batch_id,
            status=status,
        )
    except Exception as exc:
        _raise_inventory_error(exc)
    return InventoryPage(
        items=[_inventory_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/inventory/summary", response_model=InventorySummary)
async def inventory_summary(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
) -> InventorySummary:
    try:
        (
            stocked_products,
            total_units,
            near_expiry,
            expired,
            warehouse_count,
        ) = await service.get_summary(current_tenant_id(actor))
    except Exception as exc:
        _raise_inventory_error(exc)
    return InventorySummary(
        stocked_products=stocked_products,
        total_units=total_units,
        near_expiry_batches=near_expiry,
        expired_batches=expired,
        warehouse_count=warehouse_count,
    )


@router.get("/inventory/movements", response_model=StockMovementPage)
async def list_movements(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    product_id: UUID | None = None,
    batch_id: UUID | None = None,
    location_id: UUID | None = None,
    movement_type: MovementType | None = None,
) -> StockMovementPage:
    try:
        result = await service.list_movements(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            product_id=product_id,
            batch_id=batch_id,
            location_id=location_id,
            movement_type=movement_type,
        )
    except Exception as exc:
        _raise_inventory_error(exc)
    return StockMovementPage(
        items=[StockMovementRead.model_validate(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/inventory/receipts", response_model=InventoryOperation, status_code=201)
async def receive_stock(
    data: StockReceiptCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InventoryOperation:
    try:
        result = await service.receive_stock(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _operation_read(result)


@router.post("/inventory/adjustments", response_model=InventoryOperation, status_code=201)
async def adjust_stock(
    data: StockAdjustmentCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_ADJUST))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InventoryOperation:
    try:
        result = await service.adjust_stock(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _operation_read(result)


@router.post("/inventory/transfers", response_model=InventoryOperation, status_code=201)
async def transfer_stock(
    data: StockTransferCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InventoryOperation:
    try:
        result = await service.transfer_stock(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _operation_read(result)


@router.get("/inventory/put-aways", response_model=PutAwayQueue)
async def put_away_queue(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    warehouse_id: UUID | None = None,
) -> PutAwayQueue:
    """What is standing where it cannot be sold from, and where it may go."""
    try:
        result = await service.put_away_queue(current_tenant_id(actor), warehouse_id=warehouse_id)
    except Exception as exc:
        _raise_inventory_error(exc)
    return PutAwayQueue(
        items=[
            PutAwayCandidate(
                batch_id=item.batch.id,
                product_id=item.product.id,
                product_code=item.product.product_code,
                product_name=item.product.commercial_name,
                storage_class=item.product.storage_class,
                batch_number=item.batch.batch_number,
                expiry_date=item.batch.expiry_date,
                quality_status=item.batch.quality_status,
                quantity=int(item.balance.quantity),
                from_location_id=item.location.id,
                from_location_code=item.location.location_code,
                from_location_name=item.location.name,
                suitable_location_ids=list(item.suitable_location_ids),
            )
            for item in result.items
        ],
        locations=[LocationRead.model_validate(location) for location in result.locations],
    )


@router.post("/inventory/put-aways", response_model=InventoryOperation, status_code=201)
async def put_away_stock(
    data: PutAwayCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[InventoryService, Depends(get_inventory_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InventoryOperation:
    try:
        result = await service.put_away(
            current_tenant_id(actor),
            data.batch_id,
            data.from_location_id,
            data.to_location_id,
            data.quantity,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_inventory_error(exc)
    return _operation_read(result)
