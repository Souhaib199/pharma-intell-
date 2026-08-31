from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import (
    get_current_institutional_context,
    get_current_portal_context,
    get_db_session,
    get_recall_service,
    require_csrf_token,
    require_permission,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import AsyncSession
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.portal.service import PortalContext
from app.domains.rbac.permissions import PermissionCode
from app.domains.recalls.schemas import (
    BatchTraceRead,
    RecallAcknowledgeRequest,
    RecallBatchScopeCreate,
    RecallCaseCreate,
    RecallCasePage,
    RecallCaseRead,
    RecallCloseRequest,
    RecallFinanceLinkCreate,
    RecallRecipientRead,
    RecallReturnCreate,
)
from app.domains.recalls.service import (
    RecallCaseRecord,
    RecallConflict,
    RecallNotFound,
    RecallService,
    RecallValidation,
)
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Medicine recalls"])


def _raise_error(exc: Exception) -> None:
    if isinstance(exc, RecallNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, RecallConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, RecallValidation):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


def _batch_read(item: tuple) -> dict:
    link, product, batch = item
    return {
        "id": link.id,
        "batch_id": batch.id,
        "product_id": product.id,
        "product_code": product.product_code,
        "product_name": product.commercial_name,
        "lot_number": link.lot_number_snapshot,
        "expiry_date": link.expiry_snapshot,
        "quantity_on_hand_at_activation": link.quantity_on_hand_at_activation,
        "status": link.status,
    }


def _recipient_read(item) -> RecallRecipientRead:
    recipient = item.recipient
    return RecallRecipientRead(
        id=recipient.id,
        pharmacy_id=recipient.pharmacy_id,
        workspace_id=recipient.workspace_id,
        customer_name=item.customer_name,
        customer_type=item.customer_type,
        order_id=recipient.order_id,
        delivery_id=recipient.delivery_id,
        batch_id=recipient.batch_id,
        product_name=item.product_name,
        lot_number=item.lot_number,
        quantity_delivered=recipient.quantity_delivered,
        reported_remaining=recipient.reported_remaining,
        quantity_returned=recipient.quantity_returned,
        contact_status=recipient.contact_status,
        acknowledgement_status=recipient.acknowledgement_status,
        acknowledged_at=recipient.acknowledged_at,
        first_notified_at=recipient.first_notified_at,
    )


def _case_read(record: RecallCaseRecord) -> RecallCaseRead:
    recipients = [_recipient_read(item) for item in record.recipients]
    delivered = sum(item.quantity_delivered for item in recipients)
    remaining = sum(item.reported_remaining or 0 for item in recipients)
    returned = sum(item.quantity_returned for item in recipients)
    return RecallCaseRead(
        id=record.case.id,
        tenant_id=record.case.tenant_id,
        reference=record.case.reference,
        status=record.case.status,
        source_authority=record.case.source_authority,
        official_reference=record.case.official_reference,
        notice_received_at=record.case.notice_received_at,
        effective_at=record.case.effective_at,
        target_action_deadline=record.case.target_action_deadline,
        reason=record.case.reason,
        instructions=record.case.instructions,
        activated_at=record.case.activated_at,
        closed_at=record.case.closed_at,
        closure_notes=record.case.closure_notes,
        financial_status=record.case.financial_status,
        affected_customers=len(recipients),
        acknowledged_customers=sum(item.acknowledgement_status != "pending" for item in recipients),
        units_delivered=delivered,
        units_reported_remaining=remaining,
        units_returned=returned,
        batches=[_batch_read(item) for item in record.batches],
        recipients=recipients,
        returns=[
            {
                "id": item.id,
                "recipient_id": item.recipient_id,
                "batch_id": item.batch_id,
                "quantity": item.quantity,
                "location_id": item.location_id,
                "status": item.status,
                "received_by": item.received_by,
                "received_at": item.received_at,
            }
            for item in record.returns
        ],
        financial_links=[
            {
                "id": item.id,
                "recipient_id": item.recipient_id,
                "credit_note_id": item.credit_note_id,
                "status": item.status,
                "amount": item.amount,
                "currency_code": item.currency_code,
                "external_reference": item.external_reference,
                "linked_by": item.linked_by,
                "created_at": item.created_at,
            }
            for item in record.financial_links
        ],
        timeline=[
            {
                "id": item.id,
                "event_type": item.event_type,
                "actor_user_id": item.actor_user_id,
                "details": item.details,
                "created_at": item.created_at,
            }
            for item in record.timeline
        ],
    )


@router.post("/quality/recalls", response_model=RecallCaseRead, status_code=201)
async def create_recall(
    data: RecallCaseCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_CREATE))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        result = await service.create_case(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return _case_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.get("/quality/recalls", response_model=RecallCasePage)
async def list_recalls(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_READ))],
    service: Annotated[RecallService, Depends(get_recall_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
) -> RecallCasePage:
    try:
        result = await service.list_cases(
            current_tenant_id(actor), page=page, page_size=page_size, search=search
        )
        return RecallCasePage(
            items=[_case_read(item) for item in result.items],
            page=result.page,
            page_size=result.page_size,
            total=result.total,
        )
    except Exception as exc:
        _raise_error(exc)


@router.get("/quality/recalls/{case_id}", response_model=RecallCaseRead)
async def get_recall(
    case_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_READ))],
    service: Annotated[RecallService, Depends(get_recall_service)],
) -> RecallCaseRead:
    try:
        return _case_read(await service.get_case(current_tenant_id(actor), case_id))
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/batches", response_model=RecallCaseRead)
async def scope_recall_batch(
    case_id: UUID,
    data: RecallBatchScopeCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_CREATE))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        result = await service.add_batch(current_tenant_id(actor), case_id, data)
        await commit_or_raise(service.session)
        return _case_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/review", response_model=RecallCaseRead)
async def review_recall(
    case_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_REVIEW))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        result = await service.review_case(current_tenant_id(actor), case_id)
        await commit_or_raise(service.session)
        return _case_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/activate", response_model=RecallCaseRead)
async def activate_recall(
    case_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_ACTIVATE))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        result = await service.activate_case(current_tenant_id(actor), case_id)
        await commit_or_raise(service.session)
        return _case_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.get("/quality/recalls/batches/{batch_id}/trace", response_model=BatchTraceRead)
async def batch_trace(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_READ))],
    service: Annotated[RecallService, Depends(get_recall_service)],
) -> BatchTraceRead:
    try:
        result = await service.trace_batch(current_tenant_id(actor), batch_id)
        batch, product = result.pop("batch"), result.pop("product")
        return BatchTraceRead(
            batch_id=batch.id,
            product_id=product.id,
            product_code=product.product_code,
            product_name=product.commercial_name,
            lot_number=batch.batch_number,
            expiry_date=batch.expiry_date,
            **result,
        )
    except Exception as exc:
        _raise_error(exc)


@router.post(
    "/quality/recalls/{case_id}/recipients/{recipient_id}/acknowledge",
    response_model=RecallRecipientRead,
)
async def acknowledge_recall_recipient(
    case_id: UUID,
    recipient_id: UUID,
    data: RecallAcknowledgeRequest,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_CONTACT))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallRecipientRead:
    try:
        result = await service.acknowledge(
            current_tenant_id(actor), recipient_id, data, expected_case_id=case_id
        )
        await commit_or_raise(service.session)
        return _recipient_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/returns", response_model=RecallCaseRead)
async def receive_recall_return(
    case_id: UUID,
    data: RecallReturnCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_RECEIVE_RETURN))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        await service.receive_return(current_tenant_id(actor), case_id, data)
        await commit_or_raise(service.session)
        return _case_read(await service.get_case(current_tenant_id(actor), case_id))
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/finance", response_model=RecallCaseRead)
async def link_recall_finance(
    case_id: UUID,
    data: RecallFinanceLinkCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_FINANCE))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        await service.link_finance(current_tenant_id(actor), case_id, data)
        await commit_or_raise(service.session)
        return _case_read(await service.get_case(current_tenant_id(actor), case_id))
    except Exception as exc:
        _raise_error(exc)


@router.post("/quality/recalls/{case_id}/close", response_model=RecallCaseRead)
async def close_recall(
    case_id: UUID,
    data: RecallCloseRequest,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RECALL_CLOSE))
    ],
    service: Annotated[RecallService, Depends(get_recall_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RecallCaseRead:
    try:
        result = await service.close_case(current_tenant_id(actor), case_id, data)
        await commit_or_raise(service.session)
        return _case_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.get("/portal/recalls", response_model=list[RecallCaseRead])
async def portal_recalls(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RecallCaseRead]:
    service = RecallService(session, actor_user_id=context.user.id)
    try:
        return [
            _case_read(item)
            for item in await service.portal_cases(
                context.membership.tenant_id, pharmacy_id=context.membership.pharmacy_id
            )
        ]
    except Exception as exc:
        _raise_error(exc)


@router.post("/portal/recalls/{recipient_id}/acknowledge", response_model=RecallRecipientRead)
async def portal_acknowledge_recall(
    recipient_id: UUID,
    data: RecallAcknowledgeRequest,
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> RecallRecipientRead:
    service = RecallService(
        session, actor_user_id=context.user.id, request_id=request.state.request_id
    )
    try:
        result = await service.acknowledge(
            context.membership.tenant_id,
            recipient_id,
            data.model_copy(update={"channel": "portal"}),
            portal_user_id=context.user.id,
            expected_pharmacy_id=context.membership.pharmacy_id,
        )
        await commit_or_raise(session)
        return _recipient_read(result)
    except Exception as exc:
        _raise_error(exc)


@router.get("/institution/recalls", response_model=list[RecallCaseRead])
async def institution_recalls(
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RecallCaseRead]:
    service = RecallService(session, actor_user_id=context.user_id)
    try:
        return [
            _case_read(item)
            for item in await service.portal_cases(
                context.tenant_id, workspace_id=context.workspace.id
            )
        ]
    except Exception as exc:
        _raise_error(exc)


@router.post("/institution/recalls/{recipient_id}/acknowledge", response_model=RecallRecipientRead)
async def institution_acknowledge_recall(
    recipient_id: UUID,
    data: RecallAcknowledgeRequest,
    request: Request,
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> RecallRecipientRead:
    service = RecallService(
        session, actor_user_id=context.user_id, request_id=request.state.request_id
    )
    try:
        result = await service.acknowledge(
            context.tenant_id,
            recipient_id,
            data.model_copy(update={"channel": "portal"}),
            portal_user_id=context.user_id,
            expected_workspace_id=context.workspace.id,
        )
        await commit_or_raise(session)
        return _recipient_read(result)
    except Exception as exc:
        _raise_error(exc)
