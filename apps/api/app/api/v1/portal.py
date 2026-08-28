from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.api.dependencies import (
    get_current_portal_context,
    get_login_throttle,
    get_portal_auth_service,
    get_portal_service,
    require_portal_capability,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.portal.schemas import (
    PortalActivationRequest,
    PortalCatalogPage,
    PortalDeliveryPage,
    PortalInvoicePage,
    PortalLoginRequest,
    PortalMeRead,
    PortalNotificationPage,
    PortalOrderCreate,
    PortalOrderPage,
)
from app.domains.portal.service import (
    PortalAuthService,
    PortalConflict,
    PortalContext,
    PortalNotFound,
    PortalService,
    PortalValidation,
)
from app.services.authentication import generate_csrf_token, hash_session_token
from app.services.throttling import LoginThrottleService

router = APIRouter(prefix="/portal", tags=["Pharmacy portal"])


def _raise_portal_error(exc: Exception) -> None:
    if isinstance(exc, PortalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, PortalConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, (PortalValidation, ValueError)):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


def _me(context: PortalContext) -> PortalMeRead:
    return PortalMeRead(
        portal_user_id=context.user.id,
        tenant_id=context.membership.tenant_id,
        pharmacy_id=context.membership.pharmacy_id,
        pharmacy_name=context.pharmacy.trade_name or context.pharmacy.legal_name,
        customer_code=context.pharmacy.customer_code,
        pharmacy_status=context.pharmacy.status,
        email=context.user.email,
        role=context.membership.role,
        capabilities=sorted(context.capabilities),
    )


def _set_cookies(response: Response, settings: Settings, token: str) -> None:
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


def _clear_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.portal_session_cookie_name, path="/")
    response.delete_cookie(settings.portal_csrf_cookie_name, path="/")


@router.post("/login", response_model=PortalMeRead)
async def login(
    data: PortalLoginRequest,
    request: Request,
    response: Response,
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
) -> PortalMeRead:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_attempt(data.email, source)
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many login attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    result = await service.authenticate(data.email, data.password)
    if result is None:
        raise ApplicationError(
            code="invalid_credentials",
            message="Invalid email or password",
            status_code=HTTPStatus.UNAUTHORIZED,
        )
    context, raw_token = result
    await throttle.record_success(data.email, source)
    await service.session.commit()
    _set_cookies(response, settings, raw_token)
    return _me(context)


@router.post("/activate", response_model=PortalMeRead)
async def activate(
    data: PortalActivationRequest,
    request: Request,
    response: Response,
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
) -> PortalMeRead:
    source = request.client.host if request.client else "unknown"
    throttle_key = hash_session_token(data.token)
    decision = await throttle.record_attempt(throttle_key, source)
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many activation attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    try:
        context, raw_token = await service.accept_invitation(data.token, data.password)
    except Exception as exc:
        await throttle.record_success(throttle_key, source)
        _raise_portal_error(exc)
    await service.session.commit()
    _set_cookies(response, settings, raw_token)
    return _me(context)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict[str, str]:
    await service.revoke_session(request.cookies.get(settings.portal_session_cookie_name))
    await service.session.commit()
    _clear_cookies(response, settings)
    return {"status": "ok"}


@router.get("/me", response_model=PortalMeRead)
async def me(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
) -> PortalMeRead:
    return _me(context)


@router.get("/catalog", response_model=PortalCatalogPage)
async def catalog(
    context: Annotated[PortalContext, Depends(require_portal_capability("catalog.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
) -> PortalCatalogPage:
    try:
        return await service.catalog(context, page=page, page_size=page_size, search=search)
    except Exception as exc:
        _raise_portal_error(exc)


@router.post("/orders", response_model=dict, status_code=201)
async def create_order(
    data: PortalOrderCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("order.create"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> dict:
    if not idempotency_key:
        raise ApplicationError(
            code="validation_error", message="Idempotency-Key is required.", status_code=422
        )
    try:
        order = await service.create_order(context, data, idempotency_key)
        await commit_or_raise(service.session)
        return await service.get_order(context, order.order.id)
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/orders", response_model=PortalOrderPage)
async def orders(
    context: Annotated[PortalContext, Depends(require_portal_capability("order.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PortalOrderPage:
    try:
        return await service.list_orders(context, page=page, page_size=page_size)
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/orders/{order_id}", response_model=dict)
async def order(
    order_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("order.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> dict:
    try:
        return await service.get_order(context, order_id)
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/deliveries", response_model=PortalDeliveryPage)
async def deliveries(
    context: Annotated[PortalContext, Depends(require_portal_capability("delivery.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PortalDeliveryPage:
    try:
        return await service.deliveries(context, page=page, page_size=page_size)
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/invoices", response_model=PortalInvoicePage)
async def invoices(
    context: Annotated[PortalContext, Depends(require_portal_capability("invoice.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PortalInvoicePage:
    try:
        return await service.invoices(context, page=page, page_size=page_size)
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/notifications", response_model=PortalNotificationPage)
async def notifications(
    context: Annotated[PortalContext, Depends(require_portal_capability("notification.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    unread_only: bool = False,
) -> PortalNotificationPage:
    try:
        return await service.notifications(
            context, page=page, page_size=page_size, unread_only=unread_only
        )
    except Exception as exc:
        _raise_portal_error(exc)


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("notification.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict[str, int]:
    try:
        await service.mark_notification_read(context, notification_id)
        await commit_or_raise(service.session)
        page = await service.notifications(context, page=1, page_size=1)
        return {"unread_count": page.unread_count}
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/account", response_model=PortalMeRead)
async def account(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
) -> PortalMeRead:
    return _me(context)
