"""Safe operational status for authorized workspace administrators."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session, require_permission
from app.api.v1.admin._helpers import current_tenant_id
from app.core.config import Settings, get_settings
from app.core.redis import get_redis_client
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
    return {
        "service": settings.app_name,
        "environment": settings.app_env,
        "database": database,
        "redis": redis,
        "email_provider": get_email_provider(settings).name,
        "email_configured": get_email_provider(settings).configured,
        "document_storage": "configured" if storage.configured else "not_configured",
        "migration_head": "0030_operations_communications_hardening",
    }
