from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_portal_context,
    get_db_session,
    get_pharmacy_inventory_service,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.customer_segments.schemas import FeatureEntitlementPage
from app.domains.customer_segments.service import CustomerSegmentConflict, CustomerSegmentService
from app.domains.pharmacy_inventory.schemas import (
    PharmacyBatchRead,
    PharmacyDeliveryImportRead,
    PharmacyInventorySettingsRead,
    PharmacyInventorySettingsUpdate,
    PharmacyInventorySummary,
    PharmacyMovementPage,
    PharmacyMovementRead,
    PharmacyProductCreate,
    PharmacyProductDetail,
    PharmacyProductRead,
    PharmacyReorderPolicyRead,
    PharmacyReorderPolicyUpsert,
    PharmacyStockAdjustmentCreate,
    PharmacyStockInputCreate,
    PharmacyStockOutputCreate,
)
from app.domains.pharmacy_inventory.service import (
    DeliveryImportResult,
    PharmacyInventoryConflict,
    PharmacyInventoryNotFound,
    PharmacyInventoryService,
    PharmacyInventoryValidation,
)
from app.domains.portal.service import PortalContext

router = APIRouter(prefix="/portal/manage", tags=["Pharmacy management"])


def _error(exc: Exception) -> None:
    if isinstance(exc, PharmacyInventoryNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, PharmacyInventoryConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, (PharmacyInventoryValidation, ValueError)):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    if isinstance(exc, CustomerSegmentConflict):
        raise ApplicationError(
            code="feature_locked",
            message="Pharmacy Management is not enabled for this account.",
            status_code=HTTPStatus.FORBIDDEN,
        ) from exc
    raise exc


async def _require(
    context: PortalContext, service: PharmacyInventoryService, feature: str, capability: str
) -> None:
    if capability not in context.capabilities:
        raise ApplicationError(
            code="forbidden", message="Access denied", status_code=HTTPStatus.FORBIDDEN
        )
    try:
        await CustomerSegmentService(
            service.session, actor_user_id=context.user.id
        ).require_pharmacy_feature(
            context.membership.tenant_id, context.membership.pharmacy_id, feature
        )
    except CustomerSegmentConflict as exc:
        raise ApplicationError(
            code="feature_locked",
            message="Pharmacy Management is not enabled for this account.",
            status_code=HTTPStatus.FORBIDDEN,
        ) from exc


@router.get("/access", response_model=FeatureEntitlementPage)
async def management_access(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> FeatureEntitlementPage:
    return await CustomerSegmentService(session, actor_user_id=context.user.id).pharmacy_features(
        context.membership.tenant_id, context.membership.pharmacy_id
    )


@router.get("/summary", response_model=PharmacyInventorySummary)
async def summary(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
) -> PharmacyInventorySummary:
    await _require(context, service, "pharmacy.management", "inventory.read")
    try:
        return await service.summary(context.membership.tenant_id, context.membership.pharmacy_id)
    except Exception as exc:
        _error(exc)


@router.get("/products", response_model=list[PharmacyProductRead])
async def products(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    search: str | None = Query(default=None, max_length=120),
) -> list[PharmacyProductRead]:
    await _require(context, service, "pharmacy.management", "inventory.read")
    try:
        return [
            PharmacyProductRead.model_validate(item)
            for item in await service.list_products(
                context.membership.tenant_id, context.membership.pharmacy_id, search
            )
        ]
    except Exception as exc:
        _error(exc)


@router.post("/products", response_model=PharmacyProductRead, status_code=201)
async def create_product(
    data: PharmacyProductCreate,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PharmacyProductRead:
    await _require(context, service, "pharmacy.inventory", "inventory.manage")
    try:
        product = await service.create_product(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return PharmacyProductRead.model_validate(
            await service.get_product(
                context.membership.tenant_id, context.membership.pharmacy_id, product.id
            )
        )
    except Exception as exc:
        _error(exc)


@router.get("/products/{product_id}", response_model=PharmacyProductDetail)
async def product_detail(
    product_id: UUID,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
) -> PharmacyProductDetail:
    await _require(context, service, "pharmacy.management", "inventory.read")
    try:
        return PharmacyProductDetail.model_validate(
            await service.get_product(
                context.membership.tenant_id, context.membership.pharmacy_id, product_id
            )
        )
    except Exception as exc:
        _error(exc)


@router.post("/stock-input", response_model=dict)
async def stock_input(
    data: PharmacyStockInputCreate,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    await _require(context, service, "pharmacy.inventory", "inventory.manage")
    try:
        receipt_id, duplicate = await service.receive_stock(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return {"receipt_id": receipt_id, "duplicate": duplicate}
    except Exception as exc:
        _error(exc)


@router.post("/stock-output", response_model=dict)
async def stock_output(
    data: PharmacyStockOutputCreate,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    await _require(context, service, "pharmacy.inventory", "inventory.manage")
    try:
        movements = await service.output_stock(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return {"movement_ids": movements}
    except Exception as exc:
        _error(exc)


@router.post("/adjustments", response_model=dict)
async def adjustment(
    data: PharmacyStockAdjustmentCreate,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    await _require(context, service, "pharmacy.inventory", "inventory.adjust")
    try:
        movements = await service.adjust_stock(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return {"movement_ids": movements}
    except Exception as exc:
        _error(exc)


@router.post("/deliveries/{delivery_id}/import", response_model=PharmacyDeliveryImportRead)
async def import_delivery(
    delivery_id: UUID,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PharmacyDeliveryImportRead:
    await _require(context, service, "pharmacy.inventory", "inventory.manage")
    try:
        result: DeliveryImportResult = await service.import_delivery(
            context.membership.tenant_id, context.membership.pharmacy_id, delivery_id
        )
        await commit_or_raise(service.session)
        return PharmacyDeliveryImportRead.model_validate(result, from_attributes=True)
    except Exception as exc:
        _error(exc)


@router.get("/expiry", response_model=list[PharmacyBatchRead])
async def expiry(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    include_expired: bool = True,
) -> list[PharmacyBatchRead]:
    await _require(context, service, "pharmacy.management", "inventory.read")
    try:
        return [
            PharmacyBatchRead.model_validate(item)
            for item in await service.list_expiry(
                context.membership.tenant_id, context.membership.pharmacy_id, include_expired
            )
        ]
    except Exception as exc:
        _error(exc)


@router.get("/movements", response_model=PharmacyMovementPage)
async def movements(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    product_id: UUID | None = None,
) -> PharmacyMovementPage:
    await _require(context, service, "pharmacy.management", "inventory.read")
    try:
        items = [
            PharmacyMovementRead.model_validate(item)
            for item in await service.list_movements(
                context.membership.tenant_id, context.membership.pharmacy_id, product_id
            )
        ]
        return PharmacyMovementPage(items=items, page=1, page_size=len(items), total=len(items))
    except Exception as exc:
        _error(exc)


@router.get("/reorder", response_model=list[PharmacyReorderPolicyRead])
async def reorder(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
) -> list[PharmacyReorderPolicyRead]:
    await _require(context, service, "pharmacy.reorder", "reorder.read")
    try:
        return [
            PharmacyReorderPolicyRead.model_validate(item)
            for item in await service.list_reorder(
                context.membership.tenant_id, context.membership.pharmacy_id
            )
        ]
    except Exception as exc:
        _error(exc)


@router.put("/reorder", response_model=PharmacyReorderPolicyRead)
async def reorder_policy(
    data: PharmacyReorderPolicyUpsert,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PharmacyReorderPolicyRead:
    await _require(context, service, "pharmacy.reorder", "reorder.manage")
    try:
        policy = await service.upsert_policy(
            context.membership.tenant_id, context.membership.pharmacy_id, data
        )
        await commit_or_raise(service.session)
        return PharmacyReorderPolicyRead.model_validate({"id": policy.id, **data.model_dump()})
    except Exception as exc:
        _error(exc)


@router.get("/settings", response_model=PharmacyInventorySettingsRead)
async def settings(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
) -> PharmacyInventorySettingsRead:
    await _require(context, service, "pharmacy.management", "inventory.read")
    return PharmacyInventorySettingsRead.model_validate(
        await service.get_settings(context.membership.tenant_id, context.membership.pharmacy_id)
    )


@router.patch("/settings", response_model=PharmacyInventorySettingsRead)
async def update_settings(
    data: PharmacyInventorySettingsUpdate,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PharmacyInventoryService, Depends(get_pharmacy_inventory_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PharmacyInventorySettingsRead:
    await _require(context, service, "pharmacy.inventory", "settings.manage")
    settings_record = await service.update_settings(
        context.membership.tenant_id, context.membership.pharmacy_id, data
    )
    await commit_or_raise(service.session)
    return PharmacyInventorySettingsRead.model_validate(settings_record)
