from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.dependencies import (
    get_quality_service,
    get_settings,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.config import Settings
from app.core.errors import ApplicationError
from app.domains.inventory.models import BatchQualityStatus
from app.domains.quality.models import QualityCertificate, QualityInspection
from app.domains.quality.schemas import (
    BatchPlacement,
    CertificateRead,
    InspectionComplete,
    InspectionCreate,
    InspectionRead,
    QualityBatchDetail,
    QualityBatchPage,
    QualityBatchRead,
    QualitySummary,
)
from app.domains.quality.service import (
    QualityBatchDetailRecord,
    QualityBatchRecord,
    QualityConflict,
    QualityNotFound,
    QualityService,
    QualityStorageUnavailable,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.document_storage import DocumentStorageError

router = APIRouter(tags=["Quality"])


def _raise_quality_error(exc: Exception) -> None:
    if isinstance(exc, QualityNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, QualityStorageUnavailable):
        raise ApplicationError(
            code="storage_unavailable",
            message="Production document storage is not configured.",
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        ) from exc
    if isinstance(exc, DocumentStorageError):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    if isinstance(exc, QualityConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise exc


def _batch_read(record: QualityBatchRecord) -> QualityBatchRead:
    return QualityBatchRead(
        id=record.batch.id,
        tenant_id=record.batch.tenant_id,
        product_id=record.batch.product_id,
        product_code=record.product.product_code,
        product_name=record.product.commercial_name,
        batch_number=record.batch.batch_number,
        expiry_date=record.batch.expiry_date,
        quantity=record.quantity,
        quality_status=record.batch.quality_status,
        inspection_status=record.inspection_status,
        inspection_count=record.inspection_count,
        certificate_count=record.certificate_count,
        supplier_name=record.supplier_name,
        created_at=record.batch.created_at,
        updated_at=record.batch.updated_at,
    )


def _inspection_read(inspection: QualityInspection) -> InspectionRead:
    return InspectionRead.model_validate(inspection)


def _certificate_read(certificate: QualityCertificate) -> CertificateRead:
    fields = {
        field: getattr(certificate, field)
        for field in CertificateRead.model_fields
        if field != "has_document"
    }
    return CertificateRead(**fields, has_document=bool(certificate.storage_id))


def _detail_read(detail: QualityBatchDetailRecord) -> QualityBatchDetail:
    return QualityBatchDetail(
        **_batch_read(detail.summary).model_dump(),
        storage_class=detail.summary.product.storage_class,
        inspections=[_inspection_read(item) for item in detail.inspections],
        certificates=[_certificate_read(item) for item in detail.certificates],
        placements=[
            BatchPlacement(
                location_id=placement.location_id,
                location_code=placement.location_code,
                location_name=placement.location_name,
                quantity=placement.quantity,
                available_quantity=placement.available_quantity,
                sellable_after_release=placement.sellable_after_release,
                failures=[failure.value for failure in placement.failures],
            )
            for placement in detail.placements
        ],
        units_sellable_after_release=detail.units_sellable_after_release,
        units_held_after_release=detail.units_held_after_release,
    )


@router.get("/quality/summary", response_model=QualitySummary)
async def quality_summary(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_READ))],
    service: Annotated[QualityService, Depends(get_quality_service)],
) -> QualitySummary:
    try:
        values = await service.summary(current_tenant_id(actor))
    except Exception as exc:
        _raise_quality_error(exc)
    quarantined, under_review, released, rejected, storage_configured = values
    return QualitySummary(
        quarantined=quarantined,
        under_review=under_review,
        released=released,
        rejected=rejected,
        storage_configured=storage_configured,
    )


@router.get("/quality/batches", response_model=QualityBatchPage)
async def quality_batches(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_READ))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    page: int = 1,
    page_size: int = 100,
    quality_status: BatchQualityStatus | None = None,
    search: str | None = None,
) -> QualityBatchPage:
    try:
        result = await service.list_batches(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            quality_status=quality_status,
            search=search,
        )
    except Exception as exc:
        _raise_quality_error(exc)
    return QualityBatchPage(
        items=[_batch_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/quality/batches/{batch_id}", response_model=QualityBatchDetail)
async def quality_batch_detail(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_READ))],
    service: Annotated[QualityService, Depends(get_quality_service)],
) -> QualityBatchDetail:
    try:
        detail = await service.get_batch(current_tenant_id(actor), batch_id)
    except Exception as exc:
        _raise_quality_error(exc)
    return _detail_read(detail)


@router.post("/quality/batches/{batch_id}/review", response_model=QualityBatchDetail)
async def start_quality_review(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_MANAGE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> QualityBatchDetail:
    try:
        detail = await service.start_review(current_tenant_id(actor), batch_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _detail_read(detail)


@router.post(
    "/quality/batches/{batch_id}/inspections", response_model=InspectionRead, status_code=201
)
async def create_quality_inspection(
    batch_id: UUID,
    data: InspectionCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_MANAGE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InspectionRead:
    try:
        inspection = await service.create_inspection(current_tenant_id(actor), batch_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _inspection_read(inspection)


@router.post("/quality/inspections/{inspection_id}/complete", response_model=InspectionRead)
async def complete_quality_inspection(
    inspection_id: UUID,
    data: InspectionComplete,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_MANAGE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InspectionRead:
    try:
        inspection = await service.complete_inspection(
            current_tenant_id(actor), inspection_id, data
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _inspection_read(inspection)


@router.post("/quality/batches/{batch_id}/release", response_model=QualityBatchDetail)
async def release_quality_batch(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RELEASE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> QualityBatchDetail:
    try:
        detail = await service.release_batch(current_tenant_id(actor), batch_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _detail_read(detail)


@router.post("/quality/batches/{batch_id}/reject", response_model=QualityBatchDetail)
async def reject_quality_batch(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RELEASE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> QualityBatchDetail:
    try:
        detail = await service.reject_batch(current_tenant_id(actor), batch_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _detail_read(detail)


@router.post(
    "/quality/batches/{batch_id}/certificates", response_model=CertificateRead, status_code=201
)
async def upload_quality_certificate(
    batch_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_MANAGE))],
    service: Annotated[QualityService, Depends(get_quality_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_csrf_token)],
    certificate_type: Annotated[str, Form(min_length=1, max_length=80)],
    issuing_entity: Annotated[str, Form(min_length=1, max_length=255)],
    issue_date: Annotated[date, Form()],
    document: Annotated[UploadFile, File(...)],
    certificate_number: Annotated[str | None, Form(max_length=120)] = None,
    expiry_date: Annotated[date | None, Form()] = None,
) -> CertificateRead:
    try:
        data = await document.read(settings.document_storage_max_bytes + 1)
        stored = await service.store_document(
            current_tenant_id(actor), document.filename, document.content_type, data
        )
        certificate = await service.create_certificate(
            current_tenant_id(actor),
            batch_id,
            certificate_type=certificate_type.strip(),
            certificate_number=certificate_number.strip() if certificate_number else None,
            issuing_entity=issuing_entity.strip(),
            issue_date=issue_date,
            expiry_date=expiry_date,
            document=stored,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_quality_error(exc)
    return _certificate_read(certificate)


@router.get("/quality/certificates/{certificate_id}/download")
async def download_quality_certificate(
    certificate_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_READ))],
    service: Annotated[QualityService, Depends(get_quality_service)],
) -> Response:
    try:
        certificate = await service.get_certificate(current_tenant_id(actor), certificate_id)
        content = await service.document_content(current_tenant_id(actor), certificate)
    except Exception as exc:
        _raise_quality_error(exc)
    return Response(
        content=content,
        media_type=certificate.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{certificate.original_filename}"',
        },
    )
