"""The house's licences and cahiers des charges, and when each runs out."""

from datetime import date
from http import HTTPStatus
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_actor,
    get_settings,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.config import Settings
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
from app.services.document_storage import (
    DocumentStorageError,
    DocumentStorageUnavailable,
    get_document_storage,
)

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
    if isinstance(exc, DocumentStorageUnavailable):
        raise ApplicationError(
            code="storage_unavailable",
            message=str(exc),
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        ) from exc
    if isinstance(exc, DocumentStorageError):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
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


@router.post("/compliance/documents/{document_id}/file", response_model=RegulatoryDocumentRead)
async def attach_regulatory_document_file(
    document_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_csrf_token)],
    document: Annotated[UploadFile, File(...)],
) -> RegulatoryDocumentRead:
    """Attach the scanned paper. PDF, PNG or JPEG, checked by its content."""
    tenant_id = current_tenant_id(actor)
    try:
        # Look the record up before storing anything, so a wrong id leaves
        # no orphan file behind.
        await service.get(tenant_id, document_id)
        data = await document.read(settings.document_storage_max_bytes + 1)
        stored = await get_document_storage(settings).store(
            tenant_id, document.filename, document.content_type, data
        )
        await service.attach_file(tenant_id, document_id, stored)
    except (DocumentConflict, DocumentNotFound, DocumentStorageError) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, document_id)


@router.get("/compliance/documents/{document_id}/file")
async def download_regulatory_document_file(
    document_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    service: Annotated[ComplianceService, Depends(get_compliance_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    tenant_id = current_tenant_id(actor)
    try:
        record = await service.get(tenant_id, document_id)
        if not record.storage_id or not record.content_type:
            raise DocumentNotFound
        content = await get_document_storage(settings).read(
            tenant_id, record.storage_id, record.content_type
        )
    except (DocumentNotFound, DocumentStorageError) as exc:
        _raise(exc)
    return Response(
        content=content,
        media_type=record.content_type,
        headers={"Content-Disposition": f'attachment; filename="{record.original_filename}"'},
    )
