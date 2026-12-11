from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.dependencies import (
    get_authentication_service,
    get_current_authentication,
    get_login_throttle,
    require_csrf_token,
)
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.auth.schemas import (
    AuthenticatedUserRead,
    LoginRequest,
    MfaCode,
    MfaEnrolmentRead,
    MfaStatusRead,
    PasswordChange,
)
from app.services.account import (
    AccountError,
    AccountService,
    MfaCodeRefused,
    MfaRequiredByRole,
    MfaUnavailable,
    WrongPassword,
)
from app.services.authentication import (
    AuthenticatedContext,
    AuthenticationService,
    csrf_token_for_session,
    generate_csrf_token,
)
from app.services.mfa import MfaError
from app.services.throttling import LoginThrottleService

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
    request: Request,
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
) -> AuthenticatedUserRead:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_attempt(data.email, source)
    if not decision.allowed:
        headers = {"Retry-After": str(decision.retry_after)} if decision.retry_after else None
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many login attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
            headers=headers,
        )

    user = await service.authenticate_password(data.email, data.password)
    if user is None:
        raise ApplicationError(
            code="invalid_credentials",
            message="Invalid email or password",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    # Two-step sign-in: the password alone opens nothing. The client is told
    # a code is needed only after the password proved right, and sends both
    # again; no half-signed-in session exists in between.
    if await service.second_factor_enabled(user.id):
        if not data.mfa_code:
            raise ApplicationError(
                code="mfa_required",
                message="Enter the code from your authenticator app.",
                status_code=HTTPStatus.UNAUTHORIZED,
            )
        try:
            await service.verify_second_factor(user.id, data.mfa_code)
        except MfaUnavailable as exc:
            raise _account_error(exc) from exc
        except MfaError as exc:
            raise ApplicationError(
                code="mfa_invalid",
                message="That code is not valid.",
                status_code=HTTPStatus.UNAUTHORIZED,
            ) from exc

    await throttle.record_success(data.email, source)
    _, raw_session_token = await service.create_session(user.id)
    await service.session.commit()
    _set_auth_cookies(response, settings, raw_session_token)
    return AuthenticatedUserRead.from_user(
        user,
        await service.resolve_permissions(user),
        csrf_token=csrf_token_for_session(raw_session_token),
    )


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
    request: Request,
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUserRead:
    raw_session_token = request.cookies.get(settings.session_cookie_name)
    return AuthenticatedUserRead.from_user(
        context.user,
        context.actor.permissions,
        csrf_token=csrf_token_for_session(raw_session_token) if raw_session_token else None,
    )


# ------------------------------------------------------------- own account


def _account_error(exc: Exception) -> ApplicationError:
    if isinstance(exc, WrongPassword):
        return ApplicationError(
            code="wrong_password", message=str(exc), status_code=HTTPStatus.BAD_REQUEST
        )
    if isinstance(exc, MfaUnavailable):
        return ApplicationError(
            code="mfa_unavailable", message=str(exc), status_code=HTTPStatus.SERVICE_UNAVAILABLE
        )
    if isinstance(exc, MfaRequiredByRole):
        return ApplicationError(
            code="mfa_required_by_role", message=str(exc), status_code=HTTPStatus.CONFLICT
        )
    if isinstance(exc, MfaCodeRefused):
        return ApplicationError(
            code="mfa_invalid", message=str(exc), status_code=HTTPStatus.BAD_REQUEST
        )
    if isinstance(exc, ValueError):
        return ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    return ApplicationError(code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT)


def _account(
    request: Request,
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccountService:
    return AccountService(
        service.session,
        settings,
        user_id=context.user.id,
        tenant_id=context.user.tenant_id,
        permissions=context.actor.permissions,
        request_id=request.state.request_id,
    )


@router.post("/password")
async def change_password(
    data: PasswordChange,
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
    account: Annotated[AccountService, Depends(_account)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict[str, int]:
    try:
        closed = await account.change_password(
            data.current_password, data.new_password, keep_session_id=context.session.id
        )
    except (AccountError, ValueError) as exc:
        raise _account_error(exc) from exc
    await account.session.commit()
    return {"other_sessions_closed": closed}


@router.get("/mfa", response_model=MfaStatusRead)
async def mfa_status(
    account: Annotated[AccountService, Depends(_account)],
) -> MfaStatusRead:
    status = await account.mfa_status()
    return MfaStatusRead(
        available=status.available,
        enabled=status.enabled,
        required=status.required,
        recovery_codes_left=status.recovery_codes_left,
    )


@router.post("/mfa/enrolment", response_model=MfaEnrolmentRead)
async def begin_mfa(
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
    account: Annotated[AccountService, Depends(_account)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> MfaEnrolmentRead:
    """The only time the secret and the recovery codes are ever shown."""
    try:
        enrolment = await account.begin_mfa(context.user.email)
    except AccountError as exc:
        raise _account_error(exc) from exc
    await account.session.commit()
    return MfaEnrolmentRead(
        secret=enrolment.secret,
        otpauth_uri=enrolment.otpauth_uri,
        recovery_codes=list(enrolment.recovery_codes),
    )


@router.post("/mfa/confirm")
async def confirm_mfa(
    data: MfaCode,
    account: Annotated[AccountService, Depends(_account)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict[str, str]:
    try:
        await account.confirm_mfa(data.code)
    except AccountError as exc:
        raise _account_error(exc) from exc
    await account.session.commit()
    return {"status": "ok"}


@router.post("/mfa/disable")
async def disable_mfa(
    data: MfaCode,
    account: Annotated[AccountService, Depends(_account)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict[str, str]:
    try:
        await account.disable_mfa(data.code)
    except AccountError as exc:
        raise _account_error(exc) from exc
    await account.session.commit()
    return {"status": "ok"}
