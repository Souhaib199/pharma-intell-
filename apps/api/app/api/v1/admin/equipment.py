from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.audit.actions import AuditActionCode
from app.domains.equipment.models import (
    EquipmentAsset,
    EquipmentCatalogItem,
    EquipmentInquiry,
    EquipmentMilestone,
    EquipmentMilestoneStatus,
    EquipmentQuotation,
)
from app.domains.equipment.schemas import (
    EquipmentAssetCreate,
    EquipmentAssetRead,
    EquipmentCreate,
    EquipmentMilestoneCreate,
    EquipmentMilestoneRead,
    EquipmentQuotationCreate,
    EquipmentQuotationRead,
    EquipmentRead,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.audit import AuditService
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/equipment", tags=["Administration - Equipment"])


@router.get("", response_model=list[EquipmentRead])
async def list_equipment(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[EquipmentRead]:
    rows = await session.scalars(
        select(EquipmentCatalogItem)
        .where(EquipmentCatalogItem.tenant_id == current_tenant_id(actor))
        .order_by(EquipmentCatalogItem.name)
    )
    return [EquipmentRead.model_validate(item) for item in rows.all()]


@router.post("", response_model=EquipmentRead, status_code=201)
async def create_equipment(
    data: EquipmentCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EquipmentRead:
    item = EquipmentCatalogItem(tenant_id=current_tenant_id(actor), **data.model_dump())
    session.add(item)
    await session.flush()
    await commit_or_raise(session)
    return EquipmentRead.model_validate(item)


@router.post(
    "/inquiries/{inquiry_id}/quotation", response_model=EquipmentQuotationRead, status_code=201
)
async def create_quotation(
    inquiry_id: UUID,
    data: EquipmentQuotationCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EquipmentQuotationRead:
    tenant_id = current_tenant_id(actor)
    inquiry = await session.scalar(
        select(EquipmentInquiry).where(
            EquipmentInquiry.tenant_id == tenant_id, EquipmentInquiry.id == inquiry_id
        )
    )
    if inquiry is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    quote = EquipmentQuotation(tenant_id=tenant_id, inquiry_id=inquiry.id, **data.model_dump())
    inquiry.status = "quoted"
    session.add(quote)
    await session.flush()
    await AuditService(session).record_event(
        tenant_id=tenant_id,
        actor_user_id=actor.user_id,
        action_code=AuditActionCode.EQUIPMENT_QUOTATION_CREATED,
        target_type="equipment_record",
        target_id=quote.id,
        request_id="admin-equipment",
    )
    await commit_or_raise(session)
    total = (
        quote.equipment_price * quote.quantity
        + quote.transport_price
        + quote.installation_price
        + quote.training_price
        + quote.maintenance_price
    )
    return EquipmentQuotationRead.model_validate({**quote.__dict__, "total": total})


@router.post(
    "/inquiries/{inquiry_id}/milestones",
    response_model=EquipmentMilestoneRead,
    status_code=201,
)
async def create_milestone(
    inquiry_id: UUID,
    data: EquipmentMilestoneCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EquipmentMilestoneRead:
    tenant_id = current_tenant_id(actor)
    inquiry = await session.scalar(
        select(EquipmentInquiry).where(
            EquipmentInquiry.tenant_id == tenant_id, EquipmentInquiry.id == inquiry_id
        )
    )
    if inquiry is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    milestone = EquipmentMilestone(
        tenant_id=tenant_id,
        inquiry_id=inquiry.id,
        **data.model_dump(),
    )
    if inquiry.status == "accepted":
        inquiry.status = "fulfillment_planning"
    session.add(milestone)
    await session.flush()
    await commit_or_raise(session)
    return EquipmentMilestoneRead.model_validate(milestone)


@router.post(
    "/milestones/{milestone_id}/complete",
    response_model=EquipmentMilestoneRead,
)
async def complete_milestone(
    milestone_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EquipmentMilestoneRead:
    tenant_id = current_tenant_id(actor)
    milestone = await session.scalar(
        select(EquipmentMilestone).where(
            EquipmentMilestone.tenant_id == tenant_id,
            EquipmentMilestone.id == milestone_id,
        )
    )
    if milestone is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    inquiry = await session.scalar(
        select(EquipmentInquiry).where(
            EquipmentInquiry.tenant_id == tenant_id,
            EquipmentInquiry.id == milestone.inquiry_id,
        )
    )
    if inquiry is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    milestone.status = EquipmentMilestoneStatus.COMPLETED.value
    milestone.completed_date = date.today()
    status_by_type = {
        "delivery": "delivered",
        "installation": "installed",
        "commissioning": "commissioned",
    }
    inquiry.status = status_by_type.get(milestone.milestone_type, inquiry.status)
    await commit_or_raise(session)
    return EquipmentMilestoneRead.model_validate(milestone)


@router.post(
    "/assets",
    response_model=EquipmentAssetRead,
    status_code=201,
)
async def create_asset(
    data: EquipmentAssetCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.EQUIPMENT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EquipmentAssetRead:
    tenant_id = current_tenant_id(actor)
    inquiry = await session.scalar(
        select(EquipmentInquiry).where(
            EquipmentInquiry.tenant_id == tenant_id,
            EquipmentInquiry.id == data.inquiry_id,
        )
    )
    if inquiry is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    if inquiry.status != "commissioned":
        raise ApplicationError(
            code="conflict",
            message="An equipment asset requires a commissioned request.",
            status_code=409,
        )
    asset = EquipmentAsset(
        tenant_id=tenant_id,
        workspace_id=inquiry.workspace_id,
        equipment_id=inquiry.equipment_id,
        inquiry_id=inquiry.id,
        **data.model_dump(exclude={"inquiry_id"}),
    )
    session.add(asset)
    await session.flush()
    await AuditService(session).record_event(
        tenant_id=tenant_id,
        actor_user_id=actor.user_id,
        action_code=AuditActionCode.EQUIPMENT_ASSET_CREATED,
        target_type="equipment_record",
        target_id=asset.id,
        request_id="admin-equipment",
    )
    await commit_or_raise(session)
    return EquipmentAssetRead.model_validate(asset)
