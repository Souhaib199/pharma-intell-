from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_fulfillment_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.fulfillment.models import FulfillmentStatus
from app.domains.fulfillment.schemas import (
    FulfillmentCreate,
    FulfillmentLineRead,
    FulfillmentPage,
    FulfillmentRead,
)
from app.domains.fulfillment.service import (
    FulfillmentConflict,
    FulfillmentNotFound,
    FulfillmentRecord,
    FulfillmentService,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["fulfillment"])


def _raise_fulfillment_error(exc: Exception) -> None:
    if isinstance(exc, FulfillmentNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, FulfillmentConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


def _read(record: FulfillmentRecord) -> FulfillmentRead:
    return FulfillmentRead(
        id=record.fulfillment.id,
        tenant_id=record.fulfillment.tenant_id,
        order_id=record.order.id,
        order_number=record.order.order_number,
        pharmacy_id=record.pharmacy.id,
        pharmacy_code=record.pharmacy.customer_code,
        pharmacy_name=record.pharmacy.trade_name or record.pharmacy.legal_name,
        warehouse_id=record.warehouse.id,
        warehouse_name=record.warehouse.name,
        status=FulfillmentStatus(record.fulfillment.status),
        created_by=record.fulfillment.created_by,
        prepared_by=record.fulfillment.prepared_by,
        prepared_at=record.fulfillment.prepared_at,
        dispatched_at=record.fulfillment.dispatched_at,
        delivered_at=record.fulfillment.delivered_at,
        created_at=record.fulfillment.created_at,
        updated_at=record.fulfillment.updated_at,
        lines=[
            FulfillmentLineRead(
                id=item.line.id,
                reservation_id=item.line.reservation_id,
                order_line_id=item.line.order_line_id,
                product_id=item.product.id,
                product_code=item.product.product_code,
                product_name=item.product.commercial_name,
                batch_id=item.batch.id,
                batch_number=item.batch.batch_number,
                location_id=item.location.id,
                location_code=item.location.location_code,
                quantity=item.line.quantity,
                created_at=item.line.created_at,
            )
            for item in record.lines
        ],
    )


@router.get("/fulfillments", response_model=FulfillmentPage)
async def list_fulfillments(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.FULFILLMENT_READ))],
    service: Annotated[FulfillmentService, Depends(get_fulfillment_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: FulfillmentStatus | None = None,
) -> FulfillmentPage:
    try:
        result = await service.list_fulfillments(
            current_tenant_id(actor), page=page, page_size=page_size, status=status
        )
    except Exception as exc:
        _raise_fulfillment_error(exc)
    return FulfillmentPage(
        items=[_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/fulfillments/{fulfillment_id}", response_model=FulfillmentRead)
async def get_fulfillment(
    fulfillment_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.FULFILLMENT_READ))],
    service: Annotated[FulfillmentService, Depends(get_fulfillment_service)],
) -> FulfillmentRead:
    try:
        result = await service.get_fulfillment(current_tenant_id(actor), fulfillment_id)
    except Exception as exc:
        _raise_fulfillment_error(exc)
    return _read(result)


@router.post("/orders/{order_id}/fulfill", response_model=FulfillmentRead, status_code=201)
async def fulfill_order(
    order_id: UUID,
    data: FulfillmentCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.FULFILLMENT_MANAGE))],
    service: Annotated[FulfillmentService, Depends(get_fulfillment_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> FulfillmentRead:
    try:
        result = await service.fulfill_order(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_fulfillment_error(exc)
    return _read(result)
