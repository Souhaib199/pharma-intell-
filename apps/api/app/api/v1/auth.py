from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.dependencies import (
    get_authentication_service,
    get_current_authentication,
    require_csrf_token,
)
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.auth.schemas import AuthenticatedUserRead, LoginRequest
from app.services.authentication import (
    AuthenticatedContext,
    AuthenticationService,
    generate_csrf_token,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_auth_cookies(response: Response, settings: Settings, raw_session_token: str) -> None:
    cookie_options = {
        "secure": settings.session_cookie_secure,
        "samesite": settings.session_cookie_samesite,
        "path": "/",
        "max_age": settings.session_ttl_seconds,
    }
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        **cookie_options,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=generate_csrf_token(),
        httponly=False,
        **cookie_options,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


@router.post("/login", response_model=AuthenticatedUserRead)
async def login(
    data: LoginRequest,
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUserRead:
    user = await service.authenticate_password(data.email, data.password)
    if user is None:
        raise ApplicationError(
            code="invalid_credentials",
            message="Invalid email or password",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    _, raw_session_token = await service.create_session(user.id)
    await service.session.commit()
    _set_auth_cookies(response, settings, raw_session_token)
    return AuthenticatedUserRead.from_user(user)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict[str, str]:
    await service.revoke_session(request.cookies.get(settings.session_cookie_name))
    await service.session.commit()
    _clear_auth_cookies(response, settings)
    return {"status": "ok"}


@router.get("/me", response_model=AuthenticatedUserRead)
async def me(
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
) -> AuthenticatedUserRead:
    return AuthenticatedUserRead.from_user(context.user)
