from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_customer_segment_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.customer_segments.schemas import (
    EntitlementOverride,
    EntitlementRuleRead,
    EntitlementRuleUpsert,
    FeatureEntitlementPage,
    WorkspaceRead,
)
from app.domains.customer_segments.service import (
    CustomerSegmentConflict,
    CustomerSegmentNotFound,
    CustomerSegmentService,
    CustomerSegmentValidation,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Customer segments"])


def _raise_error(exc: Exception) -> None:
    if isinstance(exc, CustomerSegmentNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, CustomerSegmentConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, CustomerSegmentValidation):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


@router.get("/pharmacies/{pharmacy_id}/workspace", response_model=WorkspaceRead)
async def workspace(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ENTITLEMENTS_READ))],
    service: Annotated[CustomerSegmentService, Depends(get_customer_segment_service)],
) -> WorkspaceRead:
    try:
        result = await service.workspace_read(current_tenant_id(actor), pharmacy_id)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.get("/pharmacies/{pharmacy_id}/features", response_model=FeatureEntitlementPage)
async def features(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ENTITLEMENTS_READ))],
    service: Annotated[CustomerSegmentService, Depends(get_customer_segment_service)],
) -> FeatureEntitlementPage:
    try:
        result = await service.pharmacy_features(current_tenant_id(actor), pharmacy_id)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.put("/pharmacies/{pharmacy_id}/features/rule", response_model=EntitlementRuleRead)
async def update_feature_rule(
    pharmacy_id: UUID,
    data: EntitlementRuleUpsert,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ENTITLEMENTS_MANAGE))],
    service: Annotated[CustomerSegmentService, Depends(get_customer_segment_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> EntitlementRuleRead:
    try:
        result = await service.upsert_rule(current_tenant_id(actor), pharmacy_id, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.post(
    "/pharmacies/{pharmacy_id}/features/{feature_code}/override",
    response_model=FeatureEntitlementPage,
)
async def override_feature(
    pharmacy_id: UUID,
    feature_code: str,
    data: EntitlementOverride,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ENTITLEMENTS_MANAGE))],
    service: Annotated[CustomerSegmentService, Depends(get_customer_segment_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> FeatureEntitlementPage:
    try:
        result = await service.override(current_tenant_id(actor), pharmacy_id, feature_code, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)
