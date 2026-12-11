from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_deletion_service,
    get_order_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.orders.models import AllocationStatus, OrderStatus, ReservationStatus
from app.domains.orders.schemas import (
    AvailabilityRead,
    CreditPosition,
    OrderCreate,
    OrderLineRead,
    OrderPage,
    OrderRead,
    OrderUpdate,
    PriceCreate,
    PricePage,
    PriceRead,
    PriceUpdate,
    ReservationRead,
)
from app.domains.orders.service import (
    CustomerCreditHoldConflict,
    InsufficientStock,
    OrderLineRecord,
    OrderRecord,
    OrdersConflict,
    OrderService,
    OrdersNotFound,
    PriceRecord,
    ReservationRecord,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

pricing_router = APIRouter(prefix="/pricing", tags=["Pricing"])
orders_router = APIRouter(prefix="/orders", tags=["Orders"])


def _raise_order_error(exc: Exception) -> None:
    if isinstance(exc, OrdersNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, InsufficientStock):
        raise ApplicationError(
            code="insufficient_stock",
            message="There is not enough available stock to allocate this order.",
            status_code=HTTPStatus.CONFLICT,
            details={"requested": str(exc.requested), "available": str(exc.available)},
        ) from exc
    if isinstance(exc, CustomerCreditHoldConflict):
        raise ApplicationError(
            code="customer_credit_hold",
            message=(
                "Ordering is temporarily unavailable for this customer. "
                "Please contact the supplier."
            ),
            status_code=HTTPStatus.CONFLICT,
        ) from exc
    if isinstance(exc, OrdersConflict):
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


def _price_read(record: PriceRecord) -> PriceRead:
    return PriceRead(
        id=record.price.id,
        tenant_id=record.price.tenant_id,
        product_id=record.price.product_id,
        product_code=record.product.product_code,
        product_name=record.product.commercial_name,
        currency_code=record.price.currency_code,
        unit_price=record.price.unit_price,
        effective_from=record.price.effective_from,
        effective_to=record.price.effective_to,
        active=record.price.active,
        created_at=record.price.created_at,
        updated_at=record.price.updated_at,
    )


def _line_read(record: OrderLineRecord) -> OrderLineRead:
    return OrderLineRead(
        id=record.line.id,
        product_id=record.product.id,
        product_code=record.product.product_code,
        product_name=record.product.commercial_name,
        requested_quantity=record.line.requested_quantity,
        unit_price=record.line.unit_price,
        line_subtotal=record.line.line_subtotal,
        available_quantity=record.available_quantity,
    )


def _reservation_read(record: ReservationRecord) -> ReservationRead:
    return ReservationRead(
        id=record.reservation.id,
        batch_id=record.batch.id,
        batch_number=record.batch.batch_number,
        location_id=record.location.id,
        location_code=record.location.location_code,
        quantity=record.reservation.quantity,
        status=ReservationStatus(record.reservation.status),
        released_at=record.reservation.released_at,
        consumed_at=record.reservation.consumed_at,
        created_at=record.reservation.created_at,
    )


def _order_read(record: OrderRecord) -> OrderRead:
    return OrderRead(
        id=record.order.id,
        tenant_id=record.order.tenant_id,
        pharmacy_id=record.pharmacy.id,
        pharmacy_code=record.pharmacy.customer_code,
        pharmacy_name=record.pharmacy.trade_name or record.pharmacy.legal_name,
        order_number=record.order.order_number,
        status=OrderStatus(record.order.status),
        allocation_status=AllocationStatus(record.order.allocation_status),
        currency_code=record.order.currency_code,
        subtotal=record.order.subtotal,
        grand_total=record.order.grand_total,
        customer_reference=record.order.customer_reference,
        notes=record.order.notes,
        created_by=record.order.created_by,
        created_at=record.order.created_at,
        updated_at=record.order.updated_at,
        submitted_at=record.order.submitted_at,
        confirmed_at=record.order.confirmed_at,
        cancelled_at=record.order.cancelled_at,
        lines=[_line_read(line) for line in record.lines],
        reservations=[_reservation_read(item) for item in record.reservations],
    )


@pricing_router.get("", response_model=PricePage)
async def list_prices(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
    service: Annotated[OrderService, Depends(get_order_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    product_id: UUID | None = None,
    active: bool | None = None,
) -> PricePage:
    try:
        result = await service.list_prices(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            product_id=product_id,
            active=active,
        )
    except Exception as exc:
        _raise_order_error(exc)
    return PricePage(
        items=[_price_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@pricing_router.post("", response_model=PriceRead, status_code=201)
async def create_price(
    data: PriceCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PriceRead:
    try:
        price = await service.create_price(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _price_read(await service.get_price(current_tenant_id(actor), price.id))
    except Exception as exc:
        _raise_order_error(exc)
    raise AssertionError("unreachable")


@pricing_router.patch("/{price_id}", response_model=PriceRead)
async def update_price(
    price_id: UUID,
    data: PriceUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PriceRead:
    try:
        await service.update_price(current_tenant_id(actor), price_id, data)
        await commit_or_raise(service.session)
        return _price_read(await service.get_price(current_tenant_id(actor), price_id))
    except Exception as exc:
        _raise_order_error(exc)
    raise AssertionError("unreachable")


@pricing_router.delete("/{price_id}", status_code=204)
async def delete_price(
    price_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_price(current_tenant_id(actor), price_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@orders_router.get("", response_model=OrderPage)
async def list_orders(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_READ))],
    service: Annotated[OrderService, Depends(get_order_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    status: OrderStatus | None = None,
) -> OrderPage:
    try:
        result = await service.list_orders(
            current_tenant_id(actor), page=page, page_size=page_size, search=search, status=status
        )
    except Exception as exc:
        _raise_order_error(exc)
    return OrderPage(
        items=[_order_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@orders_router.get("/availability", response_model=AvailabilityRead)
async def get_availability(
    product_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_READ))],
    service: Annotated[OrderService, Depends(get_order_service)],
) -> AvailabilityRead:
    try:
        result = await service.get_product_availability(current_tenant_id(actor), product_id)
    except Exception as exc:
        _raise_order_error(exc)
    return AvailabilityRead(
        product_id=result.product_id,
        on_hand=result.on_hand,
        reserved=result.reserved,
        quarantined=result.quarantined,
        released_usable=result.released_usable,
        available=result.available,
    )


@orders_router.get("/credit", response_model=CreditPosition)
async def get_credit_position(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
) -> CreditPosition:
    try:
        limit, exposure, on_hold = await service.credit_position(
            current_tenant_id(actor), pharmacy_id
        )
    except Exception as exc:
        _raise_order_error(exc)
    return CreditPosition(
        pharmacy_id=pharmacy_id, credit_limit=limit, exposure=exposure, on_hold=on_hold
    )


@orders_router.post("", response_model=OrderRead, status_code=201)
async def create_order(
    data: OrderCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    try:
        result = await service.create_order(current_tenant_id(actor), actor.user_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_order_error(exc)
    return _order_read(result)


@orders_router.get("/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_READ))],
    service: Annotated[OrderService, Depends(get_order_service)],
) -> OrderRead:
    try:
        result = await service.get_order(current_tenant_id(actor), order_id)
    except Exception as exc:
        _raise_order_error(exc)
    return _order_read(result)


@orders_router.patch("/{order_id}", response_model=OrderRead)
async def update_order(
    order_id: UUID,
    data: OrderUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    try:
        result = await service.update_order(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_order_error(exc)
    return _order_read(result)


@orders_router.delete("/{order_id}", status_code=204)
async def delete_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_order(current_tenant_id(actor), order_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


async def _mutate_order(
    service: OrderService, tenant_id: UUID, order_id: UUID, action
) -> OrderRead:
    try:
        result = await action(tenant_id, order_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_order_error(exc)
    return _order_read(result)


@orders_router.post("/{order_id}/submit", response_model=OrderRead)
async def submit_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    return await _mutate_order(service, current_tenant_id(actor), order_id, service.submit_order)


@orders_router.post("/{order_id}/confirm", response_model=OrderRead)
async def confirm_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    return await _mutate_order(service, current_tenant_id(actor), order_id, service.confirm_order)


@orders_router.post("/{order_id}/allocate", response_model=OrderRead)
async def allocate_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    return await _mutate_order(service, current_tenant_id(actor), order_id, service.allocate_order)


@orders_router.post("/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(
    order_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ORDERS_MANAGE))],
    service: Annotated[OrderService, Depends(get_order_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> OrderRead:
    return await _mutate_order(service, current_tenant_id(actor), order_id, service.cancel_order)
