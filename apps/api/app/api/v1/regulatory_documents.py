"""The house's licences and cahiers des charges, and when each runs out."""

from datetime import date
from http import HTTPStatus
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_actor, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import get_db_session
from app.domains.compliance.models import RegulatoryDocumentStatus
from app.domains.compliance.schemas import (
    RegulatoryDocumentCreate,
    RegulatoryDocumentRead,
    RegulatoryDocumentUpdate,
    RegulatoryDocumentWithdraw,
)
from app.domains.compliance.service import (
    ComplianceService,
    DocumentConflict,
    DocumentNotFound,
    list_documents,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Compliance"])


def get_compliance_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ComplianceService:
    return ComplianceService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


def _raise(exc: Exception) -> NoReturn:
    if isinstance(exc, DocumentConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise ApplicationError(
        code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
    ) from exc


async def _read(service: ComplianceService, tenant_id: UUID, document_id: UUID):
    rows = await list_documents(service.session, tenant_id, date.today(), document_id=document_id)
    return RegulatoryDocumentRead.model_validate(rows[0])


@router.get("/compliance/documents", response_model=list[RegulatoryDocumentRead])
async def list_regulatory_documents(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    status: RegulatoryDocumentStatus | None = None,
) -> list[RegulatoryDocumentRead]:
    rows = await list_documents(
        service.session,
        current_tenant_id(actor),
        date.today(),
        status=status.value if status else None,
    )
    return [RegulatoryDocumentRead.model_validate(row) for row in rows]


@router.post("/compliance/documents", response_model=RegulatoryDocumentRead, status_code=201)
async def record_regulatory_document(
    data: RegulatoryDocumentCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RegulatoryDocumentRead:
    tenant_id = current_tenant_id(actor)
    try:
        document = await service.record(tenant_id, data)
    except (DocumentConflict, DocumentNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, document.id)


@router.put("/compliance/documents/{document_id}", response_model=RegulatoryDocumentRead)
async def correct_regulatory_document(
    document_id: UUID,
    data: RegulatoryDocumentUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RegulatoryDocumentRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.update(tenant_id, document_id, data)
    except (DocumentConflict, DocumentNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, document_id)


@router.post("/compliance/documents/{document_id}/withdraw", response_model=RegulatoryDocumentRead)
async def withdraw_regulatory_document(
    document_id: UUID,
    data: RegulatoryDocumentWithdraw,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> RegulatoryDocumentRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.withdraw(tenant_id, document_id, data.reason)
    except (DocumentConflict, DocumentNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, document_id)
