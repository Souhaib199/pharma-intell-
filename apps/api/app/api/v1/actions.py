"""Action queue transport.

Two authorization layers, deliberately. The permission says whether you work
actions at all; the scope check says whether you may touch *this* one. The
scope reuses the permission the trigger routes its notification to, so a
comptable cannot reach into a quality action and the order desk cannot reach
into a finance one — without adding a second grid to keep in step with the
first.
"""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_action_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.actions.models import Action
from app.domains.actions.schemas import (
    ActionAssign,
    ActionClose,
    ActionCreate,
    ActionDetail,
    ActionEvidenceCreate,
    ActionEvidenceRead,
    ActionExcuse,
    ActionPage,
    ActionRead,
    ActionReason,
    ActionSummaryRead,
    ActionTransitionRead,
)
from app.domains.actions.service import (
    ActionError,
    ActionLabels,
    ActionNotFound,
    ActionService,
    EvidenceRequired,
    InvalidTransition,
    SelfReviewRefused,
)
from app.domains.actions.triggers import (
    ROLE_NOTIFICATION_PERMISSION,
    ActionTrigger,
    notification_permission_for,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/actions", tags=["Actions"])


def _raise_action_error(exc: Exception) -> ApplicationError:
    if isinstance(exc, ActionNotFound):
        return ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        )
    if isinstance(exc, InvalidTransition):
        return ApplicationError(
            code="invalid_transition", message=str(exc), status_code=HTTPStatus.CONFLICT
        )
    if isinstance(exc, EvidenceRequired):
        return ApplicationError(
            code="evidence_required", message=str(exc), status_code=HTTPStatus.CONFLICT
        )
    if isinstance(exc, SelfReviewRefused):
        return ApplicationError(
            code="self_review_refused", message=str(exc), status_code=HTTPStatus.FORBIDDEN
        )
    if isinstance(exc, ActionError):
        return ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.BAD_REQUEST
        )
    raise exc


def visible_roles_for(actor: CurrentActor) -> tuple[str, ...]:
    """Whose queues this actor may read, derived from the permissions held.

    The owner and the auditor hold every `.read` code, so they get every
    role back without this module listing them.
    """
    return tuple(
        role
        for role, permission in ROLE_NOTIFICATION_PERMISSION.items()
        if permission in actor.permissions
    )


def _scope_or_403(action: Action, actor: CurrentActor) -> None:
    """Is this action any of the actor's business?"""
    try:
        needed = notification_permission_for(ActionTrigger(action.trigger_code))
    except (KeyError, ValueError):  # a trigger retired from the catalogue
        needed = PermissionCode.ACTIONS_REVIEW.value
    if needed not in actor.permissions:
        raise ApplicationError(
            code="forbidden",
            message="This action belongs to another function.",
            status_code=HTTPStatus.FORBIDDEN,
        )


async def _scoped(
    service: ActionService, actor: CurrentActor, action_id: UUID
) -> tuple[UUID, Action]:
    tenant_id = current_tenant_id(actor)
    try:
        action = await service.get(tenant_id, action_id)
    except ActionNotFound as exc:
        raise _raise_action_error(exc) from exc
    _scope_or_403(action, actor)
    return tenant_id, action


def _read(action: Action, now, labels: ActionLabels) -> ActionRead:
    model = ActionRead.model_validate(action)
    model.is_overdue = action.is_overdue_at(now)
    model.assigned_user_name = labels.user(action.assigned_user_id)
    model.source_label = labels.source(action.source_type, action.source_id)
    return model


@router.get("", response_model=ActionPage)
async def list_actions(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_READ))],
    service: Annotated[ActionService, Depends(get_action_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    role: str | None = None,
    mine: bool = False,
    status: str | None = None,
    severity: str | None = None,
    open_only: bool = True,
    overdue_only: bool = False,
) -> ActionPage:
    # Rows the actor has no business seeing are dropped rather than refused:
    # a queue is a list, and a 403 for a list nobody asked to read is noise.
    #
    # The scope goes into the query rather than filtering the page afterwards.
    # Filtering after paging returns a total that does not describe the list
    # it came with — "9 actions" above four rows — and silently shrinks pages
    # the further down you scroll.
    visible_roles = visible_roles_for(actor)
    if role is not None and role not in visible_roles:
        return ActionPage(items=[], page=page, page_size=page_size, total=0, overdue_count=0)

    result = await service.page(
        current_tenant_id(actor),
        page=page,
        page_size=page_size,
        role=role,
        roles=visible_roles,
        assignee_id=actor.user_id if mine else None,
        status=status,
        severity=severity,
        open_only=open_only,
        overdue_only=overdue_only,
    )
    labels = await service.labels(current_tenant_id(actor), result.items)
    return ActionPage(
        items=[_read(item, result.now, labels) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
        overdue_count=result.overdue_count,
    )


@router.post("", response_model=ActionDetail, status_code=HTTPStatus.CREATED)
async def raise_action(
    payload: ActionCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_CREATE))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    tenant_id = current_tenant_id(actor)
    try:
        raised = await service.raise_action(
            tenant_id=tenant_id,
            trigger=payload.trigger,
            dedupe_key=payload.dedupe_key or f"manual:{actor.user_id}:{payload.title}",
            title=payload.title,
            description=payload.description,
            source_type=payload.source_type,
            source_id=payload.source_id,
            assigned_user_id=payload.assigned_user_id,
        )
    except ActionError as exc:
        raise _raise_action_error(exc) from exc
    await commit_or_raise(service.session)
    return await _detail(service, tenant_id, raised.action)


@router.get("/summary", response_model=ActionSummaryRead)
async def actions_summary(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_READ))],
    service: Annotated[ActionService, Depends(get_action_service)],
) -> ActionSummaryRead:
    """Counted over everything in scope, not over the page being shown."""
    result = await service.summary(current_tenant_id(actor), roles=visible_roles_for(actor))
    return ActionSummaryRead(
        open=result.open,
        overdue=result.overdue,
        critical=result.critical,
        awaiting_review=result.awaiting_review,
        closed_this_week=result.closed_this_week,
    )


@router.get("/{action_id}", response_model=ActionDetail)
async def get_action(
    action_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_READ))],
    service: Annotated[ActionService, Depends(get_action_service)],
) -> ActionDetail:
    tenant_id, action = await _scoped(service, actor, action_id)
    return await _detail(service, tenant_id, action)


@router.post("/{action_id}/assign", response_model=ActionDetail)
async def assign_action(
    action_id: UUID,
    payload: ActionAssign,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_REVIEW))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "assign", payload.assigned_user_id)


@router.post("/{action_id}/acknowledge", response_model=ActionDetail)
async def acknowledge_action(
    action_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_WORK))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "acknowledge")


@router.post("/{action_id}/start", response_model=ActionDetail)
async def start_action(
    action_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_WORK))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "start")


@router.post("/{action_id}/evidence", response_model=ActionEvidenceRead)
async def attach_evidence(
    action_id: UUID,
    payload: ActionEvidenceCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_WORK))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionEvidenceRead:
    tenant_id, _action = await _scoped(service, actor, action_id)
    try:
        evidence = await service.attach_evidence(
            tenant_id, action_id, document_id=payload.document_id, note=payload.note
        )
    except ActionError as exc:
        raise _raise_action_error(exc) from exc
    await commit_or_raise(service.session)
    return ActionEvidenceRead.model_validate(evidence)


@router.post("/{action_id}/submit", response_model=ActionDetail)
async def submit_action(
    action_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_WORK))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "submit_for_review")


@router.post("/{action_id}/close", response_model=ActionDetail)
async def close_action(
    action_id: UUID,
    payload: ActionClose,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_REVIEW))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    tenant_id, _action = await _scoped(service, actor, action_id)
    try:
        action = await service.close(
            tenant_id, action_id, reviewer_id=actor.user_id, note=payload.note
        )
    except ActionError as exc:
        raise _raise_action_error(exc) from exc
    await commit_or_raise(service.session)
    return await _detail(service, tenant_id, action)


@router.post("/{action_id}/reject", response_model=ActionDetail)
async def reject_action(
    action_id: UUID,
    payload: ActionReason,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_REVIEW))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "reject", payload.reason)


@router.post("/{action_id}/reopen", response_model=ActionDetail)
async def reopen_action(
    action_id: UUID,
    payload: ActionReason,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_REVIEW))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    return await _verb(service, actor, action_id, "reopen", payload.reason)


@router.post("/{action_id}/excuse", response_model=ActionDetail)
async def excuse_action_delay(
    action_id: UUID,
    payload: ActionExcuse,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ACTIONS_REVIEW))],
    service: Annotated[ActionService, Depends(get_action_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ActionDetail:
    tenant_id, _action = await _scoped(service, actor, action_id)
    try:
        action = await service.excuse_delay(
            tenant_id, action_id, payload.minutes, reason=payload.reason
        )
    except ActionError as exc:
        raise _raise_action_error(exc) from exc
    await commit_or_raise(service.session)
    return await _detail(service, tenant_id, action)


async def _verb(
    service: ActionService,
    actor: CurrentActor,
    action_id: UUID,
    method: str,
    *args,
) -> ActionDetail:
    tenant_id, _action = await _scoped(service, actor, action_id)
    try:
        action = await getattr(service, method)(tenant_id, action_id, *args)
    except ActionError as exc:
        raise _raise_action_error(exc) from exc
    await commit_or_raise(service.session)
    return await _detail(service, tenant_id, action)


async def _detail(service: ActionService, tenant_id: UUID, action: Action) -> ActionDetail:
    now = service.now()
    transitions = await service.history(tenant_id, action.id)
    evidence = await service.evidence(tenant_id, action.id)
    labels = await service.labels(tenant_id, [action], transitions=transitions)

    model = ActionDetail.model_validate(action)
    model.is_overdue = action.is_overdue_at(now)
    model.assigned_user_name = labels.user(action.assigned_user_id)
    model.source_label = labels.source(action.source_type, action.source_id)
    model.transitions = [_transition_read(item, labels) for item in transitions]
    model.evidence = [_evidence_read(item, labels) for item in evidence]
    return model


def _transition_read(item, labels: ActionLabels) -> ActionTransitionRead:
    model = ActionTransitionRead.model_validate(item)
    model.actor_name = labels.user(item.actor_id)
    return model


def _evidence_read(item, labels: ActionLabels) -> ActionEvidenceRead:
    model = ActionEvidenceRead.model_validate(item)
    model.submitted_by_name = labels.user(item.submitted_by)
    return model
