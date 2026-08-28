from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_equipment_service, require_portal_csrf_token
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.equipment.schemas import (
    EquipmentInquiryCreate,
    EquipmentInquiryRead,
    EquipmentPage,
    EquipmentQuotationRead,
    EquipmentRead,
    EquipmentRequestDetailRead,
    SupportTicketCreate,
    SupportTicketRead,
)
from app.domains.equipment.service import EquipmentService
from app.domains.professional.service import ProfessionalConflict, ProfessionalNotFound

router = APIRouter(prefix="/professional/equipment", tags=["Professional equipment"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, ProfessionalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, ProfessionalConflict):
        status = 403 if str(exc) == "Access denied" else 409
        raise ApplicationError(
            code="forbidden" if status == 403 else "conflict", message=str(exc), status_code=status
        ) from exc
    raise exc


@router.get("", response_model=EquipmentPage)
async def catalog(
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
    category: str | None = Query(None, max_length=64),
) -> EquipmentPage:
    try:
        items, total = await service.list_catalog(search, category, page, page_size)
        return EquipmentPage(
            items=[EquipmentRead.model_validate(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except Exception as exc:
        _raise(exc)


@router.get("/{equipment_id:uuid}", response_model=EquipmentRead)
async def detail(
    equipment_id: UUID, service: Annotated[EquipmentService, Depends(get_equipment_service)]
) -> EquipmentRead:
    try:
        return EquipmentRead.model_validate(await service.get_catalog_item(equipment_id))
    except Exception as exc:
        _raise(exc)


@router.post("/{equipment_id:uuid}/inquiries", response_model=EquipmentInquiryRead, status_code=201)
async def inquiry(
    equipment_id: UUID,
    data: EquipmentInquiryCreate,
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> EquipmentInquiryRead:
    try:
        result = await service.create_inquiry(equipment_id, data)
        await commit_or_raise(service.session)
        return EquipmentInquiryRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/requests", response_model=list[EquipmentInquiryRead])
async def requests(
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> list[EquipmentInquiryRead]:
    try:
        return [
            EquipmentInquiryRead.model_validate(item) for item in await service.list_inquiries()
        ]
    except Exception as exc:
        _raise(exc)


@router.get("/requests/{inquiry_id}", response_model=EquipmentRequestDetailRead)
async def request_detail(
    inquiry_id: UUID, service: Annotated[EquipmentService, Depends(get_equipment_service)]
) -> dict:
    try:
        detail = await service.get_inquiry_detail(inquiry_id)
        inquiry = EquipmentInquiryRead.model_validate(detail["inquiry"]).model_dump()
        return EquipmentRequestDetailRead.model_validate({**inquiry, **detail})
    except Exception as exc:
        _raise(exc)


@router.post(
    "/requests/{inquiry_id}/quotations/{quotation_id}/accept", response_model=EquipmentQuotationRead
)
async def accept_quote(
    inquiry_id: UUID,
    quotation_id: UUID,
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> EquipmentQuotationRead:
    try:
        result = await service.accept_quotation(inquiry_id, quotation_id)
        await commit_or_raise(service.session)
        total = (
            result.equipment_price * result.quantity
            + result.transport_price
            + result.installation_price
            + result.training_price
            + result.maintenance_price
        )
        return EquipmentQuotationRead.model_validate({**result.__dict__, "total": total})
    except Exception as exc:
        _raise(exc)


@router.get("/support", response_model=list[SupportTicketRead])
async def support(
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> list[SupportTicketRead]:
    try:
        return [SupportTicketRead.model_validate(item) for item in await service.list_tickets()]
    except Exception as exc:
        _raise(exc)


@router.post("/support", response_model=SupportTicketRead, status_code=201)
async def create_support_ticket(
    data: SupportTicketCreate,
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> SupportTicketRead:
    try:
        result = await service.create_ticket(data)
        await commit_or_raise(service.session)
        return SupportTicketRead.model_validate(result)
    except Exception as exc:
        _raise(exc)
