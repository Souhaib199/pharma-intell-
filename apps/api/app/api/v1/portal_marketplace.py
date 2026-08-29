from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_portal_marketplace_service,
    require_portal_capability,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.marketplace.models import MarketplaceDeliveryStatus
from app.domains.marketplace.schemas import (
    MarketOfferCreate,
    MarketplacePharmacySettingsRead,
    MarketplacePharmacySettingsUpdate,
    MarketplaceProductPolicyRead,
    MarketplaceProductPolicyUpdate,
    MarketRequestRead,
    MarketReservationRead,
)
from app.domains.marketplace.service import (
    MarketplaceConflict,
    MarketplaceNotFound,
    MarketplaceService,
    MarketplaceValidation,
)
from app.domains.portal.service import PortalContext

router = APIRouter(prefix="/portal/marketplace", tags=["Pharmacy marketplace"])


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


@router.get("/settings", response_model=MarketplacePharmacySettingsRead)
async def settings(
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.requests.read"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
) -> MarketplacePharmacySettingsRead:
    return await service.pharmacy_settings(
        context.membership.tenant_id, context.membership.pharmacy_id
    )


@router.patch("/settings", response_model=MarketplacePharmacySettingsRead)
async def update_settings(
    data: MarketplacePharmacySettingsUpdate,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.settings.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> MarketplacePharmacySettingsRead:
    try:
        result = await service.update_pharmacy_settings(
            context.membership.tenant_id, context.membership.pharmacy_id, context.user.id, data
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.get("/products", response_model=list[MarketplaceProductPolicyRead])
async def products(
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.requests.read"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
) -> list[MarketplaceProductPolicyRead]:
    return await service.pharmacy_policies(
        context.membership.tenant_id, context.membership.pharmacy_id
    )


@router.put("/products", response_model=MarketplaceProductPolicyRead)
async def update_product(
    data: MarketplaceProductPolicyUpdate,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.settings.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> MarketplaceProductPolicyRead:
    try:
        result = await service.upsert_pharmacy_policy(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.get("/requests", response_model=list[MarketRequestRead])
async def requests(
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.requests.read"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> list[MarketRequestRead]:
    return await service.pharmacy_requests(
        context.membership.tenant_id, context.membership.pharmacy_id, page=page, page_size=page_size
    )


@router.post("/requests/{request_id}/offers", response_model=dict, status_code=201)
async def create_offer(
    request_id: UUID,
    data: MarketOfferCreate,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.requests.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.create_offer(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            context.user.id,
            request_id,
            data,
        )
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.get("/reservations", response_model=list[MarketReservationRead])
async def reservations(
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> list[MarketReservationRead]:
    return await service.pharmacy_reservations(
        context.membership.tenant_id, context.membership.pharmacy_id, page=page, page_size=page_size
    )


@router.post("/reservations/{reservation_id}/confirm", response_model=dict)
async def confirm(
    reservation_id: UUID,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.confirm_reservation(
            context.membership.tenant_id, context.membership.pharmacy_id, reservation_id
        )
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.post("/reservations/{reservation_id}/prescription", response_model=dict)
async def prescription(
    reservation_id: UUID,
    approved: bool,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.verify_prescription(
            context.membership.tenant_id, context.membership.pharmacy_id, reservation_id, approved
        )
        await commit_or_raise(service.session)
        return {
            "id": result.id,
            "prescription_status": result.prescription_status,
            "status": result.status,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/reservations/{reservation_id}/ready", response_model=dict)
async def ready(
    reservation_id: UUID,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.set_reservation_ready(
            context.membership.tenant_id, context.membership.pharmacy_id, reservation_id
        )
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.post("/reservations/{reservation_id}/delivery/{status}", response_model=dict)
async def delivery_status(
    reservation_id: UUID,
    status: MarketplaceDeliveryStatus,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.set_delivery_status(
            context.membership.tenant_id, context.membership.pharmacy_id, reservation_id, status
        )
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.post("/reservations/{reservation_id}/fulfill", response_model=dict)
async def fulfill(
    reservation_id: UUID,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("marketplace.reservations.manage"))
    ],
    service: Annotated[MarketplaceService, Depends(get_portal_marketplace_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.fulfill_reservation(
            context.membership.tenant_id, context.membership.pharmacy_id, reservation_id
        )
        await commit_or_raise(service.session)
        return {
            "id": result.id,
            "status": result.status,
            "sale_movement_id": result.sale_movement_id,
        }
    except Exception as exc:
        _raise(exc)
