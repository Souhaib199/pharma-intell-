"""Safe operational status for authorized workspace administrators."""

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session, require_csrf_token, require_permission
from app.api.v1.admin._helpers import current_tenant_id
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.core.redis import get_redis_client
from app.domains.communications.models import CommunicationDelivery, CommunicationStatus
from app.domains.communications.service import CommunicationService, CommunicationValidation
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.document_storage import get_document_storage
from app.services.email import get_email_provider

router = APIRouter(prefix="/system", tags=["Administration - System"])


@router.get("/status")
async def system_status(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    _ = current_tenant_id(actor)
    database = "unavailable"
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2)
        database = "ok"
    except Exception:
        pass
    redis = "not_configured"
    client = get_redis_client(settings)
    if client is not None:
        try:
            await asyncio.wait_for(client.ping(), timeout=1)
            redis = "ok"
        except Exception:
            redis = "unavailable"
    storage = get_document_storage(settings)
    outbox = await CommunicationService(session).statistics(current_tenant_id(actor))
    return {
        "service": settings.app_name,
        "environment": settings.app_env,
        "database": database,
        "redis": redis,
        "email_provider": get_email_provider(settings).name,
        "email_configured": get_email_provider(settings).configured,
        "document_storage": "configured" if storage.configured else "not_configured",
        "build_version": settings.build_version,
        "migration_head": "0031_communications_delivery_operations",
        "communications": outbox,
    }


@router.get("/communications")
async def communications_status(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, object]:
    tenant_id = current_tenant_id(actor)
    service = CommunicationService(session)
    stats = await service.statistics(tenant_id)
    result = await session.scalars(
        select(CommunicationDelivery)
        .where(
            CommunicationDelivery.tenant_id == tenant_id,
            CommunicationDelivery.status.in_(
                [CommunicationStatus.FAILED.value, CommunicationStatus.DEAD_LETTER.value]
            ),
        )
        .order_by(CommunicationDelivery.created_at.desc())
        .limit(20)
    )
    stats["failed_items"] = [
        {
            "id": str(delivery.id),
            "status": delivery.status,
            "template_key": delivery.template_key,
            "attempt_count": delivery.attempt_count,
            "last_error_code": delivery.last_error_code,
            "created_at": delivery.created_at,
        }
        for delivery in result.all()
    ]
    return stats


@router.post("/communications/{delivery_id}/retry", status_code=204)
async def retry_communication(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> None:
    tenant_id = current_tenant_id(actor)
    delivery = await session.scalar(
        select(CommunicationDelivery)
        .where(
            CommunicationDelivery.id == delivery_id,
            CommunicationDelivery.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if delivery is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    try:
        await CommunicationService(session).retry(delivery)
        await session.commit()
    except CommunicationValidation as exc:
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
