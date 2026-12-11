from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.db.session import get_db_session
from app.domains.customer_segments.schemas import FeatureEntitlementPage
from app.domains.customer_segments.service import CustomerSegmentService
from app.domains.portal.schemas import (
    PortalActivationRequest,
    PortalCatalogPage,
    PortalDeliveryPage,
    PortalDeliveryRead,
    PortalDepotContact,
    PortalFinanceSummary,
    PortalInvitationPreview,
    PortalInvoicePage,
    PortalInvoiceRead,
    PortalLoginRequest,
    PortalMeRead,
    PortalNotificationPage,
    PortalOrderCreate,
    PortalOrderPage,
    PortalPasswordChangeRequest,
    PortalPasswordResetConfirm,
    PortalPasswordResetRequest,
    PortalReorderPage,
)
from app.domains.portal.service import (
    PortalAuthService,
    PortalConflict,
    PortalContext,
    PortalNotFound,
    PortalService,
    PortalValidation,
)
from app.domains.returns.schemas import ReturnCreate, ReturnPage, ReturnRead
from app.domains.returns.service import (
    ReturnsConflict,
    ReturnsNotFound,
    ReturnsService,
    ReturnsValidation,
)
from app.domains.tenants.models import TenantStatus
from app.domains.tenants.service import TenantService
from app.services.authentication import (
    csrf_token_for_session,
    generate_csrf_token,
    hash_session_token,
)
from app.services.throttling import LoginThrottleService

router = APIRouter(prefix="/portal", tags=["Pharmacy portal"])


def _raise_portal_error(exc: Exception) -> None:
    if isinstance(exc, PortalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, PortalConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, ReturnsNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, ReturnsConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, ReturnsValidation):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    if isinstance(exc, (PortalValidation, ValueError)):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


def _me(context: PortalContext, raw_session_token: str | None = None) -> PortalMeRead:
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
        csrf_token=csrf_token_for_session(raw_session_token) if raw_session_token else None,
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
    return _me(context, raw_token)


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
    return _me(context, raw_token)


@router.get("/depots/{slug}", response_model=PortalDepotContact)
async def depot_contact(
    slug: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PortalDepotContact:
    """The front door's one fact about the depot: whom to telephone.

    Public, because the people who need it are exactly the ones who cannot
    sign in yet. The depot's link carries its slug, so AT PHARM and IMLAB
    each show their own number. `tenants` is a global table, so the lookup
    needs no tenant bound. An unknown or inactive depot is a 404, never a
    plausible default.
    """
    try:
        tenant = await TenantService(session).get_tenant_by_slug(slug)
    except ValueError:
        tenant = None
    if tenant is None or tenant.status != TenantStatus.ACTIVE.value:
        raise ApplicationError(
            code="depot_not_found", message="No depot with this name.", status_code=404
        )
    return PortalDepotContact(name=tenant.display_name, phone=tenant.business_phone)


@router.get("/invitations/{token}", response_model=PortalInvitationPreview)
async def invitation_preview(
    token: str,
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalInvitationPreview:
    if len(token) > 512:
        return PortalInvitationPreview(status="invalid")
    return PortalInvitationPreview.model_validate(await service.invitation_preview(token))


@router.post("/password/change", response_model=PortalMeRead)
async def change_password(
    data: PortalPasswordChangeRequest,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PortalMeRead:
    try:
        await service.change_password(
            context, data.current_password, data.new_password, data.confirm_password
        )
        await commit_or_raise(service.session)
        return _me(context)
    except Exception as exc:
        _raise_portal_error(exc)


@router.post("/password/reset/request", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(
    data: PortalPasswordResetRequest,
    request: Request,
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
) -> dict[str, str]:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_attempt(data.email, source)
    if decision.allowed:
        await service.request_password_reset(data.email)
        await service.session.commit()
    return {"status": "If the account is eligible, recovery instructions will be sent."}


@router.post("/password/reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(
    data: PortalPasswordResetConfirm,
    request: Request,
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
) -> Response:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_attempt(hash_session_token(data.token), source)
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many reset attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    try:
        await service.complete_password_reset(data.token, data.new_password, data.confirm_password)
        await service.session.commit()
    except Exception as exc:
        _raise_portal_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PortalMeRead:
    return _me(context, request.cookies.get(settings.portal_session_cookie_name))


@router.get("/features", response_model=FeatureEntitlementPage)
async def features(
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> FeatureEntitlementPage:
    try:
        result = await CustomerSegmentService(service.session).pharmacy_features(
            context.membership.tenant_id, context.membership.pharmacy_id
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/catalog", response_model=PortalCatalogPage)
async def catalog(
    context: Annotated[PortalContext, Depends(require_portal_capability("catalog.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
    category: str | None = Query(None, max_length=32),
    dosage_form: str | None = Query(None, max_length=32),
    manufacturer: str | None = Query(None, max_length=255),
    cold_chain: bool = False,
    in_stock_only: bool = False,
    price_min: Annotated[Decimal | None, Query(ge=0)] = None,
    price_max: Annotated[Decimal | None, Query(ge=0)] = None,
) -> PortalCatalogPage:
    try:
        return await service.catalog(
            context,
            page=page,
            page_size=page_size,
            search=search,
            category=category,
            dosage_form=dosage_form,
            manufacturer=manufacturer,
            cold_chain=cold_chain,
            in_stock_only=in_stock_only,
            price_min=price_min,
            price_max=price_max,
        )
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


@router.post("/orders/{order_id}/cancel", response_model=dict)
async def cancel_order(
    order_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("order.cancel"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> dict:
    try:
        result = await service.cancel_order(context, order_id)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_portal_error(exc)


@router.post("/returns", response_model=ReturnRead, status_code=201)
async def request_return(
    data: ReturnCreate,
    request: Request,
    context: Annotated[PortalContext, Depends(require_portal_capability("order.create"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ReturnRead:
    try:
        result = await ReturnsService(
            service.session, actor_user_id=context.user.id, request_id=request.state.request_id
        ).request_from_portal(context, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/returns", response_model=ReturnPage)
async def list_portal_returns(
    context: Annotated[PortalContext, Depends(require_portal_capability("order.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> ReturnPage:
    try:
        return await ReturnsService(service.session).list_returns(
            context.membership.tenant_id,
            page=page,
            page_size=page_size,
            pharmacy_id=context.membership.pharmacy_id,
        )
    except Exception as exc:
        _raise_portal_error(exc)


@router.get("/orders/{order_id}/reorder", response_model=PortalReorderPage)
async def reorder(
    order_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("order.create"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalReorderPage:
    try:
        return await service.reorder(context, order_id)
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


@router.get("/deliveries/{delivery_id}", response_model=PortalDeliveryRead)
async def delivery(
    delivery_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("delivery.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalDeliveryRead:
    try:
        return PortalDeliveryRead.model_validate(await service.get_delivery(context, delivery_id))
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


@router.get("/invoices/{invoice_id}", response_model=PortalInvoiceRead)
async def invoice(
    invoice_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("invoice.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalInvoiceRead:
    try:
        return PortalInvoiceRead.model_validate(await service.get_invoice(context, invoice_id))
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


@router.get("/account/finance", response_model=PortalFinanceSummary)
async def account_finance(
    context: Annotated[PortalContext, Depends(require_portal_capability("invoice.read"))],
    service: Annotated[PortalService, Depends(get_portal_service)],
) -> PortalFinanceSummary:
    try:
        return await service.finance_summary(context)
    except Exception as exc:
        _raise_portal_error(exc)
