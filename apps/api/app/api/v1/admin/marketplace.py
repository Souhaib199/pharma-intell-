from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import get_marketplace_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.marketplace.schemas import (
    MarketplacePharmacySettingsRead,
    MarketplacePharmacySettingsUpdate,
)
from app.domains.marketplace.service import (
    MarketplaceConflict,
    MarketplaceNotFound,
    MarketplaceService,
    MarketplaceValidation,
)
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/marketplace", tags=["Administration - Marketplace"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, MarketplaceNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, MarketplaceConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, (MarketplaceValidation, ValueError)):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


@router.get("/pharmacies", response_model=list[MarketplacePharmacySettingsRead])
async def pharmacies(
    actor: Annotated[CurrentActor, Depends(require_permission("marketplace.read"))],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
) -> list[MarketplacePharmacySettingsRead]:
    return await service.list_internal_pharmacies(current_tenant_id(actor))


@router.patch("/pharmacies/{pharmacy_id}", response_model=MarketplacePharmacySettingsRead)
async def update_pharmacy(
    pharmacy_id: UUID,
    data: MarketplacePharmacySettingsUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission("marketplace.manage"))],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> MarketplacePharmacySettingsRead:
    try:
        result = await service.update_pharmacy_settings(
            current_tenant_id(actor), pharmacy_id, actor.user_id, data
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)
