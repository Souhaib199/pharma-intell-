"""Institution-scoped commercial ordering, delivery receipt, and finance endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_current_institutional_context,
    get_institutional_commercial_service,
    get_institutional_returns_service,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.institutional.commercial_schemas import (
    CommercialAccountRead,
    CommercialAccountUpdate,
    CommercialDeliveryRead,
    CommercialFinanceRead,
    CommercialFulfillRequest,
    CommercialOrderRead,
    CommercialPaymentCreate,
    CommercialPaymentRead,
    CustomerPriceCreate,
    DeliveryDestinationCreate,
    DeliveryDestinationRead,
    InstitutionalAnalyticsRead,
    InstitutionalCatalogItem,
    InstitutionalCatalogPage,
    InstitutionalReceiptCreate,
    InstitutionalReceiptRead,
    PriceAssignmentCreate,
    PriceListCreate,
    PriceListItemCreate,
    ProcurementConvertRequest,
)
from app.domains.institutional.commercial_service import (
    InstitutionalCommercialConflict,
    InstitutionalCommercialNotFound,
    InstitutionalCommercialService,
)
from app.domains.portal.schemas import PortalNotificationPage, PortalNotificationRead
from app.domains.returns.schemas import ReturnCreate, ReturnPage, ReturnRead
from app.domains.returns.service import (
    ReturnsConflict,
    ReturnsNotFound,
    ReturnsService,
    ReturnsValidation,
)

router = APIRouter(prefix="/institution/commercial", tags=["Institutional commercial"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, InstitutionalCommercialNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, InstitutionalCommercialConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, ReturnsNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, ReturnsConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, ReturnsValidation):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


@router.get("/account", response_model=CommercialAccountRead)
async def account(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> CommercialAccountRead:
    try:
        return CommercialAccountRead.model_validate(
            await service.account_read(), from_attributes=True
        )
    except Exception as exc:
        _raise(exc)


@router.put("/account", response_model=CommercialAccountRead)
async def update_account(
    data: CommercialAccountUpdate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialAccountRead:
    try:
        result = await service.upsert_account(data)
        await commit_or_raise(service.session)
        return CommercialAccountRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.get("/catalog", response_model=InstitutionalCatalogPage)
async def catalog(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    search: str | None = Query(default=None, max_length=100),
) -> InstitutionalCatalogPage:
    try:
        items = [
            InstitutionalCatalogItem.model_validate(item) for item in await service.catalog(search)
        ]
        return InstitutionalCatalogPage(items=items, total=len(items))
    except Exception as exc:
        _raise(exc)


@router.get("/destinations", response_model=list[DeliveryDestinationRead])
async def destinations(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> list[DeliveryDestinationRead]:
    try:
        return [
            DeliveryDestinationRead.model_validate(item, from_attributes=True)
            for item in await service.destinations()
        ]
    except Exception as exc:
        _raise(exc)


@router.post("/destinations", response_model=DeliveryDestinationRead, status_code=201)
async def create_destination(
    data: DeliveryDestinationCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> DeliveryDestinationRead:
    try:
        result = await service.create_destination(data)
        await commit_or_raise(service.session)
        return DeliveryDestinationRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.post("/price-lists", status_code=201)
async def create_price_list(
    data: PriceListCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.create_price_list(data)
        await commit_or_raise(service.session)
        return {"id": row.id, "name": row.name, "currency_code": row.currency_code}
    except Exception as exc:
        _raise(exc)


@router.post("/price-lists/{price_list_id}/items", status_code=201)
async def add_price_list_item(
    price_list_id: UUID,
    data: PriceListItemCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.add_price_list_item(price_list_id, data)
        await commit_or_raise(service.session)
        return {"id": row.id, "product_id": row.product_id, "unit_price": row.unit_price}
    except Exception as exc:
        _raise(exc)


@router.post("/price-list-assignment", status_code=201)
async def assign_price_list(
    data: PriceAssignmentCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.assign_price_list(data)
        await commit_or_raise(service.session)
        return {"id": row.id, "price_list_id": row.price_list_id}
    except Exception as exc:
        _raise(exc)


@router.post("/customer-prices", status_code=201)
async def add_customer_price(
    data: CustomerPriceCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.add_customer_price(data)
        await commit_or_raise(service.session)
        return {"id": row.id, "product_id": row.product_id, "unit_price": row.unit_price}
    except Exception as exc:
        _raise(exc)


@router.post("/procurement/{request_id}/convert", response_model=CommercialOrderRead)
async def convert_procurement(
    request_id: UUID,
    data: ProcurementConvertRequest,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialOrderRead:
    try:
        order = await service.convert_procurement(request_id, data)
        await commit_or_raise(service.session)
        return CommercialOrderRead.model_validate(await service.order_read(order.id))
    except Exception as exc:
        _raise(exc)


@router.get("/orders", response_model=list[CommercialOrderRead])
async def orders(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> list[CommercialOrderRead]:
    try:
        return [
            CommercialOrderRead.model_validate(await service.order_read(order.id))
            for order in await service.list_orders()
        ]
    except Exception as exc:
        _raise(exc)


@router.get("/orders/{order_id}", response_model=CommercialOrderRead)
async def order(
    order_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> CommercialOrderRead:
    try:
        return CommercialOrderRead.model_validate(await service.order_read(order_id))
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/cancel", response_model=CommercialOrderRead)
async def cancel_order(
    order_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialOrderRead:
    try:
        await service.cancel_order(order_id)
        await commit_or_raise(service.session)
        return CommercialOrderRead.model_validate(await service.order_read(order_id))
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/confirm", response_model=CommercialOrderRead)
async def confirm_order(
    order_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialOrderRead:
    try:
        await service.confirm_order(order_id)
        await commit_or_raise(service.session)
        return CommercialOrderRead.model_validate(await service.order_read(order_id))
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/fulfill", status_code=201)
async def fulfill_order(
    order_id: UUID,
    data: CommercialFulfillRequest,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        fulfillment = await service.fulfill(order_id, data)
        await commit_or_raise(service.session)
        return {
            "id": fulfillment.id,
            "order_id": fulfillment.order_id,
            "status": fulfillment.status,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/delivery", response_model=CommercialDeliveryRead, status_code=201)
async def create_delivery(
    order_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
    destination_id: UUID | None = None,
) -> CommercialDeliveryRead:
    try:
        result = await service.create_delivery(order_id, destination_id)
        await commit_or_raise(service.session)
        return CommercialDeliveryRead(
            id=result.id,
            delivery_number=result.delivery_number,
            order_id=result.order_id,
            status=result.status,
            delivery_destination_id=result.delivery_destination_id,
            planned_date=result.planned_date,
        )
    except Exception as exc:
        _raise(exc)


@router.post("/deliveries/{delivery_id}/{status}", response_model=CommercialDeliveryRead)
async def update_delivery(
    delivery_id: UUID,
    status: str,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialDeliveryRead:
    try:
        result = await service.set_delivery_status(delivery_id, status)
        await commit_or_raise(service.session)
        return CommercialDeliveryRead(
            id=result.id,
            delivery_number=result.delivery_number,
            order_id=result.order_id,
            status=result.status,
            delivery_destination_id=result.delivery_destination_id,
            planned_date=result.planned_date,
        )
    except Exception as exc:
        _raise(exc)


@router.post("/receipts", response_model=InstitutionalReceiptRead, status_code=201)
async def receive(
    data: InstitutionalReceiptCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InstitutionalReceiptRead:
    try:
        result = await service.receive(data)
        await commit_or_raise(service.session)
        return InstitutionalReceiptRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/invoice", status_code=201)
async def create_invoice(
    order_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        invoice = await service.create_invoice(order_id)
        await commit_or_raise(service.session)
        return {
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
            "grand_total": invoice.grand_total,
            "due_date": invoice.due_date,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/invoices/{invoice_id}/issue", status_code=200)
async def issue_invoice(
    invoice_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        invoice = await service.issue_invoice(invoice_id)
        await commit_or_raise(service.session)
        return {
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/payments", response_model=CommercialPaymentRead, status_code=201)
async def record_payment(
    data: CommercialPaymentCreate,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> CommercialPaymentRead:
    try:
        result = await service.record_payment(data)
        await commit_or_raise(service.session)
        return CommercialPaymentRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/finance", response_model=CommercialFinanceRead)
async def finance(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> CommercialFinanceRead:
    try:
        return CommercialFinanceRead.model_validate(await service.finance(), from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.get("/analytics", response_model=InstitutionalAnalyticsRead)
async def analytics(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
) -> InstitutionalAnalyticsRead:
    try:
        return InstitutionalAnalyticsRead.model_validate(await service.analytics())
    except Exception as exc:
        _raise(exc)


@router.get("/notifications", response_model=PortalNotificationPage)
async def notifications(
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PortalNotificationPage:
    try:
        result = await service.notifications(page, page_size)
        return PortalNotificationPage(
            items=[PortalNotificationRead.model_validate(item) for item in result["items"]],
            page=result["page"],
            page_size=result["page_size"],
            total=result["total"],
            unread_count=result["unread_count"],
        )
    except Exception as exc:
        _raise(exc)


@router.post("/notifications/{notification_id}/read", response_model=PortalNotificationPage)
async def mark_notification_read(
    notification_id: UUID,
    service: Annotated[
        InstitutionalCommercialService, Depends(get_institutional_commercial_service)
    ],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PortalNotificationPage:
    try:
        await service.mark_notification_read(notification_id)
        await commit_or_raise(service.session)
        result = await service.notifications()
        return PortalNotificationPage(
            items=[PortalNotificationRead.model_validate(item) for item in result["items"]],
            page=result["page"],
            page_size=result["page_size"],
            total=result["total"],
            unread_count=result["unread_count"],
        )
    except Exception as exc:
        _raise(exc)


@router.get("/returns", response_model=ReturnPage)
async def list_returns(
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    service: Annotated[ReturnsService, Depends(get_institutional_returns_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> ReturnPage:
    try:
        return await service.list_returns(
            context.tenant_id,
            page=page,
            page_size=page_size,
            workspace_id=context.workspace.id,
        )
    except Exception as exc:
        _raise(exc)


@router.get("/returns/{return_id}", response_model=ReturnRead)
async def get_return(
    return_id: UUID,
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    service: Annotated[ReturnsService, Depends(get_institutional_returns_service)],
) -> ReturnRead:
    try:
        return await service.get_return(
            context.tenant_id, return_id, workspace_id=context.workspace.id
        )
    except Exception as exc:
        _raise(exc)


@router.post("/returns", response_model=ReturnRead, status_code=201)
async def request_return(
    data: ReturnCreate,
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    service: Annotated[ReturnsService, Depends(get_institutional_returns_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.request_from_institution(context, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)
