from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_professional_admin_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_admin_error
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.professional.schemas import (
    MedicalPracticeCreate,
    MedicalPracticeRead,
    ProfessionalInvitationCreate,
    ProfessionalInvitationRead,
)
from app.domains.professional.service import ProfessionalAdminService, ProfessionalNotFound
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/professional", tags=["Administration - Professional workspaces"])


@router.get("/workspaces", response_model=list[MedicalPracticeRead])
async def list_workspaces(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PROFESSIONAL_WORKSPACES_MANAGE))
    ],
    service: Annotated[ProfessionalAdminService, Depends(get_professional_admin_service)],
) -> list[MedicalPracticeRead]:
    return [
        MedicalPracticeRead.model_validate(item)
        for item in await service.list_practices(current_tenant_id(actor))
    ]


@router.post("/workspaces", response_model=MedicalPracticeRead, status_code=201)
async def create_workspace(
    data: MedicalPracticeCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PROFESSIONAL_WORKSPACES_MANAGE))
    ],
    service: Annotated[ProfessionalAdminService, Depends(get_professional_admin_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> MedicalPracticeRead:
    try:
        result = await service.create_practice(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return MedicalPracticeRead.model_validate(result)
    except Exception as exc:
        if isinstance(exc, ProfessionalNotFound):
            raise ApplicationError(
                code="not_found", message="Resource not found", status_code=404
            ) from exc
        raise_admin_error(exc)


@router.post(
    "/workspaces/{workspace_id}/invitations",
    response_model=ProfessionalInvitationRead,
    status_code=201,
)
async def create_invitation(
    workspace_id: UUID,
    data: ProfessionalInvitationCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PROFESSIONAL_WORKSPACES_MANAGE))
    ],
    service: Annotated[ProfessionalAdminService, Depends(get_professional_admin_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProfessionalInvitationRead:
    try:
        invitation, raw_token = await service.create_invitation(
            current_tenant_id(actor), workspace_id, data
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        if isinstance(exc, ProfessionalNotFound):
            raise ApplicationError(
                code="not_found", message="Resource not found", status_code=404
            ) from exc
        raise_admin_error(exc)
    result = ProfessionalInvitationRead.model_validate(invitation)
    result.invitation_url = (
        f"{settings.frontend_public_base_url.rstrip('/')}/professional/activate?token={raw_token}"
    )
    return result
