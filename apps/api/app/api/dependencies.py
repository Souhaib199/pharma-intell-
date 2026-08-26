"""FastAPI dependency boundaries for authentication and authorization."""

from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends

from app.core.errors import ApplicationError
from app.domains.rbac.schemas import validate_permission_code
from app.services.authorization import CurrentActor


async def get_current_actor() -> CurrentActor:
    """Authentication adapter hook; access is denied until one is configured."""

    raise ApplicationError(
        code="unauthenticated",
        message="Authentication required",
        status_code=HTTPStatus.UNAUTHORIZED,
    )


async def require_authenticated_actor(
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> CurrentActor:
    if actor.tenant_id is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    if not actor.is_active:
        raise ApplicationError(
            code="forbidden",
            message="Access denied",
            status_code=HTTPStatus.FORBIDDEN,
        )

    return actor


def require_permission(
    permission_code: str,
) -> Callable[..., Awaitable[CurrentActor]]:
    normalized_permission_code = validate_permission_code(permission_code)

    async def permission_dependency(
        actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    ) -> CurrentActor:
        if normalized_permission_code not in actor.permissions:
            raise ApplicationError(
                code="forbidden",
                message="Access denied",
                status_code=HTTPStatus.FORBIDDEN,
            )

        return actor

    return permission_dependency
