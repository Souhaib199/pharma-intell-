"""FastAPI dependency boundaries for authentication and authorization."""

import hmac
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.core.redis import get_redis_client
from app.db.session import get_async_session_factory, get_db_session
from app.domains.catalog.service import CatalogService
from app.domains.credit_control.service import CreditControlService
from app.domains.customer_segments.service import CustomerSegmentService
from app.domains.equipment.service import EquipmentService
from app.domains.fulfillment.service import FulfillmentService
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.institutional.commercial_admin import InstitutionalCommercialAdminService
from app.domains.institutional.commercial_service import InstitutionalCommercialService
from app.domains.institutional.service import InstitutionalAuthService, InstitutionalService
from app.domains.intelligence.service import IntelligenceService
from app.domains.inventory.service import InventoryService
from app.domains.logistics.service import LogisticsService
from app.domains.marketplace.service import (
    MarketplaceAuthService,
    MarketplaceContext,
    MarketplaceService,
)
from app.domains.notifications.service import NotificationService
from app.domains.orders.service import OrderService
from app.domains.pharmacies.service import PharmacyService
from app.domains.portal.service import PortalAuthService, PortalContext, PortalService
from app.domains.professional.service import (
    ProfessionalAdminService,
    ProfessionalAuthService,
    ProfessionalContext,
    ProfessionalService,
)
from app.domains.purchasing.service import PurchasingService
from app.domains.quality.service import QualityService
from app.domains.rbac.schemas import validate_permission_code
from app.domains.recalls.service import RecallService
from app.domains.receivables.service import ReceivablesService
from app.domains.returns.service import ReturnsService
from app.domains.supplier_quality.service import SupplierQualityService
from app.services.administration import AdministrationService
from app.services.audit import AuditService
from app.services.authentication import AuthenticatedContext, AuthenticationService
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
        context = await AuthenticationService(session, settings).resolve_session(raw_session_token)

    if context is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )

    request.state.auth_session_id = context.session.id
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


def get_professional_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProfessionalAuthService:
    return ProfessionalAuthService(session, settings)


def get_institutional_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstitutionalAuthService:
    return InstitutionalAuthService(session, settings)


async def get_current_institutional_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[InstitutionalAuthService, Depends(get_institutional_auth_service)],
    institution_workspace_header: Annotated[
        str | None, Header(alias="X-Institution-Workspace-ID")
    ] = None,
    workspace_header: Annotated[str | None, Header(alias="X-Professional-Workspace-ID")] = None,
) -> InstitutionalContext:
    workspace_id = None
    workspace_header = institution_workspace_header or workspace_header
    if workspace_header:
        from uuid import UUID

        try:
            workspace_id = UUID(workspace_header)
        except ValueError as exc:
            raise ApplicationError(
                code="not_found", message="Resource not found", status_code=404
            ) from exc
    context = await service.resolve(
        request.cookies.get(settings.portal_session_cookie_name), workspace_id
    )
    if context is None:
        raise ApplicationError(
            code="unauthenticated", message="Authentication required", status_code=401
        )
    request.state.institutional_user_id = context.user_id
    request.state.institutional_tenant_id = context.tenant_id
    request.state.institutional_workspace_id = context.workspace.id
    return context


def get_institutional_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
) -> InstitutionalService:
    return InstitutionalService(session, context)


def get_institutional_commercial_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    request: Request,
) -> InstitutionalCommercialService:
    return InstitutionalCommercialService(session, context, request.state.request_id)


def get_institutional_returns_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    context: Annotated[InstitutionalContext, Depends(get_current_institutional_context)],
    request: Request,
) -> ReturnsService:
    return ReturnsService(
        session, actor_user_id=context.user_id, request_id=request.state.request_id
    )


def get_institutional_commercial_admin_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> InstitutionalCommercialAdminService:
    return InstitutionalCommercialAdminService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


async def get_current_professional_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[ProfessionalAuthService, Depends(get_professional_auth_service)],
    workspace_header: Annotated[str | None, Header(alias="X-Professional-Workspace-ID")] = None,
) -> ProfessionalContext:
    workspace_id = None
    if workspace_header:
        try:
            from uuid import UUID

            workspace_id = UUID(workspace_header)
        except ValueError as exc:
            raise ApplicationError(
                code="not_found", message="Resource not found", status_code=404
            ) from exc
    context = await service.resolve_session(
        request.cookies.get(settings.portal_session_cookie_name), workspace_id
    )
    if context is None:
        raise ApplicationError(
            code="unauthenticated", message="Authentication required", status_code=401
        )
    request.state.professional_user_id = context.user.id
    request.state.professional_tenant_id = context.user.tenant_id
    request.state.professional_workspace_id = context.workspace.id
    return context


def get_professional_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    context: Annotated[ProfessionalContext, Depends(get_current_professional_context)],
    request: Request,
) -> ProfessionalService:
    return ProfessionalService(session, context, request.state.request_id)


def get_equipment_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    context: Annotated[ProfessionalContext, Depends(get_current_professional_context)],
    request: Request,
) -> EquipmentService:
    return EquipmentService(session, context, request.state.request_id)


def get_professional_admin_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ProfessionalAdminService:
    return ProfessionalAdminService(session, settings, actor.user_id, request.state.request_id)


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
    """Protect cookie-authenticated state changes with a double-submit token."""

    if request.cookies.get(settings.session_cookie_name) is None:
        return

    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise ApplicationError(
            code="csrf_failed",
            message="CSRF validation failed",
            status_code=HTTPStatus.FORBIDDEN,
        )


async def require_portal_csrf_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if request.cookies.get(settings.portal_session_cookie_name) is None:
        return
    cookie_token = request.cookies.get(settings.portal_csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise ApplicationError(
            code="csrf_failed",
            message="CSRF validation failed",
            status_code=HTTPStatus.FORBIDDEN,
        )


def get_marketplace_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketplaceAuthService:
    return MarketplaceAuthService(session, settings)


async def get_current_marketplace_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[MarketplaceAuthService, Depends(get_marketplace_auth_service)],
) -> MarketplaceContext:
    context = await service.resolve_session(
        request.cookies.get(settings.market_session_cookie_name)
    )
    if context is None:
        raise ApplicationError(
            code="unauthenticated",
            message="Authentication required",
            status_code=HTTPStatus.UNAUTHORIZED,
        )
    request.state.marketplace_consumer_id = context.consumer.id
    return context


def get_marketplace_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    request: Request,
) -> MarketplaceService:
    return MarketplaceService(session, settings, request_id=request.state.request_id)


def get_portal_marketplace_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    context: Annotated[PortalContext, Depends(get_current_portal_context)],
    request: Request,
) -> MarketplaceService:
    return MarketplaceService(
        session, settings, actor_user_id=context.user.id, request_id=request.state.request_id
    )


async def require_marketplace_csrf_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if request.cookies.get(settings.market_session_cookie_name) is None:
        return
    cookie_token = request.cookies.get(settings.market_csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise ApplicationError(
            code="csrf_failed", message="CSRF validation failed", status_code=HTTPStatus.FORBIDDEN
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
