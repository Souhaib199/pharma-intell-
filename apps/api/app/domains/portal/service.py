"""Secure pharmacy portal authentication, access, and customer-safe reads."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.db.tenancy import platform_scope, tenant_scope
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Manufacturer, Product, ProductStatus
from app.domains.communications.service import CommunicationService
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.inventory.models import Batch, BatchQualityStatus, InventoryBalance, StockLocation
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.logistics.proof_models import DeliveryProof, DeliveryProofLine
from app.domains.notifications.models import (
    Notification,
    NotificationAudience,
    NotificationSeverity,
)
from app.domains.orders.models import (
    InventoryReservation,
    OrderStatus,
    ProductPrice,
    ReservationStatus,
    SalesOrder,
)
from app.domains.orders.schemas import OrderCreate, OrderLineCreate
from app.domains.orders.service import CustomerCreditHoldConflict, OrderService
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.portal.models import (
    PharmacyMembership,
    PortalInvitation,
    PortalMembershipRole,
    PortalMembershipStatus,
    PortalOrderIdempotency,
    PortalPasswordResetToken,
    PortalSession,
    PortalUser,
    PortalUserStatus,
)
from app.domains.portal.schemas import (
    PortalAccessRead,
    PortalCatalogFacets,
    PortalCatalogPage,
    PortalDeliveryPage,
    PortalFinanceSummary,
    PortalInvitationCreate,
    PortalInvitationRead,
    PortalInvoicePage,
    PortalMembershipRead,
    PortalNotificationPage,
    PortalOrderCreate,
    PortalOrderPage,
    PortalReorderItem,
    PortalReorderPage,
    PortalTimelineEvent,
)
from app.domains.receivables.models import Invoice, InvoiceStatus, PaymentAllocation
from app.domains.receivables.service import ReceivablesService
from app.domains.users.schemas import normalize_email
from app.services.audit import AuditService
from app.services.authentication import hash_session_token
from app.services.email import EmailProvider, get_email_provider
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService

PORTAL_CAPABILITIES = {
    PortalMembershipRole.PHARMACY_ADMIN.value: frozenset(
        {
            "catalog.read",
            "order.create",
            "order.read",
            "order.cancel",
            "invoice.read",
            "delivery.read",
            "notification.read",
            "account.read",
            "inventory.read",
            "inventory.manage",
            "inventory.adjust",
            "reorder.read",
            "reorder.manage",
            "settings.manage",
            "pos.read",
            "pos.sell",
            "pos.discount",
            "pos.void",
            "pos.close",
            "pos.reports",
            "pos.settings",
            "pos.analytics.read",
            "pos.margin.read",
            "pos.returns.read",
            "pos.returns.manage",
            "pos.returns.restock",
            "inventory.count.read",
            "inventory.count.manage",
            "inventory.count.approve",
        }
    ),
    PortalMembershipRole.CASHIER.value: frozenset(
        {
            "pos.read",
            "pos.sell",
            "pos.returns.read",
            "pos.returns.manage",
            "inventory.count.read",
        }
    ),
    PortalMembershipRole.BUYER.value: frozenset(
        {
            "catalog.read",
            "order.create",
            "order.read",
            "order.cancel",
            "invoice.read",
            "delivery.read",
            "notification.read",
            "account.read",
            "inventory.read",
            "reorder.read",
            "reorder.manage",
        }
    ),
    PortalMembershipRole.VIEWER.value: frozenset(
        {
            "catalog.read",
            "order.read",
            "invoice.read",
            "delivery.read",
            "notification.read",
            "account.read",
            "inventory.read",
        }
    ),
}


class PortalNotFound(Exception):
    """A portal resource is absent or outside the authenticated pharmacy."""


class PortalConflict(Exception):
    """A portal action conflicts with current business or access state."""


class PortalValidation(Exception):
    """A portal input is outside the supported contract."""


@dataclass(frozen=True, slots=True)
class PortalContext:
    user: PortalUser
    membership: PharmacyMembership
    pharmacy: Pharmacy
    session: PortalSession

    @property
    def capabilities(self) -> frozenset[str]:
        return PORTAL_CAPABILITIES.get(self.membership.role, frozenset())


class PortalAuthService:
    def __init__(
        self, session: AsyncSession, settings: Settings, email_provider: EmailProvider | None = None
    ) -> None:
        self.session = session
        self.settings = settings
        self.passwords = PasswordHasherService(
            time_cost=settings.password_hash_time_cost,
            memory_cost=settings.password_hash_memory_cost,
            parallelism=settings.password_hash_parallelism,
            hash_len=settings.password_hash_hash_len,
            salt_len=settings.password_hash_salt_len,
        )
        self.email_provider = email_provider or get_email_provider(settings)

    async def authenticate(self, email: str, password: str) -> tuple[PortalContext, str] | None:
        # Cross-tenant by necessity, exactly as staff login is: a pharmacist
        # types an email, and which depot it belongs to is the answer. The
        # portal tables carry policies, so without platform scope the lookup
        # matches nothing and every correct password reads as wrong.
        statement = (
            select(PortalUser, PharmacyMembership, Pharmacy)
            .join(
                PharmacyMembership,
                and_(
                    PharmacyMembership.portal_user_id == PortalUser.id,
                    PharmacyMembership.tenant_id == PortalUser.tenant_id,
                ),
            )
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == PharmacyMembership.tenant_id,
                    Pharmacy.id == PharmacyMembership.pharmacy_id,
                ),
            )
            .where(
                PortalUser.normalized_email == normalize_email(email),
                PortalUser.status == PortalUserStatus.ACTIVE.value,
                PharmacyMembership.status == PortalMembershipStatus.ACTIVE.value,
                Pharmacy.status.in_((PharmacyStatus.ACTIVE.value, PharmacyStatus.SUSPENDED.value)),
            )
        )
        async with platform_scope(self.session):
            result = await self.session.execute(statement)
        row = result.first()
        if row is None or not self.passwords.verify_password(password, row[0].password_hash):
            return None
        return await self._create_context(row[0], row[1], row[2])

    async def accept_invitation(self, token: str, password: str) -> tuple[PortalContext, str]:
        validate_new_password(password, self.settings)
        # The token is all an anonymous visitor brings, and only the invitation
        # it names knows the tenant. Find it across tenants, then do every
        # write inside that tenant, as any other request would.
        async with platform_scope(self.session):
            invitation = await self.session.scalar(
                select(PortalInvitation)
                .where(PortalInvitation.token_hash == _hash(token))
                .with_for_update()
            )
        now = utc_now()
        if (
            invitation is None
            or invitation.accepted_at is not None
            or invitation.revoked_at is not None
            or invitation.expires_at <= now
        ):
            raise PortalNotFound
        async with tenant_scope(self.session, invitation.tenant_id):
            pharmacy = await self.session.scalar(
                select(Pharmacy).where(
                    Pharmacy.tenant_id == invitation.tenant_id,
                    Pharmacy.id == invitation.pharmacy_id,
                )
            )
            if pharmacy is None or pharmacy.status != PharmacyStatus.ACTIVE.value:
                raise PortalConflict("This pharmacy is not accepting portal access.")
            # An email is unique across depots, so an account another depot
            # owns has to be seen here to be refused, not hit as a duplicate.
            async with platform_scope(self.session):
                portal_user = await self.session.scalar(
                    select(PortalUser)
                    .where(PortalUser.normalized_email == invitation.normalized_email)
                    .with_for_update()
                )
            if portal_user is not None:
                existing = await self.session.scalar(
                    select(PharmacyMembership).where(
                        PharmacyMembership.tenant_id == invitation.tenant_id,
                        PharmacyMembership.portal_user_id == portal_user.id,
                    )
                )
                if existing is not None:
                    raise PortalConflict("This portal account has already been activated.")
                if portal_user.tenant_id != invitation.tenant_id:
                    raise PortalConflict("This invitation cannot be activated.")
                portal_user.password_hash = self.passwords.hash_password(password)
                portal_user.status = PortalUserStatus.ACTIVE.value
            else:
                portal_user = PortalUser(
                    tenant_id=invitation.tenant_id,
                    email=invitation.email,
                    normalized_email=invitation.normalized_email,
                    password_hash=self.passwords.hash_password(password),
                )
                self.session.add(portal_user)
                await self.session.flush()
            membership = PharmacyMembership(
                tenant_id=invitation.tenant_id,
                pharmacy_id=invitation.pharmacy_id,
                portal_user_id=portal_user.id,
                role=invitation.role,
                status=PortalMembershipStatus.ACTIVE.value,
                activated_at=now,
            )
            self.session.add(membership)
            invitation.accepted_at = now
            await self.session.flush()
            await AuditService(self.session).record_event(
                tenant_id=invitation.tenant_id,
                actor_user_id=portal_user.id,
                action_code=AuditActionCode.PORTAL_USER_ACTIVATED,
                target_type="portal_user",
                target_id=portal_user.id,
                request_id="portal-activation",
            )
            session, raw_token = await self.create_session(portal_user.id)
            return PortalContext(portal_user, membership, pharmacy, session), raw_token

    async def create_session(self, portal_user_id: UUID) -> tuple[PortalSession, str]:
        portal_user = await self.session.get(PortalUser, portal_user_id)
        if portal_user is None:
            raise PortalNotFound
        raw_token = secrets.token_urlsafe(32)
        record = PortalSession(
            tenant_id=portal_user.tenant_id,
            portal_user_id=portal_user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=utc_now() + timedelta(seconds=self.settings.portal_session_ttl_seconds),
        )
        self.session.add(record)
        await self.session.flush()
        return record, raw_token

    async def resolve_session(self, raw_token: str | None) -> PortalContext | None:
        if not raw_token or len(raw_token) > 512:
            return None
        statement = (
            select(PortalSession, PortalUser, PharmacyMembership, Pharmacy)
            .join(PortalUser, PortalUser.id == PortalSession.portal_user_id)
            .join(
                PharmacyMembership,
                and_(
                    PharmacyMembership.portal_user_id == PortalUser.id,
                    PharmacyMembership.tenant_id == PortalUser.tenant_id,
                ),
            )
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == PharmacyMembership.tenant_id,
                    Pharmacy.id == PharmacyMembership.pharmacy_id,
                ),
            )
            .where(
                PortalSession.token_hash == hash_session_token(raw_token),
                PortalSession.revoked_at.is_(None),
                PortalSession.expires_at > utc_now(),
                PortalSession.tenant_id == PortalUser.tenant_id,
                PortalUser.status == PortalUserStatus.ACTIVE.value,
                PharmacyMembership.status == PortalMembershipStatus.ACTIVE.value,
                Pharmacy.status.in_((PharmacyStatus.ACTIVE.value, PharmacyStatus.SUSPENDED.value)),
            )
        )
        # The cookie names a session, the session names a pharmacy, and only
        # that names the tenant. Every portal request comes through here.
        async with platform_scope(self.session):
            result = await self.session.execute(statement)
        row = result.first()
        if row is None:
            return None
        return PortalContext(row[1], row[2], row[3], row[0])

    async def revoke_session(self, raw_token: str | None) -> bool:
        if not raw_token or len(raw_token) > 512:
            return False
        result = await self.session.execute(
            update(PortalSession)
            .where(
                PortalSession.token_hash == hash_session_token(raw_token),
                PortalSession.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now(), updated_at=utc_now())
        )
        return bool(result.rowcount)

    async def revoke_all_for_user(self, portal_user_id: UUID) -> int:
        result = await self.session.execute(
            update(PortalSession)
            .where(
                PortalSession.portal_user_id == portal_user_id, PortalSession.revoked_at.is_(None)
            )
            .values(revoked_at=utc_now(), updated_at=utc_now())
        )
        return int(result.rowcount or 0)

    async def revoke_other_sessions(self, portal_user_id: UUID, current_session_id: UUID) -> int:
        result = await self.session.execute(
            update(PortalSession)
            .where(
                PortalSession.portal_user_id == portal_user_id,
                PortalSession.id != current_session_id,
                PortalSession.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now(), updated_at=utc_now())
        )
        return int(result.rowcount or 0)

    async def request_password_reset(self, email: str) -> tuple[PortalUser, str] | None:
        """Create a reset record without revealing whether the email is registered."""
        async with platform_scope(self.session):
            user = await self.session.scalar(
                select(PortalUser).where(PortalUser.normalized_email == normalize_email(email))
            )
        if user is None or user.status != PortalUserStatus.ACTIVE.value:
            return None
        async with tenant_scope(self.session, user.tenant_id):
            membership = await self.session.scalar(
                select(PharmacyMembership).where(
                    PharmacyMembership.tenant_id == user.tenant_id,
                    PharmacyMembership.portal_user_id == user.id,
                    PharmacyMembership.status == PortalMembershipStatus.ACTIVE.value,
                )
            )
            if membership is None:
                return None
            _, raw_token = await self._create_password_reset(user, membership.pharmacy_id, None)
            await CommunicationService(self.session, self.settings).enqueue_email(
                tenant_id=user.tenant_id,
                recipient_type="portal_user",
                recipient_id=user.id,
                template_key="portal_password_reset",
                provider=self.email_provider.name,
                deduplication_key=f"portal:password-reset:{user.id}:{hash_session_token(raw_token)}",
                payload={"recipient": user.email, "token": raw_token},
            )
            # Row security checks a row when it is written, so the writes
            # have to reach the database while the tenant is still bound.
            await self.session.flush()
            return user, raw_token

    async def dispatch_password_reset(self, user: PortalUser, raw_token: str) -> None:
        """Retained for callers from the previous immediate-dispatch contract."""
        _ = user, raw_token

    async def create_password_reset_for_member(
        self, tenant_id: UUID, pharmacy_id: UUID, portal_user_id: UUID, actor_user_id: UUID
    ) -> tuple[PortalPasswordResetToken, str]:
        user = await self.session.scalar(
            select(PortalUser).where(
                PortalUser.tenant_id == tenant_id,
                PortalUser.id == portal_user_id,
                PortalUser.status == PortalUserStatus.ACTIVE.value,
            )
        )
        membership = await self.session.scalar(
            select(PharmacyMembership).where(
                PharmacyMembership.tenant_id == tenant_id,
                PharmacyMembership.pharmacy_id == pharmacy_id,
                PharmacyMembership.portal_user_id == portal_user_id,
                PharmacyMembership.status == PortalMembershipStatus.ACTIVE.value,
            )
        )
        if user is None or membership is None:
            raise PortalNotFound
        return await self._create_password_reset(user, pharmacy_id, actor_user_id)

    async def complete_password_reset(
        self, token: str, new_password: str, confirm_password: str
    ) -> None:
        if new_password != confirm_password:
            raise PortalValidation("Passwords do not match.")
        validate_new_password(new_password, self.settings)
        async with platform_scope(self.session):
            reset = await self.session.scalar(
                select(PortalPasswordResetToken)
                .where(PortalPasswordResetToken.token_hash == _hash(token))
                .with_for_update()
            )
        now = utc_now()
        if (
            reset is None
            or reset.used_at is not None
            or reset.revoked_at is not None
            or reset.expires_at <= now
        ):
            raise PortalNotFound
        async with tenant_scope(self.session, reset.tenant_id):
            user = await self.session.scalar(
                select(PortalUser)
                .where(
                    PortalUser.tenant_id == reset.tenant_id,
                    PortalUser.id == reset.portal_user_id,
                    PortalUser.status == PortalUserStatus.ACTIVE.value,
                )
                .with_for_update()
            )
            if user is None:
                raise PortalNotFound
            user.password_hash = self.passwords.hash_password(new_password)
            reset.used_at = now
            await self.revoke_all_for_user(user.id)
            await AuditService(self.session).record_event(
                tenant_id=user.tenant_id,
                actor_user_id=user.id,
                action_code=AuditActionCode.PORTAL_PASSWORD_RESET_COMPLETED,
                target_type="portal_user",
                target_id=user.id,
                request_id="portal-password-reset",
            )
            await self.session.flush()

    async def _create_password_reset(
        self, user: PortalUser, pharmacy_id: UUID, actor_user_id: UUID | None
    ) -> tuple[PortalPasswordResetToken, str]:
        now = utc_now()
        await self.session.execute(
            update(PortalPasswordResetToken)
            .where(
                PortalPasswordResetToken.tenant_id == user.tenant_id,
                PortalPasswordResetToken.portal_user_id == user.id,
                PortalPasswordResetToken.used_at.is_(None),
                PortalPasswordResetToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        raw_token = secrets.token_urlsafe(32)
        reset = PortalPasswordResetToken(
            tenant_id=user.tenant_id,
            pharmacy_id=pharmacy_id,
            portal_user_id=user.id,
            token_hash=_hash(raw_token),
            expires_at=now + timedelta(seconds=self.settings.portal_password_reset_ttl_seconds),
            created_by=actor_user_id,
        )
        self.session.add(reset)
        await self.session.flush()
        if actor_user_id is not None:
            await AuditService(self.session).record_event(
                tenant_id=user.tenant_id,
                actor_user_id=actor_user_id,
                action_code=AuditActionCode.PORTAL_PASSWORD_RESET_CREATED,
                target_type="portal_user",
                target_id=user.id,
                request_id=self.request_id,
            )
        return reset, raw_token

    async def change_password(
        self,
        context: PortalContext,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> None:
        if new_password != confirm_password:
            raise PortalValidation("Passwords do not match.")
        validate_new_password(new_password, self.settings)
        user = await self.session.scalar(
            select(PortalUser)
            .where(
                PortalUser.tenant_id == context.membership.tenant_id,
                PortalUser.id == context.user.id,
            )
            .with_for_update()
        )
        if user is None or not self.passwords.verify_password(current_password, user.password_hash):
            raise PortalConflict("The current password is incorrect.")
        user.password_hash = self.passwords.hash_password(new_password)
        await self.revoke_other_sessions(user.id, context.session.id)
        await AuditService(self.session).record_event(
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action_code=AuditActionCode.PORTAL_PASSWORD_CHANGED,
            target_type="portal_user",
            target_id=user.id,
            request_id="portal-password-change",
        )
        await self.session.flush()

    async def _create_context(
        self, user: PortalUser, membership: PharmacyMembership, pharmacy: Pharmacy
    ) -> tuple[PortalContext, str]:
        # portal_sessions carries a policy, and at login no tenant is bound
        # yet — the lookup that just ran was the thing that worked out which
        # tenant this is. Writing the row without binding it first is refused
        # outright, so a correct password ends in a 500 rather than a session.
        async with tenant_scope(self.session, user.tenant_id):
            session, raw_token = await self.create_session(user.id)
        return PortalContext(user, membership, pharmacy, session), raw_token


class PortalService:
    def __init__(
        self, session: AsyncSession, settings: Settings, request_id: str = "portal"
    ) -> None:
        self.session = session
        self.settings = settings
        self.request_id = request_id
        self.email_provider = get_email_provider(settings)

    async def create_password_reset_for_member(
        self, tenant_id: UUID, pharmacy_id: UUID, portal_user_id: UUID, actor_user_id: UUID
    ) -> tuple[PortalPasswordResetToken, str]:
        return await PortalAuthService(
            self.session, self.settings
        ).create_password_reset_for_member(tenant_id, pharmacy_id, portal_user_id, actor_user_id)

    @staticmethod
    def _availability_statement(tenant_id, today):
        """How many units of each product a pharmacy may actually order.

        available_quantity, not quantity. The three gates are already
        encoded in that column by AvailabilityService: a lot that is
        released but still standing on the dock, or in a cold room it does
        not belong in, reads zero there and its full physical count here.
        Offering stock gate three has not let through is how a depot
        oversells itself.
        """
        return (
            select(
                InventoryBalance.product_id,
                func.sum(InventoryBalance.available_quantity).label("units"),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.id == InventoryBalance.batch_id,
                    Batch.product_id == InventoryBalance.product_id,
                ),
            )
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == InventoryBalance.tenant_id,
                    StockLocation.id == InventoryBalance.location_id,
                ),
            )
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.quantity > 0,
                Batch.status == "active",
                Batch.quality_status == BatchQualityStatus.RELEASED.value,
                Batch.expiry_date >= today,
                StockLocation.status == "active",
            )
            .group_by(InventoryBalance.product_id)
        )

    async def catalog(
        self,
        context: PortalContext,
        *,
        page: int,
        page_size: int,
        search: str | None,
        category: str | None = None,
        dosage_form: str | None = None,
        manufacturer: str | None = None,
        cold_chain: bool = False,
        in_stock_only: bool = False,
        price_min: Decimal | None = None,
        price_max: Decimal | None = None,
    ) -> PortalCatalogPage:
        self._page(page, page_size)
        from app.domains.tenants.models import Tenant

        tenant = await self.session.get(Tenant, context.membership.tenant_id)
        currency = getattr(tenant, "default_currency_code", "DZD")
        today = utc_now().date()
        stock = self._availability_statement(context.membership.tenant_id, today).subquery()
        reserved = (
            select(
                InventoryReservation.product_id,
                func.sum(InventoryReservation.quantity).label("units"),
            )
            .where(
                InventoryReservation.tenant_id == context.membership.tenant_id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .group_by(InventoryReservation.product_id)
            .subquery()
        )
        price = (
            select(ProductPrice.unit_price)
            .where(
                ProductPrice.tenant_id == context.membership.tenant_id,
                ProductPrice.product_id == Product.id,
                ProductPrice.currency_code == currency,
                ProductPrice.active.is_(True),
                ProductPrice.effective_from <= today,
                or_(ProductPrice.effective_to.is_(None), ProductPrice.effective_to >= today),
            )
            .order_by(ProductPrice.effective_from.desc(), ProductPrice.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        available = case(
            (
                func.coalesce(stock.c.units, 0) - func.coalesce(reserved.c.units, 0) > 0,
                func.coalesce(stock.c.units, 0) - func.coalesce(reserved.c.units, 0),
            ),
            else_=0,
        )
        statement = (
            select(Product, Manufacturer.name, price, available)
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.tenant_id == Product.tenant_id,
                    Manufacturer.id == Product.manufacturer_id,
                ),
            )
            .outerjoin(stock, stock.c.product_id == Product.id)
            .outerjoin(reserved, reserved.c.product_id == Product.id)
            .where(
                Product.tenant_id == context.membership.tenant_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Product.commercial_name.ilike(pattern),
                    Product.generic_name.ilike(pattern),
                    Product.product_code.ilike(pattern),
                    Manufacturer.name.ilike(pattern),
                    Product.category.ilike(pattern),
                )
            )
        # Filtering happens here rather than over the fetched page, so a
        # count beside a filter means how many there are and not how many
        # happened to be on screen.
        if category:
            statement = statement.where(Product.category == category)
        if dosage_form:
            statement = statement.where(Product.dosage_form == dosage_form)
        if manufacturer:
            statement = statement.where(Manufacturer.name == manufacturer)
        if cold_chain:
            statement = statement.where(Product.storage_class == "refrigerated")
        if in_stock_only:
            statement = statement.where(available > 0)
        if price_min is not None:
            statement = statement.where(price >= price_min)
        if price_max is not None:
            statement = statement.where(price <= price_max)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.execute(
            statement.order_by(Product.commercial_name, Product.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            {
                "id": row[0].id,
                "product_code": row[0].product_code,
                "commercial_name": row[0].commercial_name,
                "generic_name": row[0].generic_name,
                "category": row[0].category,
                "strength": row[0].strength,
                "dosage_form": row[0].dosage_form,
                "presentation": row[0].presentation,
                "manufacturer_name": row[1],
                "currency_code": currency,
                "unit_price": row[2],
                "availability": int(row[3] or 0),
                "storage_class": row[0].storage_class,
                "country_of_manufacture": row[0].country_of_manufacture,
            }
            for row in rows.all()
        ]
        return PortalCatalogPage(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
            facets=await self._catalog_facets(context),
        )

    async def _catalog_facets(self, context: PortalContext) -> PortalCatalogFacets:
        """What the whole catalogue can be filtered by, and by how much.

        Counted over every product rather than over the active filters, so
        the panel does not collapse to a single option the moment one is
        chosen.
        """

        async def tally(column) -> dict[str, int]:
            rows = await self.session.execute(
                select(column, func.count())
                # select_from is explicit because one of these facets reads
                # a manufacturer column, and SQLAlchemy cannot work out the
                # left-hand side of the join from that on its own.
                .select_from(Product)
                .outerjoin(
                    Manufacturer,
                    and_(
                        Manufacturer.tenant_id == Product.tenant_id,
                        Manufacturer.id == Product.manufacturer_id,
                    ),
                )
                .where(
                    Product.tenant_id == context.membership.tenant_id,
                    Product.status == ProductStatus.ACTIVE.value,
                    column.is_not(None),
                )
                .group_by(column)
            )
            return {str(key): int(count) for key, count in rows.all()}

        cold = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Product)
                .where(
                    Product.tenant_id == context.membership.tenant_id,
                    Product.status == ProductStatus.ACTIVE.value,
                    Product.storage_class == "refrigerated",
                )
            )
            or 0
        )
        in_stock_rows = await self.session.execute(
            self._availability_statement(context.membership.tenant_id, utc_now().date())
        )
        in_stock = sum(1 for _, units in in_stock_rows.all() if int(units or 0) > 0)

        return PortalCatalogFacets(
            categories=await tally(Product.category),
            dosage_forms=await tally(Product.dosage_form),
            manufacturers=await tally(Manufacturer.name),
            cold_chain=cold,
            in_stock=in_stock,
        )

    async def create_order(
        self, context: PortalContext, data: PortalOrderCreate, idempotency_key: str
    ):
        if "order.create" not in context.capabilities:
            raise PortalConflict("This portal role cannot create orders.")
        if len(idempotency_key) < 8 or len(idempotency_key) > 120:
            raise PortalValidation("Idempotency-Key must be between 8 and 120 characters.")
        existing = await self.session.scalar(
            select(PortalOrderIdempotency).where(
                PortalOrderIdempotency.tenant_id == context.membership.tenant_id,
                PortalOrderIdempotency.pharmacy_id == context.membership.pharmacy_id,
                PortalOrderIdempotency.portal_user_id == context.user.id,
                PortalOrderIdempotency.idempotency_key == idempotency_key,
                PortalOrderIdempotency.expires_at > utc_now(),
            )
        )
        order_service = OrderService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        )
        if existing is not None:
            return await order_service.get_order(context.membership.tenant_id, existing.order_id)
        if context.pharmacy.status != PharmacyStatus.ACTIVE.value:
            raise PortalConflict("Suspended pharmacies cannot place new orders.")
        for item in data.items:
            available = await order_service.get_product_availability(
                context.membership.tenant_id, item.product_id
            )
            if available.available < item.quantity:
                raise PortalConflict(
                    "Some quantities are no longer available. Review your cart and try again."
                )
        order = await order_service.create_order(
            context.membership.tenant_id,
            context.user.id,
            OrderCreate(
                pharmacy_id=context.membership.pharmacy_id,
                lines=[
                    OrderLineCreate(product_id=item.product_id, quantity=item.quantity)
                    for item in data.items
                ],
                customer_reference=data.customer_reference,
            ),
        )
        try:
            order = await order_service.submit_order(context.membership.tenant_id, order.order.id)
        except CustomerCreditHoldConflict as exc:
            raise PortalConflict(
                "Ordering is temporarily unavailable for this account. "
                "Please contact your supplier."
            ) from exc
        audit = AuditService(self.session)
        for action_code in (
            AuditActionCode.PORTAL_ORDER_CREATED,
            AuditActionCode.PORTAL_ORDER_SUBMITTED,
        ):
            await audit.record_event(
                tenant_id=context.membership.tenant_id,
                actor_user_id=context.user.id,
                action_code=action_code,
                target_type="sales_order",
                target_id=order.order.id,
                request_id=self.request_id,
            )
        self.session.add(
            PortalOrderIdempotency(
                tenant_id=context.membership.tenant_id,
                pharmacy_id=context.membership.pharmacy_id,
                portal_user_id=context.user.id,
                idempotency_key=idempotency_key,
                order_id=order.order.id,
                expires_at=utc_now() + timedelta(hours=24),
            )
        )
        await self._portal_notification(
            context,
            "portal.order_submitted",
            order.order.id,
            "Order submitted",
            "Your order was submitted for review.",
            NotificationSeverity.INFO,
        )
        await self.session.flush()
        return order

    async def invitation_preview(self, token: str) -> dict:
        async with platform_scope(self.session):
            invitation = await self.session.scalar(
                select(PortalInvitation).where(PortalInvitation.token_hash == _hash(token))
            )
        if invitation is None:
            return {"status": "invalid"}
        async with tenant_scope(self.session, invitation.tenant_id):
            pharmacy = await self.session.scalar(
                select(Pharmacy).where(
                    Pharmacy.tenant_id == invitation.tenant_id,
                    Pharmacy.id == invitation.pharmacy_id,
                )
            )
        if invitation.accepted_at is not None:
            status = "accepted"
        elif invitation.revoked_at is not None:
            status = "revoked"
        elif invitation.expires_at <= utc_now():
            status = "expired"
        elif pharmacy is None or pharmacy.status == PharmacyStatus.INACTIVE.value:
            status = "pharmacy_inactive"
        elif pharmacy.status == PharmacyStatus.SUSPENDED.value:
            status = "pharmacy_suspended"
        else:
            status = "valid"
        return {
            "status": status,
            "email": invitation.email if status in {"valid", "expired"} else None,
            "pharmacy_name": (
                (pharmacy.trade_name or pharmacy.legal_name)
                if pharmacy is not None and status in {"valid", "expired"}
                else None
            ),
            "expires_at": invitation.expires_at,
        }

    async def reorder(self, context: PortalContext, order_id: UUID) -> PortalReorderPage:
        from app.domains.customer_segments.models import PHARMACY_FEATURE_CODES
        from app.domains.customer_segments.service import CustomerSegmentService

        await CustomerSegmentService(self.session).require_pharmacy_feature(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            PHARMACY_FEATURE_CODES[2],
        )
        record = await OrderService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        ).get_order(context.membership.tenant_id, order_id)
        if record.pharmacy.id != context.membership.pharmacy_id:
            raise PortalNotFound
        from app.domains.tenants.models import Tenant

        tenant = await self.session.get(Tenant, context.membership.tenant_id)
        currency = getattr(tenant, "default_currency_code", "DZD")
        items: list[PortalReorderItem] = []
        for line in record.lines:
            product = await self.session.scalar(
                select(Product).where(
                    Product.tenant_id == context.membership.tenant_id,
                    Product.id == line.product.id,
                )
            )
            if product is None or product.status != ProductStatus.ACTIVE.value:
                items.append(
                    PortalReorderItem(
                        product_id=line.product.id,
                        product_code=line.product.product_code,
                        product_name=line.product.commercial_name,
                        quantity=line.line.requested_quantity,
                        unit_price=None,
                        currency_code=currency,
                        availability=0,
                        eligible=False,
                        reason="Product is no longer available.",
                    )
                )
                continue
            today = utc_now().date()
            price = await self.session.scalar(
                select(ProductPrice.unit_price)
                .where(
                    ProductPrice.tenant_id == context.membership.tenant_id,
                    ProductPrice.product_id == product.id,
                    ProductPrice.currency_code == currency,
                    ProductPrice.active.is_(True),
                    ProductPrice.effective_from <= today,
                    or_(ProductPrice.effective_to.is_(None), ProductPrice.effective_to >= today),
                )
                .order_by(ProductPrice.effective_from.desc(), ProductPrice.id.desc())
                .limit(1)
            )
            availability = await OrderService(
                self.session, actor_user_id=context.user.id, request_id=self.request_id
            ).get_product_availability(context.membership.tenant_id, product.id)
            eligible = price is not None and availability.available >= line.line.requested_quantity
            items.append(
                PortalReorderItem(
                    product_id=product.id,
                    product_code=product.product_code,
                    product_name=product.commercial_name,
                    quantity=line.line.requested_quantity,
                    unit_price=price,
                    currency_code=currency,
                    availability=availability.available,
                    eligible=eligible,
                    reason=(
                        None
                        if eligible
                        else "Only the currently available quantity can be reordered."
                        if availability.available < line.line.requested_quantity
                        else "Current price is unavailable."
                    ),
                )
            )
        return PortalReorderPage(order_id=order_id, items=items)

    async def list_orders(
        self, context: PortalContext, *, page: int, page_size: int
    ) -> PortalOrderPage:
        self._page(page, page_size)
        statement = select(SalesOrder).where(
            SalesOrder.tenant_id == context.membership.tenant_id,
            SalesOrder.pharmacy_id == context.membership.pharmacy_id,
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.scalars(
            statement.order_by(SalesOrder.created_at.desc(), SalesOrder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [await self._order_read(context, item.id) for item in rows.all()]
        return PortalOrderPage(items=items, page=page, page_size=page_size, total=total)

    async def get_order(self, context: PortalContext, order_id: UUID):
        return await self._order_read(context, order_id)

    async def cancel_order(self, context: PortalContext, order_id: UUID):
        order_service = OrderService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        )
        record = await order_service.get_order(context.membership.tenant_id, order_id)
        if record.pharmacy.id != context.membership.pharmacy_id:
            raise PortalNotFound
        if record.order.status not in {OrderStatus.DRAFT.value, OrderStatus.SUBMITTED.value}:
            raise PortalConflict("Only unconfirmed orders can be cancelled from the portal.")
        await order_service.cancel_order(context.membership.tenant_id, order_id)
        return await self._order_read(context, order_id)

    async def deliveries(
        self, context: PortalContext, *, page: int, page_size: int
    ) -> PortalDeliveryPage:
        self._page(page, page_size)
        statement = (
            select(Delivery, SalesOrder.order_number)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Delivery.tenant_id, SalesOrder.id == Delivery.order_id
                ),
            )
            .where(
                Delivery.tenant_id == context.membership.tenant_id,
                Delivery.pharmacy_id == context.membership.pharmacy_id,
            )
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.execute(
            statement.order_by(Delivery.created_at.desc(), Delivery.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            {
                "id": row[0].id,
                "delivery_number": row[0].delivery_number,
                "order_number": row[1],
                "status": row[0].status,
                "planned_date": row[0].planned_date,
                "dispatched_at": row[0].dispatched_at,
                "delivered_at": row[0].delivered_at,
            }
            for row in rows.all()
        ]
        return PortalDeliveryPage(items=items, page=page, page_size=page_size, total=total)

    async def get_delivery(self, context: PortalContext, delivery_id: UUID) -> dict:
        result = await self.session.execute(
            select(Delivery, SalesOrder.order_number)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Delivery.tenant_id,
                    SalesOrder.id == Delivery.order_id,
                ),
            )
            .where(
                Delivery.tenant_id == context.membership.tenant_id,
                Delivery.pharmacy_id == context.membership.pharmacy_id,
                Delivery.id == delivery_id,
            )
        )
        row = result.first()
        if row is None:
            raise PortalNotFound
        delivery = row[0]
        return {
            "id": delivery.id,
            "delivery_number": delivery.delivery_number,
            "order_number": row[1],
            "status": delivery.status,
            "planned_date": delivery.planned_date,
            "dispatched_at": delivery.dispatched_at,
            "delivered_at": delivery.delivered_at,
        }

    async def invoices(
        self, context: PortalContext, *, page: int, page_size: int
    ) -> PortalInvoicePage:
        self._page(page, page_size)
        statement = select(Invoice).where(
            Invoice.tenant_id == context.membership.tenant_id,
            Invoice.pharmacy_id == context.membership.pharmacy_id,
            Invoice.status != InvoiceStatus.DRAFT.value,
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.scalars(
            statement.order_by(Invoice.created_at.desc(), Invoice.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        records = []
        receivables = ReceivablesService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        )
        for invoice in rows.all():
            record = await receivables.get_invoice(context.membership.tenant_id, invoice.id)
            records.append(self._invoice_read(record))
        return PortalInvoicePage(items=records, page=page, page_size=page_size, total=total)

    async def get_invoice(self, context: PortalContext, invoice_id: UUID) -> dict:
        invoice = await self.session.scalar(
            select(Invoice).where(
                Invoice.tenant_id == context.membership.tenant_id,
                Invoice.pharmacy_id == context.membership.pharmacy_id,
                Invoice.id == invoice_id,
                Invoice.status != InvoiceStatus.DRAFT.value,
            )
        )
        if invoice is None:
            raise PortalNotFound
        record = await ReceivablesService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        ).get_invoice(context.membership.tenant_id, invoice.id)
        return self._invoice_read(record)

    async def finance_summary(self, context: PortalContext) -> PortalFinanceSummary:
        result = await ReceivablesService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        ).customer_balance(context.membership.tenant_id, context.membership.pharmacy_id)
        unpaid_invoice_count = int(
            await self.session.scalar(
                select(func.count(Invoice.id)).where(
                    Invoice.tenant_id == context.membership.tenant_id,
                    Invoice.pharmacy_id == context.membership.pharmacy_id,
                    Invoice.status.in_(
                        (InvoiceStatus.ISSUED.value, InvoiceStatus.PARTIALLY_PAID.value)
                    ),
                )
            )
            or 0
        )
        return PortalFinanceSummary(
            currency_code=result.currency_code,
            outstanding=result.outstanding,
            overdue=result.overdue,
            unpaid_invoice_count=unpaid_invoice_count,
            overdue_invoice_count=result.overdue_invoice_count,
        )

    async def notifications(
        self, context: PortalContext, *, page: int, page_size: int, unread_only: bool = False
    ) -> PortalNotificationPage:
        self._page(page, page_size)
        statement = select(Notification).where(
            Notification.tenant_id == context.membership.tenant_id,
            Notification.audience == NotificationAudience.PORTAL.value,
            Notification.pharmacy_id == context.membership.pharmacy_id,
            Notification.portal_user_id == context.user.id,
        )
        if unread_only:
            statement = statement.where(Notification.read_at.is_(None))
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        unread = int(
            await self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.tenant_id == context.membership.tenant_id,
                    Notification.audience == NotificationAudience.PORTAL.value,
                    Notification.pharmacy_id == context.membership.pharmacy_id,
                    Notification.portal_user_id == context.user.id,
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )
        result = await self.session.scalars(
            statement.order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return PortalNotificationPage(
            items=list(result.all()),
            page=page,
            page_size=page_size,
            total=total,
            unread_count=unread,
        )

    async def mark_notification_read(self, context: PortalContext, notification_id: UUID) -> int:
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.id == notification_id,
                Notification.tenant_id == context.membership.tenant_id,
                Notification.audience == NotificationAudience.PORTAL.value,
                Notification.pharmacy_id == context.membership.pharmacy_id,
                Notification.portal_user_id == context.user.id,
                Notification.read_at.is_(None),
            )
            .values(read_at=utc_now(), updated_at=utc_now())
        )
        return int(result.rowcount or 0)

    async def access(self, tenant_id: UUID, pharmacy_id: UUID) -> PortalAccessRead:
        invitations = await self.session.scalars(
            select(PortalInvitation)
            .where(
                PortalInvitation.tenant_id == tenant_id, PortalInvitation.pharmacy_id == pharmacy_id
            )
            .order_by(PortalInvitation.created_at.desc())
            .limit(100)
        )
        members = await self.session.execute(
            select(PharmacyMembership, PortalUser)
            .join(PortalUser, PortalUser.id == PharmacyMembership.portal_user_id)
            .where(
                PharmacyMembership.tenant_id == tenant_id,
                PharmacyMembership.pharmacy_id == pharmacy_id,
            )
            .order_by(PharmacyMembership.created_at.desc())
            .limit(100)
        )
        return PortalAccessRead(
            invitations=[PortalInvitationRead.model_validate(item) for item in invitations.all()],
            members=[
                PortalMembershipRead(
                    portal_user_id=row[1].id,
                    email=row[1].email,
                    role=row[0].role,
                    status=row[0].status,
                    activated_at=row[0].activated_at,
                    disabled_at=row[0].disabled_at,
                )
                for row in members.all()
            ],
        )

    async def create_invitation(
        self, tenant_id: UUID, pharmacy_id: UUID, actor_user_id: UUID, data: PortalInvitationCreate
    ) -> tuple[PortalInvitation, str]:
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise PortalNotFound
        if pharmacy.status != PharmacyStatus.ACTIVE.value:
            raise PortalConflict("Portal access can only be invited for an active pharmacy.")
        normalized = normalize_email(data.email)
        # Emails are unique across depots. Looking only inside this tenant
        # would let staff invite an address another depot already holds, and
        # the pharmacist would find out at activation instead of the depot now.
        async with platform_scope(self.session):
            taken = await self.session.scalar(
                select(PortalUser.id).where(PortalUser.normalized_email == normalized)
            )
        if taken is not None:
            raise PortalConflict("A portal account already exists for this email.")
        now = utc_now()
        await self.session.execute(
            update(PortalInvitation)
            .where(
                PortalInvitation.tenant_id == tenant_id,
                PortalInvitation.pharmacy_id == pharmacy_id,
                PortalInvitation.normalized_email == normalized,
                PortalInvitation.accepted_at.is_(None),
                PortalInvitation.revoked_at.is_(None),
            )
            .values(revoked_at=now, updated_at=now)
        )
        raw_token = secrets.token_urlsafe(32)
        invitation = PortalInvitation(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            email=data.email.strip(),
            normalized_email=normalized,
            role=data.role.value,
            token_hash=_hash(raw_token),
            created_by=actor_user_id,
            expires_at=now + timedelta(seconds=self.settings.portal_invitation_ttl_seconds),
        )
        self.session.add(invitation)
        await self.session.flush()
        await CommunicationService(self.session, self.settings).enqueue_email(
            tenant_id=tenant_id,
            recipient_type="portal_invitation",
            recipient_id=invitation.id,
            template_key="portal_invitation",
            provider=self.email_provider.name,
            deduplication_key=f"portal:invitation:{invitation.id}",
            payload={"recipient": invitation.email, "token": raw_token},
        )
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=AuditActionCode.PORTAL_INVITATION_CREATED,
            target_type="portal_invitation",
            target_id=invitation.id,
            request_id=self.request_id,
        )
        return (
            invitation,
            f"{self.settings.frontend_public_base_url.rstrip('/')}/portal/activate?token={raw_token}",
        )

    async def revoke_invitation(
        self, tenant_id: UUID, pharmacy_id: UUID, invitation_id: UUID, actor_user_id: UUID
    ) -> None:
        result = await self.session.execute(
            update(PortalInvitation)
            .where(
                PortalInvitation.tenant_id == tenant_id,
                PortalInvitation.pharmacy_id == pharmacy_id,
                PortalInvitation.id == invitation_id,
                PortalInvitation.accepted_at.is_(None),
                PortalInvitation.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now(), updated_at=utc_now())
        )
        if not result.rowcount:
            raise PortalNotFound
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=AuditActionCode.PORTAL_INVITATION_REVOKED,
            target_type="portal_invitation",
            target_id=invitation_id,
            request_id=self.request_id,
        )

    async def regenerate_invitation(
        self, tenant_id: UUID, pharmacy_id: UUID, invitation_id: UUID, actor_user_id: UUID
    ) -> tuple[PortalInvitation, str]:
        invitation = await self.session.scalar(
            select(PortalInvitation)
            .where(
                PortalInvitation.tenant_id == tenant_id,
                PortalInvitation.pharmacy_id == pharmacy_id,
                PortalInvitation.id == invitation_id,
                PortalInvitation.accepted_at.is_(None),
            )
            .with_for_update()
        )
        if invitation is None:
            raise PortalNotFound
        data = PortalInvitationCreate(
            email=invitation.email, role=PortalMembershipRole(invitation.role)
        )
        invitation.revoked_at = utc_now()
        await self.session.flush()
        replacement, url = await self.create_invitation(tenant_id, pharmacy_id, actor_user_id, data)
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=AuditActionCode.PORTAL_INVITATION_REGENERATED,
            target_type="portal_invitation",
            target_id=replacement.id,
            request_id=self.request_id,
        )
        return replacement, url

    async def revoke_member_sessions(
        self, tenant_id: UUID, pharmacy_id: UUID, portal_user_id: UUID, actor_user_id: UUID
    ) -> int:
        member = await self.session.scalar(
            select(PharmacyMembership).where(
                PharmacyMembership.tenant_id == tenant_id,
                PharmacyMembership.pharmacy_id == pharmacy_id,
                PharmacyMembership.portal_user_id == portal_user_id,
            )
        )
        if member is None:
            raise PortalNotFound
        count = await PortalAuthService(self.session, self.settings).revoke_all_for_user(
            portal_user_id
        )
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=AuditActionCode.PORTAL_SESSIONS_REVOKED,
            target_type="portal_user",
            target_id=portal_user_id,
            request_id=self.request_id,
        )
        return count

    async def set_member_status(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        portal_user_id: UUID,
        status: PortalMembershipStatus,
        actor_user_id: UUID,
    ) -> None:
        result = await self.session.execute(
            update(PharmacyMembership)
            .where(
                PharmacyMembership.tenant_id == tenant_id,
                PharmacyMembership.pharmacy_id == pharmacy_id,
                PharmacyMembership.portal_user_id == portal_user_id,
            )
            .values(
                status=status.value,
                disabled_at=None if status == PortalMembershipStatus.ACTIVE else utc_now(),
                updated_at=utc_now(),
            )
        )
        if not result.rowcount:
            raise PortalNotFound
        if status == PortalMembershipStatus.DISABLED:
            await PortalAuthService(self.session, self.settings).revoke_all_for_user(portal_user_id)
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=AuditActionCode.PORTAL_USER_ACTIVATED
            if status == PortalMembershipStatus.ACTIVE
            else AuditActionCode.PORTAL_USER_DISABLED,
            target_type="portal_user",
            target_id=portal_user_id,
            request_id=self.request_id,
        )

    async def _order_read(self, context: PortalContext, order_id: UUID) -> dict:
        record = await OrderService(
            self.session, actor_user_id=context.user.id, request_id=self.request_id
        ).get_order(context.membership.tenant_id, order_id)
        if record.pharmacy.id != context.membership.pharmacy_id:
            raise PortalNotFound
        timeline = await self._timeline(context.membership.tenant_id, record)
        status = await self._customer_order_status(context.membership.tenant_id, record)
        picked, received = await self._line_progress(context.membership.tenant_id, order_id)
        return {
            "id": record.order.id,
            "order_number": record.order.order_number,
            "status": status,
            "currency_code": record.order.currency_code,
            "subtotal": record.order.subtotal,
            "grand_total": record.order.grand_total,
            "customer_reference": record.order.customer_reference,
            "created_at": record.order.created_at,
            "submitted_at": record.order.submitted_at,
            "confirmed_at": record.order.confirmed_at,
            "cancelled_at": record.order.cancelled_at,
            "lines": [
                {
                    "product_id": line.product.id,
                    "order_line_id": line.line.id,
                    "product_code": line.product.product_code,
                    "product_name": line.product.commercial_name,
                    "quantity": line.line.requested_quantity,
                    "unit_price": line.line.unit_price,
                    "line_total": line.line.line_subtotal,
                    "shipped": picked.get(line.product.id),
                    "received": received.get(line.product.id),
                }
                for line in record.lines
            ],
            "timeline": timeline,
        }

    async def _line_progress(
        self, tenant_id: UUID, order_id: UUID
    ) -> tuple[dict[UUID, int], dict[UUID, int]]:
        """What was picked, and what was signed for, per product.

        Two separate numbers on purpose. "Ordered 120, picked 120, received
        98" is a conversation about the doorstep; "ordered 120, picked 100"
        is a conversation about the warehouse, and collapsing them into one
        billable figure hides which one it is.

        Cancelled fulfilments and cancelled deliveries are left out: stock
        that came back off the van never reached the pharmacy.
        """
        picked_rows = await self.session.execute(
            select(FulfillmentLine.product_id, func.sum(FulfillmentLine.quantity))
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == FulfillmentLine.tenant_id,
                    Fulfillment.id == FulfillmentLine.fulfillment_id,
                ),
            )
            .where(
                FulfillmentLine.tenant_id == tenant_id,
                Fulfillment.order_id == order_id,
                Fulfillment.status != "cancelled",
            )
            .group_by(FulfillmentLine.product_id)
        )
        received_rows = await self.session.execute(
            select(DeliveryProofLine.product_id, func.sum(DeliveryProofLine.received_quantity))
            .join(
                DeliveryProof,
                and_(
                    DeliveryProof.tenant_id == DeliveryProofLine.tenant_id,
                    DeliveryProof.id == DeliveryProofLine.proof_id,
                ),
            )
            .join(
                Delivery,
                and_(
                    Delivery.tenant_id == DeliveryProof.tenant_id,
                    Delivery.id == DeliveryProof.delivery_id,
                ),
            )
            .where(
                DeliveryProofLine.tenant_id == tenant_id,
                Delivery.order_id == order_id,
                Delivery.status != "cancelled",
            )
            .group_by(DeliveryProofLine.product_id)
        )
        return (
            {pid: int(n or 0) for pid, n in picked_rows.all()},
            {pid: int(n or 0) for pid, n in received_rows.all()},
        )

    async def _customer_order_status(self, tenant_id: UUID, record) -> str:
        if record.order.status == "cancelled":
            return "cancelled"
        if record.order.status == "submitted":
            return "submitted"
        delivery = await self.session.scalar(
            select(Delivery).where(
                Delivery.tenant_id == tenant_id, Delivery.order_id == record.order.id
            )
        )
        if delivery is not None:
            if delivery.status == DeliveryStatus.DELIVERED.value:
                return "delivered"
            if delivery.status == DeliveryStatus.DISPATCHED.value:
                return "dispatched"
            if delivery.status == DeliveryStatus.READY.value:
                return "ready_for_delivery"
        fulfillment = await self.session.scalar(
            select(Fulfillment).where(
                Fulfillment.tenant_id == tenant_id, Fulfillment.order_id == record.order.id
            )
        )
        return "preparing" if fulfillment is not None else "confirmed"

    async def _timeline(self, tenant_id: UUID, record) -> list[dict[str, object]]:
        events: list[PortalTimelineEvent] = []
        if record.order.submitted_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="submitted", label="Order submitted", occurred_at=record.order.submitted_at
                )
            )
        if record.order.confirmed_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="confirmed", label="Order confirmed", occurred_at=record.order.confirmed_at
                )
            )
        fulfillment = await self.session.scalar(
            select(Fulfillment).where(
                Fulfillment.tenant_id == tenant_id, Fulfillment.order_id == record.order.id
            )
        )
        if fulfillment is not None and fulfillment.prepared_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="preparing", label="Preparing", occurred_at=fulfillment.prepared_at
                )
            )
        delivery = await self.session.scalar(
            select(Delivery).where(
                Delivery.tenant_id == tenant_id, Delivery.order_id == record.order.id
            )
        )
        if delivery is not None and delivery.dispatched_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="dispatched", label="Dispatched", occurred_at=delivery.dispatched_at
                )
            )
        if delivery is not None and delivery.delivered_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="delivered", label="Delivered", occurred_at=delivery.delivered_at
                )
            )
        invoice = await self.session.scalar(
            select(Invoice).where(
                Invoice.tenant_id == tenant_id, Invoice.order_id == record.order.id
            )
        )
        if invoice is not None and invoice.issued_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="invoice_issued", label="Invoice issued", occurred_at=invoice.issued_at
                )
            )
            payment_rows = await self.session.execute(
                select(PaymentAllocation.created_at)
                .where(
                    PaymentAllocation.tenant_id == tenant_id,
                    PaymentAllocation.invoice_id == invoice.id,
                )
                .order_by(PaymentAllocation.created_at, PaymentAllocation.id)
            )
            events.extend(
                PortalTimelineEvent(
                    key="payment_recorded", label="Payment recorded", occurred_at=occurred_at
                )
                for (occurred_at,) in payment_rows.all()
            )
        if record.order.cancelled_at is not None:
            events.append(
                PortalTimelineEvent(
                    key="cancelled", label="Order cancelled", occurred_at=record.order.cancelled_at
                )
            )
        return [event.model_dump() for event in sorted(events, key=lambda item: item.occurred_at)]

    def _invoice_read(self, record):
        return {
            "id": record.invoice.id,
            "invoice_number": record.invoice.invoice_number,
            "order_number": record.order.order_number,
            "status": record.invoice.status,
            "currency_code": record.invoice.currency_code,
            "grand_total": record.invoice.grand_total,
            "amount_paid": record.amount_paid,
            "outstanding": record.outstanding,
            "issue_date": record.invoice.issue_date,
            "due_date": record.invoice.due_date,
            "lines": [
                {
                    "product_code": line.product_code_snapshot,
                    "product_name": line.product_name_snapshot,
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "line_total": line.line_total,
                }
                for line in record.lines
            ],
            "payments": [
                {
                    "payment_number": payment.payment_number,
                    "amount": allocation.amount,
                    "created_at": allocation.created_at,
                }
                for allocation, payment in record.allocations
            ],
        }

    async def _portal_notification(
        self,
        context: PortalContext,
        event_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
    ) -> None:
        from app.domains.notifications.service import NotificationService

        await NotificationService(self.session, context.user.id).emit_portal_for_pharmacy(
            tenant_id=context.membership.tenant_id,
            pharmacy_id=context.membership.pharmacy_id,
            event_type=event_type,
            aggregate_type="order",
            aggregate_id=entity_id,
            notification_type=event_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="order",
            entity_id=entity_id,
        )

    @staticmethod
    def _page(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > 100:
            raise PortalValidation("Invalid pagination parameters.")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
