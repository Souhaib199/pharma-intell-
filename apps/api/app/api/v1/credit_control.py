"""Authenticated finance endpoints for customer payment-term governance."""

from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_credit_control_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.credit_control.schemas import (
    ContactAttemptCreate,
    ContactAttemptRead,
    CreditControlSummary,
    GraceCreate,
    GraceRead,
    HoldCreate,
    HoldRead,
    HoldRelease,
    OrderOverrideCreate,
    PaymentTermsUpdate,
    ReceivablePage,
    ReceivableRead,
    TermsRead,
)
from app.domains.credit_control.service import (
    CreditControlConflict,
    CreditControlNotFound,
    CreditControlService,
    CreditControlValidation,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Credit control"])


def _error(exc: Exception) -> None:
    if isinstance(exc, CreditControlNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, CreditControlConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, CreditControlValidation):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


def _terms(value) -> TermsRead:
    return TermsRead(
        payment_term_days=value.payment_term_days,
        grace_period_days=value.grace_period_days,
        payment_terms_enabled=value.payment_terms_enabled,
        source=value.source,
        credit_limit=value.credit_limit,
    )


def _hold(value) -> HoldRead:
    return HoldRead(
        id=value.id,
        pharmacy_id=value.pharmacy_id,
        status=value.status,
        reason=value.reason,
        notes=value.notes,
        effective_at=value.effective_at,
        released_at=value.released_at,
    )


def _contact(value) -> ContactAttemptRead:
    return ContactAttemptRead(
        id=value.id,
        pharmacy_id=value.pharmacy_id,
        invoice_id=value.invoice_id,
        channel=value.channel,
        outcome=value.outcome,
        notes=value.notes,
        promised_payment_date=value.promised_payment_date,
        created_at=value.created_at,
    )


def _grace(value) -> GraceRead:
    return GraceRead(
        id=value.id,
        invoice_id=value.invoice_id,
        grace_days_snapshot=value.grace_days_snapshot,
        grace_until=value.grace_until,
        reason=value.reason,
        is_extension=value.is_extension,
        granted_at=value.granted_at,
    )


@router.get("/finance/receivables", response_model=ReceivablePage)
async def list_receivables(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_RECEIVABLES_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    as_of: date | None = None,
):
    items, total = await service.list_receivables(
        current_tenant_id(actor), page=page, page_size=page_size, as_of=as_of
    )
    return ReceivablePage(
        items=[ReceivableRead(**item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/finance/receivables/summary", response_model=CreditControlSummary)
async def receivables_summary(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_RECEIVABLES_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    as_of: date | None = None,
):
    return await service.summary(current_tenant_id(actor), as_of)


@router.get("/finance/credit-control/customers/{pharmacy_id}/terms", response_model=TermsRead)
async def customer_terms(
    pharmacy_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
):
    try:
        result = await service.terms(current_tenant_id(actor), pharmacy_id)
    except Exception as exc:
        _error(exc)
    return _terms(result)


@router.get("/finance/credit-control/holds", response_model=list[HoldRead])
async def list_holds(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
):
    return [_hold(item) for item in await service.list_holds(current_tenant_id(actor))]


@router.get("/finance/credit-control/contact-attempts", response_model=list[ContactAttemptRead])
async def list_contacts(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    pharmacy_id: UUID | None = None,
):
    return [
        _contact(item)
        for item in await service.list_contacts(current_tenant_id(actor), pharmacy_id)
    ]


@router.get("/finance/credit-control/grace", response_model=list[GraceRead])
async def list_grace(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_READ))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    invoice_id: UUID | None = None,
):
    return [_grace(item) for item in await service.list_grace(current_tenant_id(actor), invoice_id)]


@router.patch("/finance/credit-control/customers/{pharmacy_id}/terms", response_model=TermsRead)
async def update_customer_terms(
    pharmacy_id: UUID,
    data: PaymentTermsUpdate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_TERMS))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.update_terms(current_tenant_id(actor), data, pharmacy_id)
        await commit_or_raise(service.session)
        return _terms(result)
    except Exception as exc:
        _error(exc)


@router.patch("/finance/credit-control/tenant-terms", response_model=TermsRead)
async def update_tenant_terms(
    data: PaymentTermsUpdate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_TERMS))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.update_terms(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _terms(result)
    except Exception as exc:
        _error(exc)


@router.post(
    "/finance/credit-control/contact-attempts", response_model=ContactAttemptRead, status_code=201
)
async def create_contact(
    data: ContactAttemptCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_CONTACT))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.contact(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _contact(result)
    except Exception as exc:
        _error(exc)


@router.post("/finance/credit-control/grace", response_model=GraceRead, status_code=201)
async def grant_grace(
    data: GraceCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_GRACE))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.grant_grace(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _grace(result)
    except Exception as exc:
        _error(exc)


@router.post("/finance/credit-control/holds", response_model=HoldRead, status_code=201)
async def place_hold(
    data: HoldCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_HOLD))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.place_hold(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _hold(result)
    except Exception as exc:
        _error(exc)


@router.post("/finance/credit-control/holds/{hold_id}/release", response_model=HoldRead)
async def release_hold(
    hold_id: UUID,
    data: HoldRelease,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_RELEASE))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.release_hold(current_tenant_id(actor), hold_id, data.reason)
        await commit_or_raise(service.session)
        return _hold(result)
    except Exception as exc:
        _error(exc)


@router.post("/orders/{order_id}/credit-hold-override", status_code=201)
async def override_order(
    order_id: UUID,
    data: OrderOverrideCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.FINANCE_CREDIT_CONTROL_OVERRIDE))
    ],
    service: Annotated[CreditControlService, Depends(get_credit_control_service)],
    _: Annotated[None, Depends(require_csrf_token)],
):
    try:
        result = await service.override_order(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
        return {
            "id": result.id,
            "order_id": result.order_id,
            "idempotency_key": result.idempotency_key,
        }
    except Exception as exc:
        _error(exc)
