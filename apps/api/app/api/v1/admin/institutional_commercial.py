"""Internal distributor controls for institutional commercial operations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_institutional_commercial_admin_service,
    get_returns_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, validate_page
from app.core.errors import ApplicationError
from app.domains.institutional.commercial_admin import (
    CommercialAdminConflict,
    CommercialAdminNotFound,
    InstitutionalCommercialAdminService,
)
from app.domains.institutional.commercial_admin_schemas import (
    CommercialAdminAccountUpdate,
    CommercialAdminAnalyticsRead,
    CommercialAdminOrderPage,
    CommercialAdminWorkspaceRead,
    CreditNoteRead,
    CreditNoteVoidRequest,
)
from app.domains.institutional.commercial_schemas import (
    CommercialDeliveryRead,
    CommercialFulfillRequest,
    CustomerPriceCreate,
    PriceAssignmentCreate,
    PriceListCreate,
    PriceListItemCreate,
)
from app.domains.rbac.permissions import PermissionCode
from app.domains.returns.schemas import (
    InstitutionalReturnReceiptCreate,
    ReturnRead,
    ReturnRejectRequest,
)
from app.domains.returns.service import (
    ReturnsConflict,
    ReturnsNotFound,
    ReturnsService,
    ReturnsValidation,
)
from app.services.authorization import CurrentActor

router = APIRouter(
    prefix="/institutional-commercial", tags=["Administration - Institutional commercial"]
)


def _raise(exc: Exception) -> None:
    if isinstance(exc, (CommercialAdminNotFound, ReturnsNotFound)):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, (CommercialAdminConflict, ReturnsConflict)):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, ReturnsValidation):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


@router.get("/workspaces", response_model=list[CommercialAdminWorkspaceRead])
async def list_workspaces(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ACCOUNTS_READ))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
) -> list[CommercialAdminWorkspaceRead]:
    return [
        CommercialAdminWorkspaceRead.model_validate(item)
        for item in await service.list_workspaces(current_tenant_id(actor))
    ]


@router.put("/workspaces/{workspace_id}/account", response_model=CommercialAdminWorkspaceRead)
async def update_account(
    workspace_id: UUID,
    data: CommercialAdminAccountUpdate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ACCOUNTS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> CommercialAdminWorkspaceRead:
    try:
        await service.update_account(current_tenant_id(actor), workspace_id, data)
        await commit_or_raise(service.session)
        items = await service.list_workspaces(current_tenant_id(actor))
        return CommercialAdminWorkspaceRead.model_validate(
            next(item for item in items if item["workspace_id"] == workspace_id)
        )
    except Exception as exc:
        _raise(exc)


@router.post("/price-lists", status_code=201)
async def create_price_list(
    data: PriceListCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_PRICING_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        row = await service.create_price_list(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return {
            "id": row.id,
            "name": row.name,
            "currency_code": row.currency_code,
            "active": row.active,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/price-lists/{price_list_id}/items", status_code=201)
async def add_price_list_item(
    price_list_id: UUID,
    data: PriceListItemCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_PRICING_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        row = await service.add_price_list_item(current_tenant_id(actor), price_list_id, data)
        await commit_or_raise(service.session)
        return {"id": row.id, "product_id": row.product_id, "unit_price": row.unit_price}
    except Exception as exc:
        _raise(exc)


@router.post("/workspaces/{workspace_id}/price-list-assignments", status_code=201)
async def assign_price_list(
    workspace_id: UUID,
    data: PriceAssignmentCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_PRICING_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        row = await service.assign_price_list(current_tenant_id(actor), workspace_id, data)
        await commit_or_raise(service.session)
        return {"id": row.id, "workspace_id": row.workspace_id, "price_list_id": row.price_list_id}
    except Exception as exc:
        _raise(exc)


@router.post("/workspaces/{workspace_id}/customer-prices", status_code=201)
async def add_customer_price(
    workspace_id: UUID,
    data: CustomerPriceCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_PRICING_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        row = await service.add_customer_price(current_tenant_id(actor), workspace_id, data)
        await commit_or_raise(service.session)
        return {
            "id": row.id,
            "workspace_id": row.workspace_id,
            "product_id": row.product_id,
            "unit_price": row.unit_price,
        }
    except Exception as exc:
        _raise(exc)


@router.get("/orders", response_model=CommercialAdminOrderPage)
async def list_orders(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    customer_type: str | None = Query(default=None, pattern="^(hospital|clinic|medical_practice)$"),
    status: str | None = Query(default=None, max_length=32),
) -> CommercialAdminOrderPage:
    validate_page(page, page_size)
    return CommercialAdminOrderPage.model_validate(
        await service.list_orders(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            customer_type=customer_type,
            status=status,
        )
    )


@router.post("/orders/{order_id}/confirm")
async def confirm_order(
    order_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        order = await service.confirm_order(current_tenant_id(actor), order_id)
        await commit_or_raise(service.session)
        return {"id": order.id, "status": order.status}
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(
    order_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        order = await service.cancel_order(current_tenant_id(actor), order_id)
        await commit_or_raise(service.session)
        return {"id": order.id, "status": order.status}
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/fulfill")
async def fulfill_order(
    order_id: UUID,
    data: CommercialFulfillRequest,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        fulfillment = await service.fulfill_order(current_tenant_id(actor), order_id, data)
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
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    destination_id: UUID | None = None,
    _: Annotated[None, Depends(require_csrf_token)] = None,
) -> CommercialDeliveryRead:
    try:
        delivery = await service.order_delivery(current_tenant_id(actor), order_id, destination_id)
        await commit_or_raise(service.session)
        return CommercialDeliveryRead.model_validate(delivery, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.post("/deliveries/{delivery_id}/{status}")
async def set_delivery_status(
    delivery_id: UUID,
    status: str,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        delivery = await service.set_delivery_status(current_tenant_id(actor), delivery_id, status)
        await commit_or_raise(service.session)
        return {"id": delivery.id, "status": delivery.status}
    except Exception as exc:
        _raise(exc)


@router.post("/orders/{order_id}/invoice")
async def create_invoice(
    order_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        invoice = await service.create_invoice(current_tenant_id(actor), order_id)
        await commit_or_raise(service.session)
        return {
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/invoices/{invoice_id}/issue")
async def issue_invoice(
    invoice_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ORDERS_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict:
    try:
        invoice = await service.issue_invoice(current_tenant_id(actor), invoice_id)
        await commit_or_raise(service.session)
        return {
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/returns/{return_id}/authorize", response_model=ReturnRead)
async def authorize_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_RETURNS_MANAGE))
    ],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.authorize(current_tenant_id(actor), return_id)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/returns/{return_id}/receive", response_model=ReturnRead)
async def receive_return(
    return_id: UUID,
    receipts: list[InstitutionalReturnReceiptCreate],
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_RETURNS_MANAGE))
    ],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.receive_from_institution(
            current_tenant_id(actor), return_id, receipts
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/returns/{return_id}/approve-restock", response_model=ReturnRead)
async def approve_restock(
    return_id: UUID,
    destination_location_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_RETURNS_MANAGE))
    ],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.approve_restock(
            current_tenant_id(actor), return_id, destination_location_id
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/returns/{return_id}/reject", response_model=ReturnRead)
async def reject_return(
    return_id: UUID,
    data: ReturnRejectRequest,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_RETURNS_MANAGE))
    ],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.reject(current_tenant_id(actor), return_id, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/returns/{return_id}/credit-note", response_model=CreditNoteRead, status_code=201)
async def create_credit_note(
    return_id: UUID,
    reason: str,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_CREDIT_NOTES_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> CreditNoteRead:
    try:
        result = await service.create_credit_note(current_tenant_id(actor), return_id, reason)
        await commit_or_raise(service.session)
        return CreditNoteRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.post("/credit-notes/{credit_note_id}/issue", response_model=CreditNoteRead)
async def issue_credit_note(
    credit_note_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_CREDIT_NOTES_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> CreditNoteRead:
    try:
        result = await service.issue_credit_note(current_tenant_id(actor), credit_note_id)
        await commit_or_raise(service.session)
        return CreditNoteRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.get("/credit-notes", response_model=list[CreditNoteRead])
async def list_credit_notes(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_CREDIT_NOTES_READ))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    status: str | None = Query(default=None, pattern="^(draft|issued|void)$"),
) -> list[CreditNoteRead]:
    return [
        CreditNoteRead.model_validate(note, from_attributes=True)
        for note in await service.list_credit_notes(current_tenant_id(actor), status=status)
    ]


@router.post("/credit-notes/{credit_note_id}/void", response_model=CreditNoteRead)
async def void_credit_note(
    credit_note_id: UUID,
    data: CreditNoteVoidRequest,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_CREDIT_NOTES_MANAGE))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
    _: Annotated[None, Depends(require_csrf_token)],
) -> CreditNoteRead:
    try:
        result = await service.void_credit_note(
            current_tenant_id(actor), credit_note_id, data.reason
        )
        await commit_or_raise(service.session)
        return CreditNoteRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _raise(exc)


@router.get("/analytics", response_model=CommercialAdminAnalyticsRead)
async def analytics(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.COMMERCIAL_ACCOUNTS_READ))
    ],
    service: Annotated[
        InstitutionalCommercialAdminService, Depends(get_institutional_commercial_admin_service)
    ],
) -> CommercialAdminAnalyticsRead:
    return CommercialAdminAnalyticsRead.model_validate(
        await service.analytics(current_tenant_id(actor))
    )
