"""Supplier quality return and claim endpoints."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_supplier_quality_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.rbac.permissions import PermissionCode
from app.domains.supplier_quality.models import SupplierClaimStatus, SupplierReturnStatus
from app.domains.supplier_quality.schemas import (
    ClaimCreate,
    ClaimPage,
    ClaimResolve,
    DispositionCreate,
    DispositionRead,
    ReplacementReceiptLink,
    ReturnCreate,
    ReturnDispatch,
    ReturnPage,
    ShipmentLineRead,
    ShipmentRead,
    SupplierClaimRead,
    SupplierReturnRead,
)
from app.domains.supplier_quality.service import (
    SupplierQualityConflict,
    SupplierQualityNotFound,
    SupplierQualityService,
    SupplierReturnRecord,
)
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Supplier quality"])


def _raise_error(exc: Exception) -> None:
    if isinstance(exc, SupplierQualityNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, SupplierQualityConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise exc


def _return_read(record: SupplierReturnRecord) -> SupplierReturnRead:
    item = record.return_record
    return SupplierReturnRead(
        id=item.id,
        tenant_id=item.tenant_id,
        reference=item.reference,
        status=item.status,
        supplier_id=item.supplier_id,
        purchase_order_id=item.purchase_order_id,
        receipt_id=item.receipt_id,
        notes=item.notes,
        created_by=item.created_by,
        approved_by=item.approved_by,
        created_at=item.created_at,
        approved_at=item.approved_at,
        dispatched_at=item.dispatched_at,
        supplier_received_at=item.supplier_received_at,
        closed_at=item.closed_at,
        lines=record.lines,
        shipments=[
            ShipmentRead(
                id=shipment.id,
                shipment_reference=shipment.shipment_reference,
                status=shipment.status,
                dispatched_at=shipment.dispatched_at,
                supplier_received_at=shipment.supplier_received_at,
                lines=[
                    ShipmentLineRead(return_line_id=line.return_line_id, quantity=line.quantity)
                    for line in lines
                ],
            )
            for shipment, lines in record.shipments
        ],
    )


@router.post("/quality/supplier-dispositions", response_model=DispositionRead, status_code=201)
async def create_supplier_quality_disposition(
    data: DispositionCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_CREATE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DispositionRead:
    try:
        result = await service.create_disposition(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return DispositionRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.get("/quality/supplier-returns", response_model=ReturnPage)
async def list_supplier_quality_returns(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_READ))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: SupplierReturnStatus | None = None,
) -> ReturnPage:
    try:
        items, total = await service.list_returns(
            current_tenant_id(actor), page=page, page_size=page_size, status=status
        )
        return ReturnPage(
            items=[_return_read(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.get("/quality/supplier-returns/{return_id}", response_model=SupplierReturnRead)
async def get_supplier_quality_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_READ))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
) -> SupplierReturnRead:
    try:
        return _return_read(await service.get_return(current_tenant_id(actor), return_id))
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-returns", response_model=SupplierReturnRead, status_code=201)
async def create_supplier_quality_return(
    data: ReturnCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_CREATE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierReturnRead:
    try:
        result = await service.create_return(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _return_read(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-returns/{return_id}/review", response_model=SupplierReturnRead)
async def review_supplier_quality_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_REVIEW))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierReturnRead:
    try:
        result = await service.review_return(current_tenant_id(actor), return_id)
        await commit_or_raise(service.session)
        return _return_read(await service.get_return(current_tenant_id(actor), result.id))
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-returns/{return_id}/approve", response_model=SupplierReturnRead)
async def approve_supplier_quality_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_APPROVE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
    idempotency_key: Annotated[str, Query(min_length=8, max_length=128)],
) -> SupplierReturnRead:
    try:
        result = await service.approve_return(current_tenant_id(actor), return_id, idempotency_key)
        await commit_or_raise(service.session)
        return _return_read(await service.get_return(current_tenant_id(actor), result.id))
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-returns/{return_id}/dispatch", response_model=SupplierReturnRead)
async def dispatch_supplier_quality_return(
    return_id: UUID,
    data: ReturnDispatch,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_DISPATCH))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierReturnRead:
    try:
        result = await service.dispatch_return(current_tenant_id(actor), return_id, data)
        await commit_or_raise(service.session)
        return _return_read(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post(
    "/quality/supplier-returns/{return_id}/supplier-received", response_model=SupplierReturnRead
)
async def acknowledge_supplier_quality_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_DISPATCH))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
    idempotency_key: Annotated[str, Query(min_length=8, max_length=128)],
) -> SupplierReturnRead:
    try:
        result = await service.supplier_received(
            current_tenant_id(actor), return_id, idempotency_key
        )
        await commit_or_raise(service.session)
        return _return_read(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-returns/{return_id}/close", response_model=SupplierReturnRead)
async def close_supplier_quality_return(
    return_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_RETURN_APPROVE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
    idempotency_key: Annotated[str, Query(min_length=8, max_length=128)],
) -> SupplierReturnRead:
    try:
        result = await service.close_return(current_tenant_id(actor), return_id, idempotency_key)
        await commit_or_raise(service.session)
        return _return_read(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.get("/quality/supplier-claims", response_model=ClaimPage)
async def list_supplier_claims(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_READ))],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: SupplierClaimStatus | None = None,
) -> ClaimPage:
    try:
        items, total = await service.list_claims(
            current_tenant_id(actor), page=page, page_size=page_size, status=status
        )
        return ClaimPage(
            items=[SupplierClaimRead.model_validate(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-claims", response_model=SupplierClaimRead, status_code=201)
async def create_supplier_claim(
    data: ClaimCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_CREATE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierClaimRead:
    try:
        result = await service.create_claim(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return SupplierClaimRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-claims/{claim_id}/submit", response_model=SupplierClaimRead)
async def submit_supplier_claim(
    claim_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_MANAGE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
    idempotency_key: Annotated[str, Query(min_length=8, max_length=128)],
) -> SupplierClaimRead:
    try:
        result = await service.submit_claim(current_tenant_id(actor), claim_id, idempotency_key)
        await commit_or_raise(service.session)
        return SupplierClaimRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-claims/{claim_id}/acknowledge", response_model=SupplierClaimRead)
async def acknowledge_supplier_claim(
    claim_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_MANAGE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierClaimRead:
    try:
        result = await service.acknowledge_claim(current_tenant_id(actor), claim_id)
        await commit_or_raise(service.session)
        return SupplierClaimRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post("/quality/supplier-claims/{claim_id}/resolve", response_model=SupplierClaimRead)
async def resolve_supplier_claim(
    claim_id: UUID,
    data: ClaimResolve,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_RESOLVE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierClaimRead:
    try:
        result = await service.resolve_claim(current_tenant_id(actor), claim_id, data)
        await commit_or_raise(service.session)
        return SupplierClaimRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError


@router.post(
    "/quality/supplier-claims/{claim_id}/replacement-receipt", response_model=SupplierClaimRead
)
async def link_supplier_replacement_receipt(
    claim_id: UUID,
    data: ReplacementReceiptLink,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.SUPPLIER_CLAIM_RESOLVE))
    ],
    service: Annotated[SupplierQualityService, Depends(get_supplier_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> SupplierClaimRead:
    try:
        result = await service.link_replacement_receipt(current_tenant_id(actor), claim_id, data)
        await commit_or_raise(service.session)
        return SupplierClaimRead.model_validate(result)
    except Exception as exc:
        _raise_error(exc)
    raise AssertionError
