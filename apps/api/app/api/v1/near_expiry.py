"""Which short-dated lots will not sell in time, and the settings behind it."""

from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_actor, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import get_db_session
from app.domains.inventory.near_expiry import (
    NearExpiryNotFound,
    NearExpiryService,
    NearExpirySettings,
)
from app.domains.inventory.schemas import (
    NearExpiryItemRead,
    NearExpiryReportRead,
    NearExpirySettingsRead,
    NearExpirySettingsUpdate,
    ProductShelfDaysRead,
    ProductShelfDaysUpdate,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Inventory"])


def get_near_expiry_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> NearExpiryService:
    return NearExpiryService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


def _not_found() -> ApplicationError:
    return ApplicationError(
        code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
    )


def _settings(value: NearExpirySettings) -> NearExpirySettingsRead:
    return NearExpirySettingsRead(
        near_expiry_review_days=value.near_expiry_review_days,
        pharmacy_shelf_days=value.pharmacy_shelf_days,
        demand_lookback_days=value.demand_lookback_days,
        missing=value.missing,
    )


@router.get("/inventory/near-expiry", response_model=NearExpiryReportRead)
async def near_expiry_report(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[NearExpiryService, Depends(get_near_expiry_service)],
) -> NearExpiryReportRead:
    try:
        report = await service.report(current_tenant_id(actor), date.today())
    except NearExpiryNotFound as exc:
        raise _not_found() from exc
    return NearExpiryReportRead(
        evaluated_on=report.evaluated_on,
        configured=report.configured,
        settings=_settings(report.settings),
        currency_code=report.currency_code,
        items=[NearExpiryItemRead.model_validate(item) for item in report.items],
    )


@router.get("/inventory/near-expiry/settings", response_model=NearExpirySettingsRead)
async def near_expiry_settings(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[NearExpiryService, Depends(get_near_expiry_service)],
) -> NearExpirySettingsRead:
    try:
        return _settings(await service.settings(current_tenant_id(actor)))
    except NearExpiryNotFound as exc:
        raise _not_found() from exc


@router.patch("/inventory/near-expiry/settings", response_model=NearExpirySettingsRead)
async def update_near_expiry_settings(
    data: NearExpirySettingsUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[NearExpiryService, Depends(get_near_expiry_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> NearExpirySettingsRead:
    try:
        result = await service.update_settings(
            current_tenant_id(actor), data.model_dump(include=data.model_fields_set)
        )
    except NearExpiryNotFound as exc:
        raise _not_found() from exc
    await commit_or_raise(service.session)
    return _settings(result)


@router.put(
    "/inventory/near-expiry/products/{product_id}/shelf-days",
    response_model=ProductShelfDaysRead,
)
async def set_product_shelf_days(
    product_id: UUID,
    data: ProductShelfDaysUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[NearExpiryService, Depends(get_near_expiry_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProductShelfDaysRead:
    try:
        value = await service.set_product_shelf_days(
            current_tenant_id(actor), product_id, data.pharmacy_shelf_days
        )
    except NearExpiryNotFound as exc:
        raise _not_found() from exc
    await commit_or_raise(service.session)
    return ProductShelfDaysRead(product_id=product_id, pharmacy_shelf_days=value)
