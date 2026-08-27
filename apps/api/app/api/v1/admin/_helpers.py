"""Shared transport helpers for tenant administrator routes."""

from http import HTTPStatus
from typing import NoReturn
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApplicationError
from app.services.administration import (
    AdministrationConflict,
    AdministrationNotFound,
    AdministrationValidation,
    LastAdministratorProtection,
)
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound


def current_tenant_id(actor: CurrentActor) -> UUID:
    if actor.tenant_id is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )
    return actor.tenant_id


def raise_admin_error(exc: Exception) -> NoReturn:
    if isinstance(exc, AdministrationNotFound):
        raise ApplicationError(
            code="not_found",
            message="Resource not found",
            status_code=HTTPStatus.NOT_FOUND,
        ) from exc
    if isinstance(exc, LastAdministratorProtection):
        raise ApplicationError(
            code="last_administrator_protected",
            message="The tenant must retain an active administrator.",
            status_code=HTTPStatus.CONFLICT,
        ) from exc
    if isinstance(exc, AdministrationValidation):
        raise ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=HTTPStatus.BAD_REQUEST,
        ) from exc
    if isinstance(exc, AdministrationConflict):
        raise ApplicationError(
            code="conflict",
            message=str(exc),
            status_code=HTTPStatus.CONFLICT,
        ) from exc
    raise exc


def raise_deletion_error(exc: Exception) -> NoReturn:
    if isinstance(exc, DeletionNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, DeletionBlocked):
        raise ApplicationError(
            code="delete_blocked", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise exc


async def commit_or_raise(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ApplicationError(
            code="conflict",
            message="Resource conflicts with existing state.",
            status_code=HTTPStatus.CONFLICT,
        ) from exc


def validate_page(page: int, page_size: int) -> None:
    if page < 1 or page_size < 1 or page_size > 100:
        raise ApplicationError(
            code="validation_error",
            message="Invalid pagination parameters",
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
