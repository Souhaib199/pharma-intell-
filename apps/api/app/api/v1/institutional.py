from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import (
    get_current_institutional_context,
    get_institutional_auth_service,
    get_institutional_service,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.institutional.schemas import (
    CareAssignmentCreate,
    DepartmentCreate,
    DepartmentMemberCreate,
    DepartmentRead,
    EpisodeCreate,
    EpisodeRead,
    InstitutionalAssetRead,
    InstitutionalLoginRequest,
    InstitutionalMeRead,
    InstitutionalPatientRead,
    InstitutionalWorkspaceRead,
    InventoryItemCreate,
    InventoryItemRead,
    InventoryLocationCreate,
    InventoryLocationRead,
    InventoryMovementRead,
    InventoryOutputCreate,
    InventoryReceiptCreate,
    InventoryTransferCreate,
    ProcurementDecision,
    ProcurementRead,
    ProcurementRequestCreate,
    ReferralCreate,
    ReferralRead,
)
from app.domains.institutional.service import (
    InstitutionalAuthService,
    InstitutionalConflict,
    InstitutionalNotFound,
    InstitutionalService,
)
from app.services.authentication import generate_csrf_token

router = APIRouter(prefix="/institution", tags=["Institutional workspace"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, InstitutionalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, InstitutionalConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    raise exc


def _cookies(response: Response, settings: Settings, token: str) -> None:
    options = {
        "secure": settings.session_cookie_secure,
        "samesite": settings.session_cookie_samesite,
        "path": "/",
        "max_age": settings.portal_session_ttl_seconds,
    }
    response.set_cookie(settings.portal_session_cookie_name, token, httponly=True, **options)
    response.set_cookie(
        settings.portal_csrf_cookie_name, generate_csrf_token(), httponly=False, **options
    )


def _me(context: InstitutionalContext) -> InstitutionalMeRead:
    return InstitutionalMeRead(
        portal_user_id=context.user_id,
        email=context.email,
        workspace=InstitutionalWorkspaceRead(
            id=context.workspace.id,
            workspace_type=context.workspace.workspace_type,
            display_name=context.workspace.display_name,
            role=context.membership.role,
            capabilities=sorted(context.capabilities),
        ),
    )


@router.post("/login", response_model=InstitutionalMeRead)
async def login(
    data: InstitutionalLoginRequest,
    response: Response,
    service: Annotated[InstitutionalAuthService, Depends(get_institutional_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstitutionalMeRead:
    result = await service.authenticate(data.email, data.password)
    if result is None:
        raise ApplicationError(
            code="invalid_credentials", message="Invalid email or password", status_code=401
        )
    context, token = result
    await service.session.commit()
    _cookies(response, settings, token)
    return _me(context)


@router.get("/me", response_model=InstitutionalMeRead)
async def me(
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
) -> InstitutionalMeRead:
    return _me(context)


@router.get("/workspaces", response_model=list[InstitutionalWorkspaceRead])
async def workspaces(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InstitutionalWorkspaceRead]:
    return [
        InstitutionalWorkspaceRead.model_validate(item) for item in await service.list_workspaces()
    ]


@router.get("/dashboard")
async def dashboard(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> dict:
    return await service.dashboard()


@router.get("/assets", response_model=list[InstitutionalAssetRead])
async def assets(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InstitutionalAssetRead]:
    return [InstitutionalAssetRead.model_validate(item) for item in await service.assets()]


@router.post("/assets/{asset_id}/maintenance", response_model=InstitutionalAssetRead)
async def complete_maintenance(
    asset_id: UUID,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InstitutionalAssetRead:
    try:
        result = await service.complete_maintenance(asset_id)
        await commit_or_raise(service.session)
        return InstitutionalAssetRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/departments", response_model=list[DepartmentRead])
async def departments(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[DepartmentRead]:
    return [DepartmentRead.model_validate(item) for item in await service.departments()]


@router.post("/departments", response_model=DepartmentRead, status_code=201)
async def create_department(
    data: DepartmentCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> DepartmentRead:
    try:
        result = await service.create_department(data)
        await commit_or_raise(service.session)
        return DepartmentRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post("/departments/{department_id}/members", status_code=201)
async def add_department_member(
    department_id: UUID,
    data: DepartmentMemberCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.add_department_member(department_id, data)
        await commit_or_raise(service.session)
        return {
            "id": row.id,
            "department_id": row.department_id,
            "portal_user_id": row.portal_user_id,
        }
    except Exception as exc:
        _raise(exc)


@router.get("/patients", response_model=list[InstitutionalPatientRead])
async def patients(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InstitutionalPatientRead]:
    return [InstitutionalPatientRead.model_validate(item) for item in await service.patients()]


@router.post("/care-assignments", status_code=201)
async def assign_patient(
    data: CareAssignmentCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        row = await service.assign_patient(data)
        await commit_or_raise(service.session)
        return {
            "id": row.id,
            "patient_id": row.patient_id,
            "department_id": row.department_id,
            "portal_user_id": row.portal_user_id,
        }
    except Exception as exc:
        _raise(exc)


@router.post("/episodes", response_model=EpisodeRead, status_code=201)
async def create_episode(
    data: EpisodeCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> EpisodeRead:
    try:
        result = await service.create_episode(data)
        await commit_or_raise(service.session)
        return EpisodeRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post("/episodes/{episode_id}/close", response_model=EpisodeRead)
async def close_episode(
    episode_id: UUID,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> EpisodeRead:
    try:
        result = await service.close_episode(episode_id)
        await commit_or_raise(service.session)
        return EpisodeRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/referrals", response_model=list[ReferralRead])
async def referrals(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[ReferralRead]:
    return [ReferralRead.model_validate(item) for item in await service.referrals()]


@router.post("/referrals", response_model=ReferralRead, status_code=201)
async def create_referral(
    data: ReferralCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ReferralRead:
    try:
        result = await service.create_referral(data)
        await commit_or_raise(service.session)
        return ReferralRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/inventory/items", response_model=list[InventoryItemRead])
async def inventory_items(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InventoryItemRead]:
    return [InventoryItemRead.model_validate(item) for item in await service.inventory_items()]


@router.post("/inventory/items", response_model=InventoryItemRead, status_code=201)
async def create_inventory_item(
    data: InventoryItemCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InventoryItemRead:
    result = await service.create_inventory_item(data)
    await commit_or_raise(service.session)
    return InventoryItemRead.model_validate(result)


@router.get("/inventory/locations", response_model=list[InventoryLocationRead])
async def inventory_locations(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InventoryLocationRead]:
    return [
        InventoryLocationRead.model_validate(item) for item in await service.inventory_locations()
    ]


@router.post("/inventory/locations", response_model=InventoryLocationRead, status_code=201)
async def create_inventory_location(
    data: InventoryLocationCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InventoryLocationRead:
    result = await service.create_inventory_location(data)
    await commit_or_raise(service.session)
    return InventoryLocationRead.model_validate(result)


@router.post("/inventory/receive", response_model=InventoryMovementRead, status_code=201)
async def receive_inventory(
    data: InventoryReceiptCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InventoryMovementRead:
    result = await service.receive_inventory(data)
    await commit_or_raise(service.session)
    return InventoryMovementRead.model_validate(result)


@router.post("/inventory/transfer", response_model=InventoryMovementRead, status_code=201)
async def transfer_inventory(
    data: InventoryTransferCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InventoryMovementRead:
    try:
        result = await service.transfer_inventory(data)
        await commit_or_raise(service.session)
        return InventoryMovementRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post("/inventory/output", response_model=InventoryMovementRead, status_code=201)
async def consume_inventory(
    data: InventoryOutputCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> InventoryMovementRead:
    try:
        result = await service.consume_inventory(data)
        await commit_or_raise(service.session)
        return InventoryMovementRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/inventory/movements", response_model=list[InventoryMovementRead])
async def movements(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[InventoryMovementRead]:
    return [InventoryMovementRead.model_validate(item) for item in await service.movements()]


@router.get("/procurement", response_model=list[ProcurementRead])
async def procurement(
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
) -> list[ProcurementRead]:
    return [ProcurementRead.model_validate(item) for item in await service.procurement()]


@router.post("/procurement", response_model=ProcurementRead, status_code=201)
async def create_procurement(
    data: ProcurementRequestCreate,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ProcurementRead:
    result = await service.create_procurement(data)
    await commit_or_raise(service.session)
    return ProcurementRead.model_validate(result)


@router.post("/procurement/{request_id}/submit", response_model=ProcurementRead)
async def submit_procurement(
    request_id: UUID,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ProcurementRead:
    result = await service.submit_procurement(request_id)
    await commit_or_raise(service.session)
    return ProcurementRead.model_validate(result)


@router.post("/procurement/{request_id}/decision", response_model=ProcurementRead)
async def decide_procurement(
    request_id: UUID,
    data: ProcurementDecision,
    service: Annotated[InstitutionalService, Depends(get_institutional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ProcurementRead:
    try:
        result = await service.decide_procurement(request_id, data.status, data.notes)
        await commit_or_raise(service.session)
        return ProcurementRead.model_validate(result)
    except Exception as exc:
        _raise(exc)
