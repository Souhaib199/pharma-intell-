from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import get_portal_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.portal.models import PortalMembershipStatus
from app.domains.portal.schemas import (
    PortalAccessRead,
    PortalInvitationCreate,
    PortalInvitationRead,
    PortalPasswordResetRead,
)
from app.domains.portal.service import (
    PortalConflict,
    PortalNotFound,
    PortalService,
    PortalValidation,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/pharmacies", tags=["Pharmacy portal access"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, PortalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, PortalConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, (PortalValidation, ValueError)):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


@router.get("/{pharmacy_id}/portal-access", response_model=PortalAccessRead)
async def get_access(
    pharmacy_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalAccessRead:
    try:
        return await service.access(current_tenant_id(actor), pharmacy_id)
    except Exception as exc:
        _raise(exc)


@router.post(
    "/{pharmacy_id}/portal-access/invitations", response_model=PortalInvitationRead, status_code=201
)
async def create_invitation(
    pharmacy_id: UUID,
    data: PortalInvitationCreate,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PortalInvitationRead:
    try:
        invitation, url = await service.create_invitation(
            current_tenant_id(actor), pharmacy_id, actor.user_id, data
        )
        await commit_or_raise(service.session)
        result = PortalInvitationRead.model_validate(invitation)
        result.invitation_url = url
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/{pharmacy_id}/portal-access/invitations/{invitation_id}/revoke", status_code=204)
async def revoke_invitation(
    pharmacy_id: UUID,
    invitation_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> None:
    try:
        await service.revoke_invitation(
            current_tenant_id(actor), pharmacy_id, invitation_id, actor.user_id
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise(exc)


@router.post(
    "/{pharmacy_id}/portal-access/invitations/{invitation_id}/regenerate",
    response_model=PortalInvitationRead,
    status_code=201,
)
async def regenerate_invitation(
    pharmacy_id: UUID,
    invitation_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PortalInvitationRead:
    try:
        invitation, url = await service.regenerate_invitation(
            current_tenant_id(actor), pharmacy_id, invitation_id, actor.user_id
        )
        await commit_or_raise(service.session)
        result = PortalInvitationRead.model_validate(invitation)
        result.invitation_url = url
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/{pharmacy_id}/portal-access/members/{portal_user_id}/disable", status_code=204)
async def disable_member(
    pharmacy_id: UUID,
    portal_user_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> None:
    try:
        await service.set_member_status(
            current_tenant_id(actor),
            pharmacy_id,
            portal_user_id,
            PortalMembershipStatus.DISABLED,
            actor.user_id,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise(exc)


@router.post("/{pharmacy_id}/portal-access/members/{portal_user_id}/activate", status_code=204)
async def activate_member(
    pharmacy_id: UUID,
    portal_user_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> None:
    try:
        await service.set_member_status(
            current_tenant_id(actor),
            pharmacy_id,
            portal_user_id,
            PortalMembershipStatus.ACTIVE,
            actor.user_id,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise(exc)


@router.post(
    "/{pharmacy_id}/portal-access/members/{portal_user_id}/revoke-sessions", status_code=204
)
async def revoke_member_sessions(
    pharmacy_id: UUID,
    portal_user_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> None:
    try:
        await service.revoke_member_sessions(
            current_tenant_id(actor), pharmacy_id, portal_user_id, actor.user_id
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise(exc)


@router.post(
    "/{pharmacy_id}/portal-access/members/{portal_user_id}/password-reset",
    response_model=PortalPasswordResetRead,
    status_code=201,
)
async def create_member_password_reset(
    pharmacy_id: UUID,
    portal_user_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.PORTAL_ACCESS_MANAGE))
    ],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PortalPasswordResetRead:
    try:
        reset, raw_token = await service.create_password_reset_for_member(
            current_tenant_id(actor), pharmacy_id, portal_user_id, actor.user_id
        )
        await commit_or_raise(service.session)
        return PortalPasswordResetRead(
            id=reset.id,
            expires_at=reset.expires_at,
            reset_url=f"{service.settings.frontend_public_base_url.rstrip('/')}/portal/reset-password?token={raw_token}",
        )
    except Exception as exc:
        _raise(exc)
