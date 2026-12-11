"""FastAPI dependency boundaries for authentication and authorization."""

import hmac
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.core.redis import get_redis_client
from app.db.session import get_async_session_factory, get_db_session
from app.db.tenancy import bind_request_tenant, platform_scope, set_tenant
from app.domains.actions.service import ActionService
from app.domains.catalog.service import CatalogService
from app.domains.credit_control.service import CreditControlService
from app.domains.customer_segments.service import CustomerSegmentService
from app.domains.documents.service import DocumentService
from app.domains.fulfillment.service import FulfillmentService
from app.domains.intelligence.service import IntelligenceService
from app.domains.inventory.service import InventoryService
from app.domains.logistics.proof_service import DeliveryProofService
from app.domains.logistics.service import LogisticsService
from app.domains.notifications.service import NotificationService
from app.domains.orders.service import OrderService
from app.domains.pharmacies.service import PharmacyService
from app.domains.portal.service import PortalAuthService, PortalContext, PortalService
from app.domains.purchasing.service import PurchasingService
from app.domains.quality.service import QualityService
from app.domains.rbac.schemas import validate_permission_code
from app.domains.recalls.service import RecallService
from app.domains.receivables.service import ReceivablesService
from app.domains.returns.service import ReturnsService
from app.domains.supplier_quality.service import SupplierQualityService
from app.services.administration import AdministrationService
from app.services.audit import AuditService
from app.services.authentication import (
    AuthenticatedContext,
    AuthenticationService,
    csrf_token_for_session,
)
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionService
from app.services.email import get_email_provider
from app.services.throttling import LoginThrottleService


def get_authentication_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticationService:
    return AuthenticationService(session, settings)


def get_login_throttle(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginThrottleService:
    return LoginThrottleService(get_redis_client(settings), settings)


async def get_current_authentication(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedContext:
    raw_session_token = request.cookies.get(settings.session_cookie_name)
    if raw_session_token is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    async with get_async_session_factory()() as session:
        # The session->user lookup decides which tenant this request belongs
        # to, so it cannot itself be tenant-scoped. auth_sessions and
        # user_credentials are global; users is not, hence platform scope.
        async with platform_scope(session):
            context = await AuthenticationService(session, settings).resolve_session(
                raw_session_token
            )

    if context is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    request.state.auth_session_id = context.session.id
    # Publish the tenant for this request. Any transaction opened from here
    # on binds itself to it; see app.db.tenancy.
    if context.actor.tenant_id is not None:
        bind_request_tenant(context.actor.tenant_id)
    return context


async def get_current_actor(
    context: Annotated[AuthenticatedContext, Depends(get_current_authentication)],
) -> CurrentActor:
    """Resolve the transport-independent actor from the current session."""

    return context.actor


def get_administration_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> AdministrationService:
    return AdministrationService(
        session,
        settings,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_audit_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuditService:
    return AuditService(session)


def get_pharmacy_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> PharmacyService:
    return PharmacyService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_catalog_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> CatalogService:
    return CatalogService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_document_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DocumentService:
    # Printing reads; it records nothing and needs no actor.
    return DocumentService(session)


def get_inventory_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> InventoryService:
    return InventoryService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_order_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> OrderService:
    return OrderService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_fulfillment_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> FulfillmentService:
    return FulfillmentService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_logistics_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> LogisticsService:
    return LogisticsService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_receivables_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ReceivablesService:
    return ReceivablesService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_credit_control_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> CreditControlService:
    return CreditControlService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
        permissions=actor.permissions,
    )


def get_purchasing_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> PurchasingService:
    return PurchasingService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_deletion_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> DeletionService:
    return DeletionService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_quality_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> QualityService:
    return QualityService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
        settings=settings,
    )


def get_recall_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> RecallService:
    return RecallService(
        session,
        actor_user_id=actor.user_id,
        request_id=request.state.request_id,
    )


def get_supplier_quality_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> SupplierQualityService:
    return SupplierQualityService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


def get_intelligence_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IntelligenceService:
    return IntelligenceService(session)


def get_notification_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> NotificationService:
    return NotificationService(session, actor.user_id)


def get_delivery_proof_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> DeliveryProofService:
    return DeliveryProofService(session, actor.user_id)


def get_action_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ActionService:
    # Wired to notifications: an Action nobody is told about is a to-do list
    # entry in a table nobody opens.
    return ActionService(
        session,
        actor.user_id,
        notifications=NotificationService(session, actor.user_id),
    )


def get_portal_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PortalAuthService:
    return PortalAuthService(session, settings, get_email_provider(settings))


def get_portal_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    request: Request,
) -> PortalService:
    return PortalService(session, settings, request.state.request_id)


def get_customer_segment_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> CustomerSegmentService:
    return CustomerSegmentService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


def get_returns_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ReturnsService:
    return ReturnsService(session, actor_user_id=actor.user_id, request_id=request.state.request_id)


async def get_current_portal_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[PortalAuthService, Depends(get_portal_auth_service)],
) -> PortalContext:
    context = await service.resolve_session(
        request.cookies.get(settings.portal_session_cookie_name)
    )
    if context is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )
    request.state.portal_user_id = context.user.id
    request.state.portal_tenant_id = context.membership.tenant_id
    request.state.portal_pharmacy_id = context.membership.pharmacy_id
    # Tell the database which pharmacy is asking. Recording it on
    # request.state tells the logs and nothing else, and without this every
    # portal read is filtered down to nothing by row-level security — an
    # empty catalogue, no orders, no invoices, and no error to explain any
    # of it.
    #
    # Both halves are needed. bind_request_tenant covers any transaction
    # opened from here on; set_tenant covers the one already open, because
    # resolving the session had to query the database to get here and
    # `after_begin` has already fired for it.
    bind_request_tenant(context.membership.tenant_id)
    await set_tenant(service.session, context.membership.tenant_id)
    return context


def get_pharmacy_inventory_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
):
    from app.domains.pharmacy_inventory.service import PharmacyInventoryService

    return PharmacyInventoryService(
        session, actor_user_id=context.user.id, request_id=request.state.request_id
    )


def get_pharmacy_pos_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
):
    from app.domains.pharmacy_pos.service import PharmacyPOSService

    return PharmacyPOSService(
        session, actor_user_id=context.user.id, request_id=request.state.request_id
    )


def get_retail_return_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
):
    from app.domains.pharmacy_pos.returns import RetailReturnService

    return RetailReturnService(
        session, actor_user_id=context.user.id, request_id=request.state.request_id
    )


def get_stock_count_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
):
    from app.domains.pharmacy_inventory.counts import StockCountService

    return StockCountService(
        session, actor_user_id=context.user.id, request_id=request.state.request_id
    )


def get_pharmacy_intelligence_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
):
    from app.domains.pharmacy_intelligence.service import PharmacyIntelligenceService

    return PharmacyIntelligenceService(session)


def require_portal_capability(capability: str) -> Callable[..., Awaitable[PortalContext]]:
    async def capability_dependency(
        context: Annotated[PortalContext, Depends(get_current_portal_context)],
    ) -> PortalContext:
        if capability not in context.capabilities:
            raise ApplicationError(
                code="forbidden",
                message="Access denied",
                status_code=HTTPStatus.FORBIDDEN,
            )
        return context

    return capability_dependency


def require_csrf_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Protect cookie-authenticated state changes.

    The header must carry either the token derived from the session (handed to
    the page in the login and /auth/me responses) or the value of the CSRF
    cookie. The first does not depend on the browser having kept a second
    cookie, which a proxy in front of the API may have dropped.
    """

    session_token = request.cookies.get(settings.session_cookie_name)
    if session_token is None:
        return

    header_token = request.headers.get(settings.csrf_header_name)
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if header_token and (
        hmac.compare_digest(header_token, csrf_token_for_session(session_token))
        or (cookie_token and hmac.compare_digest(cookie_token, header_token))
    ):
        return
    raise ApplicationError(
        code="csrf_failed",
        message="CSRF validation failed",
        status_code=HTTPStatus.FORBIDDEN,
        # Which half was missing, so a failure on a deployed site can be told
        # apart from the server logs or the browser's network tab.
        details={"header": bool(header_token), "cookie": bool(cookie_token)},
    )


async def require_portal_csrf_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """The pharmacy portal's half of require_csrf_token: the header carries
    either the token derived from the portal session (handed over in the
    login, activation and /portal/me responses) or the portal CSRF cookie."""

    session_token = request.cookies.get(settings.portal_session_cookie_name)
    if session_token is None:
        return
    header_token = request.headers.get(settings.csrf_header_name)
    cookie_token = request.cookies.get(settings.portal_csrf_cookie_name)
    if header_token and (
        hmac.compare_digest(header_token, csrf_token_for_session(session_token))
        or (cookie_token and hmac.compare_digest(cookie_token, header_token))
    ):
        return
    raise ApplicationError(
        code="csrf_failed",
        message="CSRF validation failed",
        status_code=HTTPStatus.FORBIDDEN,
        details={"header": bool(header_token), "cookie": bool(cookie_token)},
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
