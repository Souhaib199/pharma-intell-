"""Purchase order and inbound receiving endpoints."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_deletion_service,
    get_purchasing_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.inventory.service import InventoryConflict, InventoryNotFound
from app.domains.purchasing.models import PurchaseOrderStatus as PurchaseOrderStatusModel
from app.domains.purchasing.schemas import (
    PurchaseDeliveryCreate,
    PurchaseOrderCreate,
    PurchaseOrderLineRead,
    PurchaseOrderPage,
    PurchaseOrderRead,
    PurchaseOrderStatus,
    PurchaseOrderUpdate,
    PurchaseReceiptCreate,
    PurchaseReceiptLineRead,
    PurchaseReceiptPage,
    PurchaseReceiptRead,
)
from app.domains.purchasing.service import (
    PurchaseOrderLineRecord,
    PurchaseOrderRecord,
    PurchaseOrderSelfApproval,
    PurchaseReceiptRecord,
    PurchasingConflict,
    PurchasingNotFound,
    PurchasingService,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

router = APIRouter(tags=["Purchasing"])


def _raise_purchasing_error(exc: Exception) -> None:
    if isinstance(exc, PurchaseOrderSelfApproval):
        raise ApplicationError(
            code="purchase_order_self_approval",
            message=str(exc),
            status_code=HTTPStatus.CONFLICT,
        ) from exc
    # Receiving goes through inventory, whose refusals (an inactive depot, a
    # location in another depot) were reaching the browser as a crash.
    if isinstance(exc, (PurchasingNotFound, InventoryNotFound)):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, (PurchasingConflict, InventoryConflict)):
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


def _line_read(record: PurchaseOrderLineRecord) -> PurchaseOrderLineRead:
    return PurchaseOrderLineRead(
        id=record.line.id,
        product_id=record.line.product_id,
        product_code=record.line.product_code_snapshot,
        product_name=record.line.product_name_snapshot,
        ordered_quantity=record.line.ordered_quantity,
        received_quantity=record.received_quantity,
        remaining_quantity=record.remaining_quantity,
        unit_cost=record.line.unit_cost,
        line_subtotal=record.line.line_subtotal,
        created_at=record.line.created_at,
    )


def _receipt_read(record: PurchaseReceiptRecord) -> PurchaseReceiptRead:
    receipt = record.receipt
    return PurchaseReceiptRead(
        id=receipt.id,
        receipt_number=receipt.receipt_number,
        purchase_order_id=receipt.purchase_order_id,
        supplier_id=receipt.supplier_id,
        warehouse_id=receipt.warehouse_id,
        location_id=receipt.location_id,
        received_date=receipt.received_date,
        supplier_document_reference=receipt.supplier_document_reference,
        idempotency_key=receipt.idempotency_key,
        received_by=receipt.received_by,
        created_at=receipt.created_at,
        lines=[
            PurchaseReceiptLineRead(
                id=line.id,
                purchase_order_line_id=line.purchase_order_line_id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                quantity=line.quantity,
                created_at=line.created_at,
            )
            for line in record.lines
        ],
    )


def _order_read(record: PurchaseOrderRecord) -> PurchaseOrderRead:
    order = record.order
    return PurchaseOrderRead(
        id=order.id,
        tenant_id=order.tenant_id,
        po_number=order.po_number,
        supplier_id=order.supplier_id,
        supplier_code=record.supplier.supplier_code,
        supplier_name=record.supplier.display_name or record.supplier.legal_name,
        status=PurchaseOrderStatus(order.status),
        currency_code=order.currency_code,
        subtotal=order.subtotal,
        expected_delivery_date=order.expected_delivery_date,
        supplier_reference=order.supplier_reference,
        internal_note=order.internal_note,
        created_by=order.created_by,
        approved_by=order.approved_by,
        submitted_at=order.submitted_at,
        approved_at=order.approved_at,
        cancelled_at=order.cancelled_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
        lines=[_line_read(line) for line in record.lines],
        receipts=[
            PurchaseReceiptRead(
                id=receipt.id,
                receipt_number=receipt.receipt_number,
                purchase_order_id=receipt.purchase_order_id,
                supplier_id=receipt.supplier_id,
                warehouse_id=receipt.warehouse_id,
                location_id=receipt.location_id,
                received_date=receipt.received_date,
                supplier_document_reference=receipt.supplier_document_reference,
                idempotency_key=receipt.idempotency_key,
                received_by=receipt.received_by,
                created_at=receipt.created_at,
                lines=[],
            )
            for receipt in record.receipts
        ],
    )


@router.get("/purchase-orders", response_model=PurchaseOrderPage)
async def list_purchase_orders(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: PurchaseOrderStatus | None = None,
    supplier_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=100),
) -> PurchaseOrderPage:
    try:
        result = await service.list_orders(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            status=PurchaseOrderStatusModel(status.value) if status else None,
            supplier_id=supplier_id,
            search=search,
        )
    except Exception as exc:
        _raise_purchasing_error(exc)
    return PurchaseOrderPage(
        items=[_order_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/purchase-orders", response_model=PurchaseOrderRead, status_code=201)
async def create_purchase_order(
    data: PurchaseOrderCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseOrderRead:
    try:
        result = await service.create_order(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _order_read(result)


@router.get("/purchase-orders/{order_id}", response_model=PurchaseOrderRead)
async def get_purchase_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
) -> PurchaseOrderRead:
    try:
        result = await service.get_order(current_tenant_id(actor), order_id)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _order_read(result)


@router.patch("/purchase-orders/{order_id}", response_model=PurchaseOrderRead)
async def update_purchase_order(
    order_id: UUID,
    data: PurchaseOrderUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseOrderRead:
    try:
        result = await service.update_order(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _order_read(result)


async def _transition(
    order_id: UUID,
    actor: CurrentActor,
    service: PurchasingService,
    operation: str,
) -> PurchaseOrderRead:
    try:
        tenant_id = current_tenant_id(actor)
        result = await getattr(service, operation)(tenant_id, order_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _order_read(result)


@router.post("/purchase-orders/{order_id}/submit", response_model=PurchaseOrderRead)
async def submit_purchase_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseOrderRead:
    return await _transition(order_id, actor, service, "submit_order")


@router.post("/purchase-orders/{order_id}/approve", response_model=PurchaseOrderRead)
async def approve_purchase_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_APPROVE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseOrderRead:
    return await _transition(order_id, actor, service, "approve_order")


@router.delete("/purchase-orders/{order_id}", status_code=204)
async def delete_purchase_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_purchase_order(current_tenant_id(actor), order_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.post("/purchase-orders/{order_id}/cancel", response_model=PurchaseOrderRead)
async def cancel_purchase_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseOrderRead:
    return await _transition(order_id, actor, service, "cancel_order")


@router.post(
    "/purchase-orders/{order_id}/receive", response_model=PurchaseReceiptRead, status_code=201
)
async def receive_purchase_order(
    order_id: UUID,
    data: PurchaseReceiptCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseReceiptRead:
    try:
        result = await service.receive_order(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _receipt_read(result)


@router.post(
    "/purchase-orders/{order_id}/deliveries",
    response_model=PurchaseReceiptRead,
    status_code=201,
)
async def receive_purchase_delivery(
    order_id: UUID,
    data: PurchaseDeliveryCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_MANAGE))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PurchaseReceiptRead:
    """Receive a whole delivery note: every line lands in quarantine, or none does."""
    try:
        result = await service.receive_delivery(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_purchasing_error(exc)
    return _receipt_read(result)


@router.get("/receiving", response_model=PurchaseOrderPage)
async def list_receiving_orders(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PurchaseOrderPage:
    try:
        result = await service.list_orders(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            statuses=(
                PurchaseOrderStatusModel.APPROVED,
                PurchaseOrderStatusModel.PARTIALLY_RECEIVED,
            ),
        )
    except Exception as exc:
        _raise_purchasing_error(exc)
    return PurchaseOrderPage(
        items=[_order_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/purchase-receipts", response_model=PurchaseReceiptPage)
async def list_purchase_receipts(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    purchase_order_id: UUID | None = None,
) -> PurchaseReceiptPage:
    try:
        result = await service.list_receipts(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            purchase_order_id=purchase_order_id,
        )
    except Exception as exc:
        _raise_purchasing_error(exc)
    return PurchaseReceiptPage(
        items=[_receipt_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/suppliers/{supplier_id}/purchase-orders", response_model=PurchaseOrderPage)
async def supplier_purchase_history(
    supplier_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
    service: Annotated[PurchasingService, Depends(get_purchasing_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PurchaseOrderPage:
    try:
        result = await service.list_orders(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            supplier_id=supplier_id,
        )
    except Exception as exc:
        _raise_purchasing_error(exc)
    return PurchaseOrderPage(
        items=[_order_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )
