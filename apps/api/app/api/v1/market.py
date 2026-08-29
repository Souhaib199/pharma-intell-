from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.api.dependencies import (
    get_current_marketplace_context,
    get_login_throttle,
    get_marketplace_auth_service,
    get_marketplace_service,
    require_marketplace_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.marketplace.schemas import (
    MarketAvailabilityRead,
    MarketLoginRequest,
    MarketMedicinePage,
    MarketMeRead,
    MarketNotificationPage,
    MarketNotificationPreferenceRead,
    MarketNotificationPreferenceUpdate,
    MarketOfferRead,
    MarketRegisterRequest,
    MarketRequestCreate,
    MarketRequestPage,
    MarketRequestRead,
    MarketReservationCreate,
    MarketReservationPage,
    MarketVerificationConfirm,
)
from app.domains.marketplace.service import (
    MarketplaceAuthService,
    MarketplaceConflict,
    MarketplaceContext,
    MarketplaceNotFound,
    MarketplaceService,
    MarketplaceValidation,
)
from app.services.authentication import generate_csrf_token
from app.services.throttling import LoginThrottleService

router = APIRouter(prefix="/market", tags=["Consumer marketplace"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, MarketplaceNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, MarketplaceConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, (MarketplaceValidation, ValueError)):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


def _me(context: MarketplaceContext) -> MarketMeRead:
    consumer = context.consumer
    return MarketMeRead(
        consumer_id=consumer.id,
        email=consumer.email,
        first_name=consumer.first_name,
        last_name=consumer.last_name,
        phone=consumer.phone,
        status=consumer.status,
        email_verification_status=consumer.email_verification_status,
    )


def _set_cookies(response: Response, settings: Settings, token: str) -> None:
    options = {
        "secure": settings.session_cookie_secure,
        "samesite": settings.session_cookie_samesite,
        "path": "/",
        "max_age": settings.market_session_ttl_seconds,
    }
    response.set_cookie(settings.market_session_cookie_name, token, httponly=True, **options)
    response.set_cookie(
        settings.market_csrf_cookie_name, generate_csrf_token(), httponly=False, **options
    )


def _clear_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.market_session_cookie_name, path="/")
    response.delete_cookie(settings.market_csrf_cookie_name, path="/")


@router.post("/auth/register", response_model=MarketMeRead, status_code=201)
async def register(
    data: MarketRegisterRequest,
    response: Response,
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
    request: Request,
) -> MarketMeRead:
    decision = await throttle.record_action(
        "market_register", data.email, request.client.host if request.client else "unknown"
    )
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    try:
        consumer, token, verification_token = await service.register(data)
        await service.session.commit()
        await service.dispatch_verification(consumer, verification_token)
        await service.session.commit()
    except Exception as exc:
        _raise(exc)
    context = await service.resolve_session(token)
    _set_cookies(response, settings, token)
    return _me(context)  # type: ignore[arg-type]


@router.post("/auth/verify")
async def verify_email(
    data: MarketVerificationConfirm,
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
) -> dict[str, str]:
    try:
        await service.verify_email(data.token)
        await service.session.commit()
        return {"status": "verified"}
    except Exception as exc:
        _raise(exc)


@router.post("/auth/resend-verification")
async def resend_verification(
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> dict[str, str]:
    try:
        raw_token, _ = await service.issue_verification(context.consumer)
        await service.session.commit()
        await service.dispatch_verification(context.consumer, raw_token)
        await service.session.commit()
        return {"status": "If verification is required, instructions will be sent."}
    except Exception as exc:
        _raise(exc)


@router.post("/auth/login", response_model=MarketMeRead)
async def login(
    data: MarketLoginRequest,
    response: Response,
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
    request: Request,
) -> MarketMeRead:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_action("market_login", data.email, source)
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    result = await service.authenticate(data.email, data.password)
    if result is None:
        raise ApplicationError(
            code="invalid_credentials",
            message="Invalid email or password",
            status_code=HTTPStatus.UNAUTHORIZED,
        )
    consumer, token = result
    await service.session.commit()
    _set_cookies(response, settings, token)
    return _me(await service.resolve_session(token))  # type: ignore[arg-type]


@router.post("/auth/logout")
async def logout(
    request: Request,
    response: Response,
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> dict[str, str]:
    await service.revoke_session(request.cookies.get(settings.market_session_cookie_name))
    await service.session.commit()
    _clear_cookies(response, settings)
    return {"status": "ok"}


@router.get("/me", response_model=MarketMeRead)
async def me(
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
) -> MarketMeRead:
    return _me(context)


@router.get("/medicines", response_model=MarketMedicinePage)
async def medicines(
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    search: str | None = Query(None, max_length=120),
    region_code: str | None = Query(None, max_length=32),
    locality: str | None = Query(None, max_length=120),
) -> MarketMedicinePage:
    try:
        return await service.search_medicines(
            page=page,
            page_size=page_size,
            search=search,
            region_code=region_code,
            locality=locality,
        )
    except Exception as exc:
        _raise(exc)


@router.get("/medicines/{product_id}/availability", response_model=MarketAvailabilityRead)
async def availability(
    product_id: UUID, service: Annotated[MarketplaceService, Depends(get_marketplace_service)]
) -> MarketAvailabilityRead:
    try:
        return await service.availability(product_id)
    except Exception as exc:
        _raise(exc)


@router.post("/requests", response_model=dict, status_code=201)
async def create_request(
    data: MarketRequestCreate,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
    request: Request,
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> dict:
    decision = await throttle.record_action(
        "market_request",
        str(context.consumer.id),
        request.client.host if request.client else "unknown",
    )
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts", message="Too many attempts. Try again later.", status_code=429
        )
    try:
        result = await service.create_request(context, data)
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.get("/requests", response_model=MarketRequestPage)
async def requests(
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> MarketRequestPage:
    try:
        return await service.list_requests(context.consumer.id, page=page, page_size=page_size)
    except Exception as exc:
        _raise(exc)


@router.get("/requests/{request_id}", response_model=dict)
async def request_detail(
    request_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
) -> dict:
    try:
        record = await service.get_request(context.consumer.id, request_id)
        offers = await service.list_offers(context.consumer.id, request_id)
        return {"request": MarketRequestRead.model_validate(record), "offers": offers}
    except Exception as exc:
        _raise(exc)


@router.post("/requests/{request_id}/cancel", response_model=dict)
async def cancel_request(
    request_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> dict:
    try:
        record = await service.cancel_request(context, request_id)
        await commit_or_raise(service.session)
        return {"id": record.id, "status": record.status}
    except Exception as exc:
        _raise(exc)


@router.get("/offers", response_model=list[MarketOfferRead])
async def offers(
    request_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
) -> list[MarketOfferRead]:
    try:
        return await service.list_offers(context.consumer.id, request_id)
    except Exception as exc:
        _raise(exc)


@router.post("/offers/{offer_id}/select", response_model=dict, status_code=201)
async def select_offer(
    offer_id: UUID,
    data: MarketReservationCreate,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    _: Annotated[None, Depends(require_marketplace_csrf_token)] = None,
) -> dict:
    try:
        reservation = await service.select_offer(context, offer_id, data, idempotency_key or "")
        await commit_or_raise(service.session)
        return {
            "id": reservation.id,
            "status": reservation.status,
            "expires_at": reservation.expires_at,
        }
    except Exception as exc:
        _raise(exc)


@router.get("/reservations", response_model=MarketReservationPage)
async def reservations(
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> MarketReservationPage:
    try:
        return await service.list_reservations(context.consumer.id, page=page, page_size=page_size)
    except Exception as exc:
        _raise(exc)


@router.get("/reservations/{reservation_id}")
async def reservation(
    reservation_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
) -> dict:
    try:
        return (await service.get_reservation(context.consumer.id, reservation_id)).model_dump(
            mode="json"
        )
    except Exception as exc:
        _raise(exc)


@router.post("/reservations/{reservation_id}/cancel", response_model=dict)
async def cancel_reservation(
    reservation_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> dict:
    try:
        result = await service.cancel_reservation(context, reservation_id)
        await commit_or_raise(service.session)
        return {"id": result.id, "status": result.status}
    except Exception as exc:
        _raise(exc)


@router.get("/notifications", response_model=MarketNotificationPage)
async def notifications(
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> MarketNotificationPage:
    try:
        return await service.list_notifications(context.consumer.id, page=page, page_size=page_size)
    except Exception as exc:
        _raise(exc)


@router.post("/notifications/{notification_id}/read", status_code=204)
async def read_notification(
    notification_id: UUID,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> Response:
    try:
        await service.mark_notification_read(context.consumer.id, notification_id)
        await service.session.commit()
    except Exception as exc:
        _raise(exc)
    return Response(status_code=204)


@router.put("/notifications/preferences", response_model=MarketNotificationPreferenceRead)
async def notification_preference(
    data: MarketNotificationPreferenceUpdate,
    context: Annotated[MarketplaceContext, Depends(get_current_marketplace_context)],
    service: Annotated[MarketplaceService, Depends(get_marketplace_service)],
    _: Annotated[None, Depends(require_marketplace_csrf_token)],
) -> MarketNotificationPreferenceRead:
    try:
        result = await service.set_notification_preference(context.consumer.id, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)
