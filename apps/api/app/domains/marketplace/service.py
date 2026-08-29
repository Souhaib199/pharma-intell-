import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Manufacturer, Product
from app.domains.communications.models import CommunicationDelivery
from app.domains.communications.service import CommunicationService
from app.domains.marketplace.models import (
    MarketplaceChannelPolicy,
    MarketplaceConsumer,
    MarketplaceConsumerEmailVerificationToken,
    MarketplaceConsumerSession,
    MarketplaceDelivery,
    MarketplaceDeliveryMode,
    MarketplaceDeliveryStatus,
    MarketplaceNotification,
    MarketplaceOffer,
    MarketplaceOfferStatus,
    MarketplacePharmacySettings,
    MarketplacePrescriptionStatus,
    MarketplaceProductPolicy,
    MarketplaceRecipientStatus,
    MarketplaceRequest,
    MarketplaceRequestRecipient,
    MarketplaceRequestStatus,
    MarketplaceReservation,
    MarketplaceReservationStatus,
)
from app.domains.marketplace.schemas import (
    MarketAvailabilityRead,
    MarketMedicinePage,
    MarketMedicineRead,
    MarketNotificationPage,
    MarketNotificationPreferenceRead,
    MarketNotificationPreferenceUpdate,
    MarketOfferCreate,
    MarketOfferRead,
    MarketplacePharmacySettingsRead,
    MarketplacePharmacySettingsUpdate,
    MarketplaceProductPolicyRead,
    MarketplaceProductPolicyUpdate,
    MarketRegisterRequest,
    MarketRequestCreate,
    MarketRequestPage,
    MarketReservationCreate,
    MarketReservationPage,
    MarketReservationRead,
)
from app.domains.notifications.models import (
    MarketplaceConsumerNotificationPreference,
    NotificationSeverity,
)
from app.domains.notifications.service import NotificationService
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyProduct,
    PharmacyStockOutputType,
)
from app.domains.pharmacy_inventory.schemas import PharmacyStockOutputCreate
from app.domains.pharmacy_inventory.service import PharmacyInventoryService
from app.domains.users.schemas import normalize_email
from app.services.audit import AuditService
from app.services.authentication import hash_session_token
from app.services.email import EmailMessage, EmailProvider, get_email_provider
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService


class MarketplaceNotFound(Exception):
    pass


class MarketplaceConflict(Exception):
    pass


class MarketplaceValidation(Exception):
    pass


DELIVERY_TRANSITIONS: dict[str, frozenset[str]] = {
    MarketplaceDeliveryStatus.CONFIRMED.value: frozenset(
        {
            MarketplaceDeliveryStatus.CONFIRMED.value,
            MarketplaceDeliveryStatus.PREPARING.value,
            MarketplaceDeliveryStatus.CANCELLED.value,
        }
    ),
    MarketplaceDeliveryStatus.PREPARING.value: frozenset(
        {
            MarketplaceDeliveryStatus.PREPARING.value,
            MarketplaceDeliveryStatus.OUT_FOR_DELIVERY.value,
            MarketplaceDeliveryStatus.CANCELLED.value,
        }
    ),
    MarketplaceDeliveryStatus.OUT_FOR_DELIVERY.value: frozenset(
        {
            MarketplaceDeliveryStatus.OUT_FOR_DELIVERY.value,
            MarketplaceDeliveryStatus.DELIVERED.value,
        }
    ),
    MarketplaceDeliveryStatus.DELIVERED.value: frozenset(
        {MarketplaceDeliveryStatus.DELIVERED.value}
    ),
    MarketplaceDeliveryStatus.CANCELLED.value: frozenset(
        {MarketplaceDeliveryStatus.CANCELLED.value}
    ),
}


def is_allowed_delivery_transition(current: str, requested: str) -> bool:
    return requested in DELIVERY_TRANSITIONS.get(current, frozenset())


@dataclass(frozen=True, slots=True)
class MarketplaceContext:
    consumer: MarketplaceConsumer
    session: MarketplaceConsumerSession


class MarketplaceAuthService:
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

    async def register(self, data: MarketRegisterRequest) -> tuple[MarketplaceConsumer, str, str]:
        email = normalize_email(data.email)
        if await self.session.scalar(
            select(MarketplaceConsumer).where(MarketplaceConsumer.normalized_email == email)
        ):
            raise MarketplaceConflict("An account with this email already exists.")
        validate_new_password(data.password, self.settings)
        consumer = MarketplaceConsumer(
            email=data.email.strip(),
            normalized_email=email,
            password_hash=self.passwords.hash_password(data.password),
            first_name=data.first_name.strip(),
            last_name=data.last_name.strip(),
            phone=data.phone.strip() if data.phone else None,
        )
        self.session.add(consumer)
        await self.session.flush()
        verification_token, _ = await self.issue_verification(consumer)
        session_consumer, session_token = await self._create_session(consumer)
        return session_consumer, session_token, verification_token

    async def issue_verification(
        self, consumer: MarketplaceConsumer
    ) -> tuple[str, CommunicationDelivery]:
        now = utc_now()
        await self.session.execute(
            update(MarketplaceConsumerEmailVerificationToken)
            .where(
                MarketplaceConsumerEmailVerificationToken.consumer_id == consumer.id,
                MarketplaceConsumerEmailVerificationToken.used_at.is_(None),
                MarketplaceConsumerEmailVerificationToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        raw_token = secrets.token_urlsafe(32)
        token = MarketplaceConsumerEmailVerificationToken(
            consumer_id=consumer.id,
            token_hash=hash_session_token(raw_token),
            expires_at=now
            + timedelta(seconds=self.settings.consumer_email_verification_ttl_seconds),
        )
        self.session.add(token)
        await self.session.flush()
        delivery = await CommunicationService(self.session).enqueue(
            tenant_id=None,
            recipient_type="marketplace_consumer",
            recipient_id=consumer.id,
            template_key="consumer_email_verification",
            provider=self.email_provider.name,
            deduplication_key=f"marketplace:verification:{token.id}",
        )
        return raw_token, delivery

    async def dispatch_verification(self, consumer: MarketplaceConsumer, raw_token: str) -> None:
        delivery = await self.session.scalar(
            select(CommunicationDelivery)
            .where(
                CommunicationDelivery.recipient_id == consumer.id,
                CommunicationDelivery.template_key == "consumer_email_verification",
                CommunicationDelivery.status == "pending",
            )
            .order_by(CommunicationDelivery.created_at.desc())
        )
        if delivery is None:
            return
        if not self.email_provider.configured:
            await CommunicationService(self.session).mark_failed(delivery, "email_not_configured")
            return
        try:
            await self.email_provider.send(
                EmailMessage(
                    recipient=consumer.email,
                    subject="Verify your Pharma Intelligence account",
                    text_body=(
                        "Verify your Pharma Intelligence account at "
                        f"{self.settings.frontend_public_base_url}/market/verify?token={raw_token}."
                    ),
                )
            )
        except Exception:
            await CommunicationService(self.session).mark_failed(delivery, "provider_failure")
            logging.getLogger(__name__).warning(
                "Email provider failed for marketplace verification"
            )
        else:
            await CommunicationService(self.session).mark_sent(delivery)

    async def verify_email(self, raw_token: str) -> MarketplaceConsumer:
        token = await self.session.scalar(
            select(MarketplaceConsumerEmailVerificationToken)
            .where(
                MarketplaceConsumerEmailVerificationToken.token_hash
                == hash_session_token(raw_token),
                MarketplaceConsumerEmailVerificationToken.used_at.is_(None),
                MarketplaceConsumerEmailVerificationToken.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if token is None or token.expires_at <= utc_now():
            raise MarketplaceNotFound
        consumer = await self.session.scalar(
            select(MarketplaceConsumer)
            .where(MarketplaceConsumer.id == token.consumer_id)
            .with_for_update()
        )
        if consumer is None or consumer.status != "active":
            raise MarketplaceNotFound
        token.used_at = utc_now()
        consumer.email_verification_status = "verified"
        await self.session.flush()
        return consumer

    async def authenticate(
        self, email: str, password: str
    ) -> tuple[MarketplaceConsumer, str] | None:
        consumer = await self.session.scalar(
            select(MarketplaceConsumer).where(
                MarketplaceConsumer.normalized_email == normalize_email(email),
                MarketplaceConsumer.status == "active",
            )
        )
        if consumer is None or not self.passwords.verify_password(password, consumer.password_hash):
            return None
        return await self._create_session(consumer)

    async def resolve_session(self, raw_token: str | None) -> MarketplaceContext | None:
        if not raw_token:
            return None
        session = await self.session.scalar(
            select(MarketplaceConsumerSession).where(
                MarketplaceConsumerSession.token_hash == hash_session_token(raw_token),
                MarketplaceConsumerSession.revoked_at.is_(None),
                MarketplaceConsumerSession.expires_at > utc_now(),
            )
        )
        if session is None:
            return None
        consumer = await self.session.scalar(
            select(MarketplaceConsumer).where(
                MarketplaceConsumer.id == session.consumer_id,
                MarketplaceConsumer.status == "active",
            )
        )
        return MarketplaceContext(consumer, session) if consumer is not None else None

    async def revoke_session(self, raw_token: str | None) -> None:
        if raw_token:
            await self.session.execute(
                update(MarketplaceConsumerSession)
                .where(MarketplaceConsumerSession.token_hash == hash_session_token(raw_token))
                .values(revoked_at=utc_now())
            )

    async def _create_session(
        self, consumer: MarketplaceConsumer
    ) -> tuple[MarketplaceConsumer, str]:
        raw_token = secrets.token_urlsafe(32)
        session = MarketplaceConsumerSession(
            consumer_id=consumer.id,
            token_hash=hash_session_token(raw_token),
            expires_at=utc_now() + timedelta(seconds=self.settings.market_session_ttl_seconds),
        )
        self.session.add(session)
        await self.session.flush()
        return consumer, raw_token


class MarketplaceService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        actor_user_id: UUID | None = None,
        request_id: str = "",
    ) -> None:
        self.session = session
        self.settings = settings
        self.actor_user_id = actor_user_id
        self.request_id = request_id

    async def search_medicines(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        region_code: str | None = None,
        locality: str | None = None,
    ) -> MarketMedicinePage:
        self._page(page, page_size)
        stock = self._stock_subquery()
        statement = (
            select(
                MarketplaceProductPolicy,
                MarketplacePharmacySettings,
                PharmacyProduct,
                Pharmacy,
                Product,
                Manufacturer,
                stock.c.units,
            )
            .join(
                MarketplacePharmacySettings,
                and_(
                    MarketplacePharmacySettings.tenant_id == MarketplaceProductPolicy.tenant_id,
                    MarketplacePharmacySettings.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                ),
            )
            .join(
                PharmacyProduct,
                and_(
                    PharmacyProduct.tenant_id == MarketplaceProductPolicy.tenant_id,
                    PharmacyProduct.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                    PharmacyProduct.id == MarketplaceProductPolicy.pharmacy_product_id,
                ),
            )
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == MarketplaceProductPolicy.tenant_id,
                    Pharmacy.id == MarketplaceProductPolicy.pharmacy_id,
                ),
            )
            .outerjoin(
                Product,
                and_(
                    Product.tenant_id == PharmacyProduct.tenant_id,
                    Product.id == PharmacyProduct.catalog_product_id,
                ),
            )
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.tenant_id == Product.tenant_id,
                    Manufacturer.id == Product.manufacturer_id,
                ),
            )
            .outerjoin(
                stock,
                and_(
                    stock.c.tenant_id == MarketplaceProductPolicy.tenant_id,
                    stock.c.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                    stock.c.pharmacy_product_id == MarketplaceProductPolicy.pharmacy_product_id,
                ),
            )
            .where(
                MarketplaceProductPolicy.active.is_(True),
                MarketplaceProductPolicy.channel_policy
                != MarketplaceChannelPolicy.CONSUMER_CHANNEL_DISABLED.value,
                MarketplacePharmacySettings.enabled.is_(True),
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
                PharmacyProduct.active.is_(True),
            )
        )
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    PharmacyProduct.name.ilike(pattern),
                    Product.commercial_name.ilike(pattern),
                    Product.generic_name.ilike(pattern),
                    Product.strength.ilike(pattern),
                    Product.dosage_form.ilike(pattern),
                    Manufacturer.name.ilike(pattern),
                    Product.barcode_gtin == term,
                )
            )
        if region_code:
            statement = statement.where(Pharmacy.region_code == region_code.strip())
        if locality:
            statement = statement.where(Pharmacy.locality.ilike(f"%{locality.strip()}%"))
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = (
            await self.session.execute(
                statement.order_by(Pharmacy.trade_name, Pharmacy.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        return MarketMedicinePage(
            items=[self._medicine_read(row) for row in rows],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def availability(self, product_id: UUID) -> MarketAvailabilityRead:
        rows = await self._medicine_rows(product_id)
        if not rows:
            raise MarketplaceNotFound
        first = rows[0]
        return MarketAvailabilityRead(
            product_id=product_id,
            name=first[2].name,
            generic_name=first[4].generic_name if first[4] else None,
            strength=first[4].strength if first[4] else None,
            dosage_form=first[4].dosage_form if first[4] else first[2].dosage_form,
            pharmacies=[self._medicine_read(row) for row in rows],
        )

    async def create_request(
        self, context: MarketplaceContext, data: MarketRequestCreate
    ) -> MarketplaceRequest:
        now = utc_now()
        if (
            self.settings.consumer_email_verification_required_for_marketplace
            and context.consumer.email_verification_status != "verified"
        ):
            raise MarketplaceConflict("Verify your email before creating a marketplace request.")
        active = int(
            await self.session.scalar(
                select(func.count(MarketplaceRequest.id)).where(
                    MarketplaceRequest.consumer_id == context.consumer.id,
                    MarketplaceRequest.status.in_(
                        [
                            MarketplaceRequestStatus.OPEN.value,
                            MarketplaceRequestStatus.OFFERED.value,
                            MarketplaceRequestStatus.RESERVED.value,
                        ]
                    ),
                )
            )
            or 0
        )
        if active >= self.settings.market_max_active_requests:
            raise MarketplaceConflict("You have reached the active request limit.")
        recent = await self.session.scalar(
            select(MarketplaceRequest.id)
            .where(
                MarketplaceRequest.consumer_id == context.consumer.id,
                MarketplaceRequest.created_at
                >= now - timedelta(seconds=self.settings.market_request_cooldown_seconds),
            )
            .limit(1)
        )
        if recent:
            raise MarketplaceConflict("Please wait before creating another request.")
        tenant_id = None
        requested_name = data.requested_name or "Medicine request"
        product = None
        if data.catalog_product_id:
            product = await self.session.scalar(
                select(Product).where(
                    Product.id == data.catalog_product_id, Product.status == "active"
                )
            )
            if product is None:
                raise MarketplaceNotFound
            tenant_id = product.tenant_id
            requested_name = product.commercial_name
        request = MarketplaceRequest(
            consumer_id=context.consumer.id,
            tenant_id=tenant_id,
            catalog_product_id=data.catalog_product_id,
            requested_name=requested_name,
            strength=data.strength,
            dosage_form=data.dosage_form,
            requested_quantity=data.requested_quantity,
            region_code=data.region_code,
            locality=data.locality,
            prescription_available=data.prescription_available,
            note=data.note,
        )
        self.session.add(request)
        await self.session.flush()
        recipients = await self._eligible_pharmacies(
            data.catalog_product_id, data.region_code, data.locality
        )
        for recipient_tenant, pharmacy_id in recipients:
            self.session.add(
                MarketplaceRequestRecipient(
                    request_id=request.id, tenant_id=recipient_tenant, pharmacy_id=pharmacy_id
                )
            )
            await self._pharmacy_notice(
                recipient_tenant,
                pharmacy_id,
                "market_request_received",
                request.id,
                "new_market_request",
                "New marketplace request",
                "A consumer request is ready for review.",
            )
        request.status = MarketplaceRequestStatus.OPEN.value
        await self._consumer_notice(
            context.consumer.id,
            "request_received",
            "Request received",
            "Your pharmacy request has been received.",
            request_id=request.id,
        )
        await self.session.flush()
        return request

    async def list_requests(
        self, consumer_id: UUID, *, page: int, page_size: int
    ) -> MarketRequestPage:
        self._page(page, page_size)
        base = select(MarketplaceRequest).where(MarketplaceRequest.consumer_id == consumer_id)
        total = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    base.order_by(MarketplaceRequest.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return MarketRequestPage(items=rows, page=page, page_size=page_size, total=total)

    async def get_request(self, consumer_id: UUID, request_id: UUID) -> MarketplaceRequest:
        request = await self.session.scalar(
            select(MarketplaceRequest).where(
                MarketplaceRequest.id == request_id, MarketplaceRequest.consumer_id == consumer_id
            )
        )
        if request is None:
            raise MarketplaceNotFound
        return request

    async def cancel_request(
        self, context: MarketplaceContext, request_id: UUID
    ) -> MarketplaceRequest:
        request = await self.session.scalar(
            select(MarketplaceRequest)
            .where(
                MarketplaceRequest.id == request_id,
                MarketplaceRequest.consumer_id == context.consumer.id,
            )
            .with_for_update()
        )
        if request is None:
            raise MarketplaceNotFound
        if request.status in {
            MarketplaceRequestStatus.CANCELLED.value,
            MarketplaceRequestStatus.EXPIRED.value,
            MarketplaceRequestStatus.FULFILLED.value,
        }:
            raise MarketplaceConflict("This request is no longer reservable.")
        if request.status in {
            MarketplaceRequestStatus.FULFILLED.value,
            MarketplaceRequestStatus.CANCELLED.value,
        }:
            raise MarketplaceConflict("This request cannot be cancelled.")
        request.status = MarketplaceRequestStatus.CANCELLED.value
        await self.session.execute(
            update(MarketplaceReservation)
            .where(
                MarketplaceReservation.request_id == request.id,
                MarketplaceReservation.consumer_id == context.consumer.id,
                MarketplaceReservation.status.in_(
                    [
                        MarketplaceReservationStatus.PENDING.value,
                        MarketplaceReservationStatus.CONFIRMED.value,
                        MarketplaceReservationStatus.READY.value,
                    ]
                ),
            )
            .values(status=MarketplaceReservationStatus.CANCELLED.value, updated_at=utc_now())
        )
        await self._consumer_notice(
            context.consumer.id,
            "reservation_cancelled",
            "Request cancelled",
            "Your pharmacy request was cancelled.",
            request_id=request.id,
        )
        return request

    async def list_offers(self, consumer_id: UUID, request_id: UUID) -> list[MarketOfferRead]:
        await self.get_request(consumer_id, request_id)
        rows = await self._offer_rows(request_id)
        for offer in [row[0] for row in rows]:
            if (
                offer.status == MarketplaceOfferStatus.AVAILABLE.value
                and offer.valid_until <= utc_now()
            ):
                offer.status = MarketplaceOfferStatus.EXPIRED.value
        return [
            self._offer_read(row)
            for row in rows
            if row[0].status != MarketplaceOfferStatus.UNAVAILABLE.value
        ]

    async def select_offer(
        self,
        context: MarketplaceContext,
        offer_id: UUID,
        data: MarketReservationCreate,
        idempotency_key: str,
    ) -> MarketplaceReservation:
        if not idempotency_key:
            raise MarketplaceValidation("Idempotency-Key is required.")
        if (
            self.settings.consumer_email_verification_required_for_marketplace
            and context.consumer.email_verification_status != "verified"
        ):
            raise MarketplaceConflict("Verify your email before reserving a medicine.")
        existing = await self.session.scalar(
            select(MarketplaceReservation).where(
                MarketplaceReservation.consumer_id == context.consumer.id,
                MarketplaceReservation.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return existing
        offer = await self.session.scalar(
            select(MarketplaceOffer).where(MarketplaceOffer.id == offer_id).with_for_update()
        )
        if offer is None:
            raise MarketplaceNotFound
        request = await self.session.scalar(
            select(MarketplaceRequest)
            .where(
                MarketplaceRequest.id == offer.request_id,
                MarketplaceRequest.consumer_id == context.consumer.id,
            )
            .with_for_update()
        )
        if request is None:
            raise MarketplaceNotFound
        now = utc_now()
        if offer.status != MarketplaceOfferStatus.AVAILABLE.value or offer.valid_until <= now:
            raise MarketplaceConflict("This offer is no longer available.")
        settings = await self._pharmacy_settings(offer.tenant_id, offer.pharmacy_id)
        if data.delivery_mode == MarketplaceDeliveryMode.DELIVERY.value:
            if (
                not settings.delivery_enabled
                or not offer.delivery_enabled
                or not data.delivery_address
                or not data.delivery_city
            ):
                raise MarketplaceValidation(
                    "Delivery requires a selected pharmacy, service area, and address."
                )
        elif not settings.pickup_enabled or not offer.pickup_enabled:
            raise MarketplaceConflict("Pickup is not available for this offer.")
        await self._expire_product_reservations(
            offer.tenant_id, offer.pharmacy_id, offer.pharmacy_product_id, now
        )
        balances = list(
            (
                await self.session.execute(
                    self._usable_balance_query(
                        offer.tenant_id, offer.pharmacy_id, offer.pharmacy_product_id
                    ).with_for_update()
                )
            )
            .scalars()
            .all()
        )
        physical = sum(item.quantity for item in balances)
        reserved = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(MarketplaceReservation.quantity), 0)).where(
                    MarketplaceReservation.tenant_id == offer.tenant_id,
                    MarketplaceReservation.pharmacy_id == offer.pharmacy_id,
                    MarketplaceReservation.pharmacy_product_id == offer.pharmacy_product_id,
                    MarketplaceReservation.status.in_(
                        [
                            MarketplaceReservationStatus.PENDING.value,
                            MarketplaceReservationStatus.CONFIRMED.value,
                            MarketplaceReservationStatus.READY.value,
                        ]
                    ),
                    MarketplaceReservation.expires_at > now,
                )
            )
            or 0
        )
        if (
            request.requested_quantity > offer.available_quantity
            or request.requested_quantity > physical - reserved
        ):
            raise MarketplaceConflict("That medicine is no longer available at this pharmacy.")
        prescription = MarketplacePrescriptionStatus.NOT_REQUIRED.value
        policy = await self.session.scalar(
            select(MarketplaceProductPolicy).where(
                MarketplaceProductPolicy.tenant_id == offer.tenant_id,
                MarketplaceProductPolicy.pharmacy_id == offer.pharmacy_id,
                MarketplaceProductPolicy.pharmacy_product_id == offer.pharmacy_product_id,
            )
        )
        if policy and policy.channel_policy == MarketplaceChannelPolicy.PRESCRIPTION_REQUIRED.value:
            prescription = MarketplacePrescriptionStatus.PENDING_VERIFICATION.value
        reservation = MarketplaceReservation(
            consumer_id=context.consumer.id,
            request_id=request.id,
            offer_id=offer.id,
            tenant_id=offer.tenant_id,
            pharmacy_id=offer.pharmacy_id,
            pharmacy_product_id=offer.pharmacy_product_id,
            quantity=request.requested_quantity,
            prescription_status=prescription,
            delivery_mode=data.delivery_mode.value,
            delivery_address=data.delivery_address
            if data.delivery_mode == MarketplaceDeliveryMode.DELIVERY.value
            else None,
            delivery_city=data.delivery_city
            if data.delivery_mode == MarketplaceDeliveryMode.DELIVERY.value
            else None,
            delivery_region_code=data.delivery_region_code
            if data.delivery_mode == MarketplaceDeliveryMode.DELIVERY.value
            else None,
            idempotency_key=idempotency_key,
            expires_at=now + timedelta(hours=self.settings.market_reservation_ttl_hours),
        )
        self.session.add(reservation)
        offer.status = MarketplaceOfferStatus.SELECTED.value
        request.status = MarketplaceRequestStatus.RESERVED.value
        if data.delivery_mode == MarketplaceDeliveryMode.DELIVERY.value:
            self.session.add(
                MarketplaceDelivery(
                    reservation_id=reservation.id, status=MarketplaceDeliveryStatus.CONFIRMED.value
                )
            )
        await self._consumer_notice(
            context.consumer.id,
            "reservation_confirmed",
            "Reservation requested",
            "Your pharmacy reservation is awaiting confirmation.",
            request_id=request.id,
            reservation_id=reservation.id,
        )
        await self.session.flush()
        return reservation

    async def list_reservations(
        self, consumer_id: UUID, *, page: int, page_size: int
    ) -> MarketReservationPage:
        self._page(page, page_size)
        rows = await self._reservation_rows(consumer_id=consumer_id, page=page, page_size=page_size)
        total = int(
            await self.session.scalar(
                select(func.count(MarketplaceReservation.id)).where(
                    MarketplaceReservation.consumer_id == consumer_id
                )
            )
            or 0
        )
        return MarketReservationPage(
            items=[self._reservation_read(row) for row in rows],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_reservation(
        self, consumer_id: UUID, reservation_id: UUID
    ) -> MarketReservationRead:
        rows = await self._reservation_rows(consumer_id=consumer_id, reservation_id=reservation_id)
        if not rows:
            raise MarketplaceNotFound
        return self._reservation_read(rows[0])

    async def cancel_reservation(
        self, context: MarketplaceContext, reservation_id: UUID
    ) -> MarketplaceReservation:
        reservation = await self.session.scalar(
            select(MarketplaceReservation)
            .where(
                MarketplaceReservation.id == reservation_id,
                MarketplaceReservation.consumer_id == context.consumer.id,
            )
            .with_for_update()
        )
        if reservation is None:
            raise MarketplaceNotFound
        if reservation.status in {
            MarketplaceReservationStatus.FULFILLED.value,
            MarketplaceReservationStatus.CANCELLED.value,
            MarketplaceReservationStatus.EXPIRED.value,
        }:
            raise MarketplaceConflict("This reservation cannot be cancelled.")
        reservation.status = MarketplaceReservationStatus.CANCELLED.value
        request = await self.session.get(MarketplaceRequest, reservation.request_id)
        if request and request.status == MarketplaceRequestStatus.RESERVED.value:
            request.status = MarketplaceRequestStatus.OFFERED.value
        await self._consumer_notice(
            context.consumer.id,
            "reservation_cancelled",
            "Reservation cancelled",
            "Your reservation was cancelled.",
            request_id=reservation.request_id,
            reservation_id=reservation.id,
        )
        await self._pharmacy_notice(
            reservation.tenant_id,
            reservation.pharmacy_id,
            "market_reservation_cancelled",
            reservation.id,
            "reservation_cancelled",
            "Marketplace reservation cancelled",
            "A consumer marketplace reservation was cancelled.",
        )
        return reservation

    async def list_notifications(
        self, consumer_id: UUID, *, page: int, page_size: int
    ) -> MarketNotificationPage:
        self._page(page, page_size)
        base = select(MarketplaceNotification).where(
            MarketplaceNotification.consumer_id == consumer_id
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        unread = int(
            await self.session.scalar(
                select(func.count()).where(
                    MarketplaceNotification.consumer_id == consumer_id,
                    MarketplaceNotification.read_at.is_(None),
                )
            )
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    base.order_by(MarketplaceNotification.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return MarketNotificationPage(
            items=rows,
            page=page,
            page_size=page_size,
            total=total,
            unread_count=unread,
        )

    async def mark_notification_read(self, consumer_id: UUID, notification_id: UUID) -> None:
        result = await self.session.execute(
            update(MarketplaceNotification)
            .where(
                MarketplaceNotification.id == notification_id,
                MarketplaceNotification.consumer_id == consumer_id,
            )
            .values(read_at=utc_now())
        )
        if not result.rowcount:
            raise MarketplaceNotFound

    async def set_notification_preference(
        self, consumer_id: UUID, data: MarketNotificationPreferenceUpdate
    ) -> MarketNotificationPreferenceRead:
        preference = await self.session.scalar(
            select(MarketplaceConsumerNotificationPreference).where(
                MarketplaceConsumerNotificationPreference.consumer_id == consumer_id,
                MarketplaceConsumerNotificationPreference.notification_type
                == data.notification_type,
                MarketplaceConsumerNotificationPreference.channel == data.channel,
            )
        )
        if preference is None:
            preference = MarketplaceConsumerNotificationPreference(
                consumer_id=consumer_id,
                notification_type=data.notification_type,
                channel=data.channel,
                enabled=data.enabled,
            )
            self.session.add(preference)
        else:
            preference.enabled = data.enabled
        await self.session.flush()
        return MarketNotificationPreferenceRead.model_validate(preference)

    async def pharmacy_settings(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> MarketplacePharmacySettingsRead:
        settings = await self._pharmacy_settings(tenant_id, pharmacy_id)
        pharmacy = await self._pharmacy(tenant_id, pharmacy_id)
        return MarketplacePharmacySettingsRead(
            pharmacy_id=pharmacy.id,
            pharmacy_name=pharmacy.trade_name or pharmacy.legal_name,
            **{
                field: getattr(settings, field)
                for field in (
                    "enabled",
                    "display_name",
                    "public_address",
                    "public_phone",
                    "pickup_enabled",
                    "delivery_enabled",
                    "delivery_service_areas",
                    "min_delivery_amount",
                    "delivery_fee",
                )
            },
        )

    async def list_internal_pharmacies(
        self, tenant_id: UUID
    ) -> list[MarketplacePharmacySettingsRead]:
        rows = (
            await self.session.execute(
                select(Pharmacy, MarketplacePharmacySettings)
                .outerjoin(
                    MarketplacePharmacySettings,
                    and_(
                        MarketplacePharmacySettings.tenant_id == Pharmacy.tenant_id,
                        MarketplacePharmacySettings.pharmacy_id == Pharmacy.id,
                    ),
                )
                .where(Pharmacy.tenant_id == tenant_id)
                .order_by(Pharmacy.trade_name, Pharmacy.id)
            )
        ).all()
        result = []
        for pharmacy, settings in rows:
            result.append(
                MarketplacePharmacySettingsRead(
                    pharmacy_id=pharmacy.id,
                    pharmacy_name=pharmacy.trade_name or pharmacy.legal_name,
                    enabled=settings.enabled if settings else False,
                    display_name=settings.display_name if settings else None,
                    public_address=settings.public_address if settings else None,
                    public_phone=settings.public_phone if settings else None,
                    pickup_enabled=settings.pickup_enabled if settings else True,
                    delivery_enabled=settings.delivery_enabled if settings else False,
                    delivery_service_areas=settings.delivery_service_areas if settings else None,
                    min_delivery_amount=settings.min_delivery_amount if settings else Decimal("0"),
                    delivery_fee=settings.delivery_fee if settings else Decimal("0"),
                )
            )
        return result

    async def update_pharmacy_settings(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        user_id: UUID,
        data: MarketplacePharmacySettingsUpdate,
    ) -> MarketplacePharmacySettingsRead:
        settings = await self._pharmacy_settings(tenant_id, pharmacy_id)
        for field in data.model_fields:
            value = getattr(data, field)
            if isinstance(value, str):
                value = value.strip() or None
            setattr(settings, field, value)
        settings.updated_by_actor_id = user_id
        await self.session.flush()
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action_code=AuditActionCode.MARKETPLACE_SETTINGS_UPDATED,
            target_type="marketplace_pharmacy_settings",
            target_id=settings.id,
            request_id=self.request_id,
        )
        return await self.pharmacy_settings(tenant_id, pharmacy_id)

    async def pharmacy_policies(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> list[MarketplaceProductPolicyRead]:
        rows = (
            await self.session.execute(
                select(MarketplaceProductPolicy, PharmacyProduct)
                .join(
                    PharmacyProduct,
                    and_(
                        PharmacyProduct.tenant_id == MarketplaceProductPolicy.tenant_id,
                        PharmacyProduct.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                        PharmacyProduct.id == MarketplaceProductPolicy.pharmacy_product_id,
                    ),
                )
                .where(
                    MarketplaceProductPolicy.tenant_id == tenant_id,
                    MarketplaceProductPolicy.pharmacy_id == pharmacy_id,
                )
                .order_by(PharmacyProduct.name)
            )
        ).all()
        return [
            MarketplaceProductPolicyRead(
                id=policy.id,
                pharmacy_product_id=policy.pharmacy_product_id,
                product_name=product.name,
                channel_policy=policy.channel_policy,
                retail_price=policy.retail_price,
                currency_code=policy.currency_code,
                active=policy.active,
            )
            for policy, product in rows
        ]

    async def upsert_pharmacy_policy(
        self, tenant_id: UUID, pharmacy_id: UUID, data: MarketplaceProductPolicyUpdate
    ) -> MarketplaceProductPolicyRead:
        product = await self.session.scalar(
            select(PharmacyProduct).where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.id == data.pharmacy_product_id,
            )
        )
        if product is None:
            raise MarketplaceNotFound
        policy = await self.session.scalar(
            select(MarketplaceProductPolicy).where(
                MarketplaceProductPolicy.tenant_id == tenant_id,
                MarketplaceProductPolicy.pharmacy_id == pharmacy_id,
                MarketplaceProductPolicy.pharmacy_product_id == data.pharmacy_product_id,
            )
        )
        if policy is None:
            policy = MarketplaceProductPolicy(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=data.pharmacy_product_id,
            )
            self.session.add(policy)
        policy.channel_policy = data.channel_policy.value
        policy.retail_price = data.retail_price
        policy.currency_code = data.currency_code.upper()
        policy.active = data.active
        await self.session.flush()
        if self.actor_user_id is not None:
            await AuditService(self.session).record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=AuditActionCode.MARKETPLACE_POLICY_UPDATED,
                target_type="marketplace_product_policy",
                target_id=policy.id,
                request_id=self.request_id,
            )
        return MarketplaceProductPolicyRead(
            id=policy.id,
            pharmacy_product_id=policy.pharmacy_product_id,
            product_name=product.name,
            channel_policy=policy.channel_policy,
            retail_price=policy.retail_price,
            currency_code=policy.currency_code,
            active=policy.active,
        )

    async def pharmacy_requests(
        self, tenant_id: UUID, pharmacy_id: UUID, *, page: int, page_size: int
    ) -> list[MarketplaceRequest]:
        self._page(page, page_size)
        return list(
            (
                await self.session.scalars(
                    select(MarketplaceRequest)
                    .join(
                        MarketplaceRequestRecipient,
                        MarketplaceRequestRecipient.request_id == MarketplaceRequest.id,
                    )
                    .where(
                        MarketplaceRequestRecipient.tenant_id == tenant_id,
                        MarketplaceRequestRecipient.pharmacy_id == pharmacy_id,
                        MarketplaceRequestRecipient.status
                        != MarketplaceRecipientStatus.CLOSED.value,
                        MarketplaceRequest.status.in_(
                            [
                                MarketplaceRequestStatus.OPEN.value,
                                MarketplaceRequestStatus.OFFERED.value,
                            ]
                        ),
                    )
                    .order_by(MarketplaceRequest.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )

    async def create_offer(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        portal_user_id: UUID,
        request_id: UUID,
        data: MarketOfferCreate,
    ) -> MarketplaceOffer:
        recipient = await self.session.scalar(
            select(MarketplaceRequestRecipient).where(
                MarketplaceRequestRecipient.request_id == request_id,
                MarketplaceRequestRecipient.tenant_id == tenant_id,
                MarketplaceRequestRecipient.pharmacy_id == pharmacy_id,
            )
        )
        if recipient is None:
            raise MarketplaceNotFound
        settings = await self._pharmacy_settings(tenant_id, pharmacy_id)
        if not settings.enabled:
            raise MarketplaceNotFound
        product = await self.session.scalar(
            select(PharmacyProduct).where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.id == data.pharmacy_product_id,
                PharmacyProduct.active.is_(True),
            )
        )
        if product is None:
            raise MarketplaceNotFound
        policy = await self.session.scalar(
            select(MarketplaceProductPolicy).where(
                MarketplaceProductPolicy.tenant_id == tenant_id,
                MarketplaceProductPolicy.pharmacy_id == pharmacy_id,
                MarketplaceProductPolicy.pharmacy_product_id == product.id,
                MarketplaceProductPolicy.active.is_(True),
            )
        )
        if (
            policy is None
            or policy.channel_policy == MarketplaceChannelPolicy.CONSUMER_CHANNEL_DISABLED.value
        ):
            raise MarketplaceConflict("This product is not enabled for marketplace requests.")
        existing = await self.session.scalar(
            select(MarketplaceOffer).where(
                MarketplaceOffer.request_id == request_id,
                MarketplaceOffer.tenant_id == tenant_id,
                MarketplaceOffer.pharmacy_id == pharmacy_id,
            )
        )
        offer = existing or MarketplaceOffer(
            request_id=request_id,
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            pharmacy_product_id=product.id,
            created_by_portal_user_id=portal_user_id,
        )
        offer.status = (
            MarketplaceOfferStatus.AVAILABLE.value
            if data.available_to_fulfill
            else MarketplaceOfferStatus.UNAVAILABLE.value
        )
        offer.available_quantity = data.available_quantity
        offer.retail_price = data.retail_price
        offer.currency_code = data.currency_code.upper()
        offer.pickup_enabled = data.pickup_enabled
        offer.delivery_enabled = data.delivery_enabled
        offer.valid_until = data.valid_until or utc_now() + timedelta(
            hours=self.settings.market_offer_ttl_hours
        )
        self.session.add(offer)
        recipient.status = MarketplaceRecipientStatus.RESPONDED.value
        request = await self.session.get(MarketplaceRequest, request_id)
        if request and offer.status == MarketplaceOfferStatus.AVAILABLE.value:
            request.status = MarketplaceRequestStatus.OFFERED.value
            await self._consumer_notice(
                request.consumer_id,
                "offer_available",
                "A pharmacy responded",
                "Your pharmacy request has an update.",
                request_id=request.id,
            )
            await self._pharmacy_notice(
                tenant_id,
                offer.pharmacy_id,
                "market_offer_selected",
                request.id,
                "offer_response",
                "Marketplace response recorded",
                "Your pharmacy response was recorded for a marketplace request.",
            )
        await self.session.flush()
        if self.actor_user_id is not None:
            await AuditService(self.session).record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=AuditActionCode.MARKETPLACE_OFFER_CREATED,
                target_type="marketplace_offer",
                target_id=offer.id,
                request_id=self.request_id,
            )
        return offer

    async def pharmacy_reservations(
        self, tenant_id: UUID, pharmacy_id: UUID, *, page: int, page_size: int
    ) -> list[MarketReservationRead]:
        self._page(page, page_size)
        rows = await self._reservation_rows(
            tenant_id=tenant_id, pharmacy_id=pharmacy_id, page=page, page_size=page_size
        )
        return [self._reservation_read(row) for row in rows]

    async def confirm_reservation(
        self, tenant_id: UUID, pharmacy_id: UUID, reservation_id: UUID
    ) -> MarketplaceReservation:
        reservation = await self._pharmacy_reservation(
            tenant_id, pharmacy_id, reservation_id, lock=True
        )
        if reservation.status != MarketplaceReservationStatus.PENDING.value:
            raise MarketplaceConflict("This reservation is no longer awaiting confirmation.")
        if reservation.expires_at <= utc_now():
            reservation.status = MarketplaceReservationStatus.EXPIRED.value
            raise MarketplaceConflict("This reservation has expired.")
        if (
            reservation.prescription_status
            == MarketplacePrescriptionStatus.PENDING_VERIFICATION.value
        ):
            raise MarketplaceConflict(
                "This medicine requires pharmacist prescription verification before fulfillment."
            )
        reservation.status = MarketplaceReservationStatus.CONFIRMED.value
        request = await self.session.get(MarketplaceRequest, reservation.request_id)
        if request:
            request.status = MarketplaceRequestStatus.RESERVED.value
        await self._consumer_notice(
            reservation.consumer_id,
            "reservation_confirmed",
            "Reservation confirmed",
            "Your pharmacy reservation was confirmed.",
            request_id=reservation.request_id,
            reservation_id=reservation.id,
        )
        await self._pharmacy_notice(
            tenant_id,
            pharmacy_id,
            "market_reservation_confirmed",
            reservation.id,
            "reservation_confirmed",
            "Marketplace reservation confirmed",
            "A consumer reservation is ready for fulfillment.",
        )
        return reservation

    async def verify_prescription(
        self, tenant_id: UUID, pharmacy_id: UUID, reservation_id: UUID, approved: bool
    ) -> MarketplaceReservation:
        reservation = await self._pharmacy_reservation(
            tenant_id, pharmacy_id, reservation_id, lock=True
        )
        if reservation.prescription_status not in {
            MarketplacePrescriptionStatus.PENDING_VERIFICATION.value,
            MarketplacePrescriptionStatus.REJECTED.value,
        }:
            raise MarketplaceConflict("This reservation does not require prescription review.")
        reservation.prescription_status = (
            MarketplacePrescriptionStatus.VERIFIED.value
            if approved
            else MarketplacePrescriptionStatus.REJECTED.value
        )
        if not approved:
            reservation.status = MarketplaceReservationStatus.CANCELLED.value
        await self.session.flush()
        return reservation

    async def set_reservation_ready(
        self, tenant_id: UUID, pharmacy_id: UUID, reservation_id: UUID
    ) -> MarketplaceReservation:
        reservation = await self._pharmacy_reservation(
            tenant_id, pharmacy_id, reservation_id, lock=True
        )
        if reservation.status != MarketplaceReservationStatus.CONFIRMED.value:
            raise MarketplaceConflict("Only confirmed reservations can be made ready.")
        reservation.status = MarketplaceReservationStatus.READY.value
        await self._consumer_notice(
            reservation.consumer_id,
            "reservation_ready",
            "Reservation ready",
            "Your pharmacy reservation is ready for the selected fulfillment method.",
            request_id=reservation.request_id,
            reservation_id=reservation.id,
        )
        return reservation

    async def set_delivery_status(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        reservation_id: UUID,
        status: MarketplaceDeliveryStatus,
    ) -> MarketplaceReservation:
        reservation = await self._pharmacy_reservation(
            tenant_id, pharmacy_id, reservation_id, lock=True
        )
        if reservation.delivery_mode != MarketplaceDeliveryMode.DELIVERY.value:
            raise MarketplaceConflict("This reservation uses pickup.")
        delivery = await self.session.scalar(
            select(MarketplaceDelivery)
            .where(MarketplaceDelivery.reservation_id == reservation.id)
            .with_for_update()
        )
        if delivery is None:
            raise MarketplaceNotFound
        previous_status = delivery.status
        if not is_allowed_delivery_transition(previous_status, status.value):
            raise MarketplaceConflict("This delivery status transition is not allowed.")
        delivery.status = status.value
        if status == MarketplaceDeliveryStatus.DELIVERED:
            delivery.delivered_at = utc_now()
            reservation.status = MarketplaceReservationStatus.READY.value
            await self._consumer_notice(
                reservation.consumer_id,
                "delivery_out",
                "Delivery update",
                "Your pharmacy delivery has an update.",
                request_id=reservation.request_id,
                reservation_id=reservation.id,
            )
        await self._pharmacy_notice(
            tenant_id,
            pharmacy_id,
            "market_delivery_status_updated",
            reservation.id,
            "delivery_status_updated",
            "Marketplace delivery updated",
            "A marketplace delivery status was updated.",
            event_key_suffix=status.value,
        )
        if self.actor_user_id is not None:
            await AuditService(self.session).record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=AuditActionCode.MARKETPLACE_DELIVERY_STATUS_UPDATED,
                target_type="marketplace_delivery",
                target_id=delivery.id,
                request_id=self.request_id,
            )
        return reservation

    async def fulfill_reservation(
        self, tenant_id: UUID, pharmacy_id: UUID, reservation_id: UUID
    ) -> MarketplaceReservation:
        reservation = await self._pharmacy_reservation(
            tenant_id, pharmacy_id, reservation_id, lock=True
        )
        if reservation.status == MarketplaceReservationStatus.FULFILLED.value:
            return reservation
        if reservation.status not in {
            MarketplaceReservationStatus.READY.value,
            MarketplaceReservationStatus.CONFIRMED.value,
        }:
            raise MarketplaceConflict("This reservation is not ready for fulfillment.")
        if (
            reservation.prescription_status
            == MarketplacePrescriptionStatus.PENDING_VERIFICATION.value
        ):
            raise MarketplaceConflict(
                "This medicine requires pharmacist prescription verification before fulfillment."
            )
        inventory = PharmacyInventoryService(
            self.session, self.actor_user_id or uuid4(), self.request_id
        )
        operation_id = uuid4()
        movement_ids = await inventory.output_stock(
            tenant_id,
            pharmacy_id,
            PharmacyStockOutputCreate(
                product_id=reservation.pharmacy_product_id,
                quantity=reservation.quantity,
                output_type=PharmacyStockOutputType.SALE.value,
                reason="Consumer marketplace fulfillment",
                reference=f"marketplace:{operation_id}",
            ),
        )
        reservation.status = MarketplaceReservationStatus.FULFILLED.value
        reservation.sale_movement_id = movement_ids[0]
        reservation.fulfillment_operation_id = operation_id
        reservation.fulfilled_at = utc_now()
        if self.actor_user_id is not None:
            await AuditService(self.session).record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=AuditActionCode.MARKETPLACE_RESERVATION_FULFILLED,
                target_type="marketplace_reservation",
                target_id=reservation.id,
                request_id=self.request_id,
            )
        request = await self.session.get(MarketplaceRequest, reservation.request_id)
        if request:
            request.status = MarketplaceRequestStatus.FULFILLED.value
        await self._consumer_notice(
            reservation.consumer_id,
            "fulfilled",
            "Reservation fulfilled",
            "Your pharmacy reservation was fulfilled.",
            request_id=reservation.request_id,
            reservation_id=reservation.id,
        )
        return reservation

    async def _pharmacy_reservation(
        self, tenant_id: UUID, pharmacy_id: UUID, reservation_id: UUID, *, lock: bool = False
    ) -> MarketplaceReservation:
        statement = select(MarketplaceReservation).where(
            MarketplaceReservation.id == reservation_id,
            MarketplaceReservation.tenant_id == tenant_id,
            MarketplaceReservation.pharmacy_id == pharmacy_id,
        )
        if lock:
            statement = statement.with_for_update()
        result = await self.session.scalar(statement)
        if result is None:
            raise MarketplaceNotFound
        return result

    async def _eligible_pharmacies(
        self, catalog_product_id: UUID | None, region_code: str | None, locality: str | None
    ) -> list[tuple[UUID, UUID]]:
        statement = (
            select(MarketplacePharmacySettings.tenant_id, MarketplacePharmacySettings.pharmacy_id)
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == MarketplacePharmacySettings.tenant_id,
                    Pharmacy.id == MarketplacePharmacySettings.pharmacy_id,
                ),
            )
            .where(
                MarketplacePharmacySettings.enabled.is_(True),
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
            )
        )
        if region_code:
            statement = statement.where(Pharmacy.region_code == region_code.strip())
        if locality:
            statement = statement.where(Pharmacy.locality.ilike(f"%{locality.strip()}%"))
        if catalog_product_id:
            statement = (
                statement.join(
                    MarketplaceProductPolicy,
                    and_(
                        MarketplaceProductPolicy.tenant_id == MarketplacePharmacySettings.tenant_id,
                        MarketplaceProductPolicy.pharmacy_id
                        == MarketplacePharmacySettings.pharmacy_id,
                    ),
                )
                .join(
                    PharmacyProduct,
                    and_(
                        PharmacyProduct.tenant_id == MarketplaceProductPolicy.tenant_id,
                        PharmacyProduct.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                        PharmacyProduct.id == MarketplaceProductPolicy.pharmacy_product_id,
                    ),
                )
                .where(
                    PharmacyProduct.catalog_product_id == catalog_product_id,
                    MarketplaceProductPolicy.active.is_(True),
                    MarketplaceProductPolicy.channel_policy
                    != MarketplaceChannelPolicy.CONSUMER_CHANNEL_DISABLED.value,
                )
            )
        return list((await self.session.execute(statement)).all())

    async def _consumer_notice(
        self,
        consumer_id: UUID,
        notification_type: str,
        title: str,
        message: str,
        *,
        request_id: UUID | None = None,
        reservation_id: UUID | None = None,
    ) -> None:
        preference = await self.session.scalar(
            select(MarketplaceConsumerNotificationPreference.enabled).where(
                MarketplaceConsumerNotificationPreference.consumer_id == consumer_id,
                MarketplaceConsumerNotificationPreference.notification_type == notification_type,
                MarketplaceConsumerNotificationPreference.channel == "in_app",
            )
        )
        if preference is False:
            return
        self.session.add(
            MarketplaceNotification(
                consumer_id=consumer_id,
                notification_type=notification_type,
                title=title,
                message=message,
                request_id=request_id,
                reservation_id=reservation_id,
            )
        )

    async def _pharmacy_notice(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        event_type: str,
        aggregate_id: UUID,
        notification_type: str,
        title: str,
        message: str,
        *,
        event_key_suffix: str | None = None,
    ) -> None:
        await NotificationService(
            self.session, self.actor_user_id or uuid4()
        ).emit_portal_for_pharmacy(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            event_type=event_type,
            aggregate_type="marketplace",
            aggregate_id=aggregate_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=NotificationSeverity.INFO,
            entity_type="marketplace",
            entity_id=aggregate_id,
            event_key_suffix=event_key_suffix,
        )

    async def _pharmacy_settings(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> MarketplacePharmacySettings:
        settings = await self.session.scalar(
            select(MarketplacePharmacySettings).where(
                MarketplacePharmacySettings.tenant_id == tenant_id,
                MarketplacePharmacySettings.pharmacy_id == pharmacy_id,
            )
        )
        if settings is None:
            settings = MarketplacePharmacySettings(tenant_id=tenant_id, pharmacy_id=pharmacy_id)
            self.session.add(settings)
            await self.session.flush()
        return settings

    async def _pharmacy(self, tenant_id: UUID, pharmacy_id: UUID) -> Pharmacy:
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise MarketplaceNotFound
        return pharmacy

    def _stock_subquery(self):
        active_reservations = (
            select(func.coalesce(func.sum(MarketplaceReservation.quantity), 0))
            .where(
                MarketplaceReservation.tenant_id == PharmacyInventoryBalance.tenant_id,
                MarketplaceReservation.pharmacy_id == PharmacyInventoryBalance.pharmacy_id,
                MarketplaceReservation.pharmacy_product_id
                == PharmacyInventoryBalance.pharmacy_product_id,
                MarketplaceReservation.status.in_(
                    [
                        MarketplaceReservationStatus.PENDING.value,
                        MarketplaceReservationStatus.CONFIRMED.value,
                        MarketplaceReservationStatus.READY.value,
                    ]
                ),
                MarketplaceReservation.expires_at > utc_now(),
            )
            .correlate(PharmacyInventoryBalance)
            .scalar_subquery()
        )
        return (
            select(
                PharmacyInventoryBalance.tenant_id,
                PharmacyInventoryBalance.pharmacy_id,
                PharmacyInventoryBalance.pharmacy_product_id,
                func.greatest(
                    func.sum(PharmacyInventoryBalance.quantity) - active_reservations, 0
                ).label("units"),
            )
            .join(
                PharmacyInventoryBatch,
                and_(
                    PharmacyInventoryBatch.tenant_id == PharmacyInventoryBalance.tenant_id,
                    PharmacyInventoryBatch.pharmacy_id == PharmacyInventoryBalance.pharmacy_id,
                    PharmacyInventoryBatch.id == PharmacyInventoryBalance.batch_id,
                    PharmacyInventoryBatch.pharmacy_product_id
                    == PharmacyInventoryBalance.pharmacy_product_id,
                ),
            )
            .where(
                PharmacyInventoryBalance.quantity > 0,
                PharmacyInventoryBatch.expiry_date >= utc_now().date(),
                PharmacyInventoryBatch.disposed_at.is_(None),
            )
            .group_by(
                PharmacyInventoryBalance.tenant_id,
                PharmacyInventoryBalance.pharmacy_id,
                PharmacyInventoryBalance.pharmacy_product_id,
            )
            .subquery()
        )

    def _usable_balance_query(self, tenant_id: UUID, pharmacy_id: UUID, pharmacy_product_id: UUID):
        return (
            select(PharmacyInventoryBalance)
            .join(
                PharmacyInventoryBatch,
                and_(
                    PharmacyInventoryBatch.tenant_id == PharmacyInventoryBalance.tenant_id,
                    PharmacyInventoryBatch.pharmacy_id == PharmacyInventoryBalance.pharmacy_id,
                    PharmacyInventoryBatch.id == PharmacyInventoryBalance.batch_id,
                    PharmacyInventoryBatch.pharmacy_product_id
                    == PharmacyInventoryBalance.pharmacy_product_id,
                ),
            )
            .where(
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                PharmacyInventoryBalance.pharmacy_product_id == pharmacy_product_id,
                PharmacyInventoryBalance.quantity > 0,
                PharmacyInventoryBatch.expiry_date >= utc_now().date(),
                PharmacyInventoryBatch.disposed_at.is_(None),
            )
            .order_by(PharmacyInventoryBatch.expiry_date, PharmacyInventoryBatch.id)
        )

    async def _medicine_rows(self, product_id: UUID):
        stock = self._stock_subquery()
        statement = (
            select(
                MarketplaceProductPolicy,
                MarketplacePharmacySettings,
                PharmacyProduct,
                Pharmacy,
                Product,
                Manufacturer,
                stock.c.units,
            )
            .join(
                MarketplacePharmacySettings,
                and_(
                    MarketplacePharmacySettings.tenant_id == MarketplaceProductPolicy.tenant_id,
                    MarketplacePharmacySettings.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                ),
            )
            .join(
                PharmacyProduct,
                and_(
                    PharmacyProduct.tenant_id == MarketplaceProductPolicy.tenant_id,
                    PharmacyProduct.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                    PharmacyProduct.id == MarketplaceProductPolicy.pharmacy_product_id,
                ),
            )
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == MarketplaceProductPolicy.tenant_id,
                    Pharmacy.id == MarketplaceProductPolicy.pharmacy_id,
                ),
            )
            .outerjoin(
                Product,
                and_(
                    Product.tenant_id == PharmacyProduct.tenant_id,
                    Product.id == PharmacyProduct.catalog_product_id,
                ),
            )
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.tenant_id == Product.tenant_id,
                    Manufacturer.id == Product.manufacturer_id,
                ),
            )
            .outerjoin(
                stock,
                and_(
                    stock.c.tenant_id == MarketplaceProductPolicy.tenant_id,
                    stock.c.pharmacy_id == MarketplaceProductPolicy.pharmacy_id,
                    stock.c.pharmacy_product_id == MarketplaceProductPolicy.pharmacy_product_id,
                ),
            )
            .where(
                MarketplaceProductPolicy.active.is_(True),
                MarketplaceProductPolicy.channel_policy
                != MarketplaceChannelPolicy.CONSUMER_CHANNEL_DISABLED.value,
                MarketplacePharmacySettings.enabled.is_(True),
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
                PharmacyProduct.active.is_(True),
                or_(
                    PharmacyProduct.id == product_id,
                    PharmacyProduct.catalog_product_id == product_id,
                ),
            )
        )
        return list((await self.session.execute(statement)).all())

    async def _offer_rows(self, request_id: UUID):
        return list(
            (
                await self.session.execute(
                    select(MarketplaceOffer, Pharmacy, MarketplacePharmacySettings)
                    .join(
                        Pharmacy,
                        and_(
                            Pharmacy.tenant_id == MarketplaceOffer.tenant_id,
                            Pharmacy.id == MarketplaceOffer.pharmacy_id,
                        ),
                    )
                    .join(
                        MarketplacePharmacySettings,
                        and_(
                            MarketplacePharmacySettings.tenant_id == MarketplaceOffer.tenant_id,
                            MarketplacePharmacySettings.pharmacy_id == MarketplaceOffer.pharmacy_id,
                        ),
                    )
                    .where(MarketplaceOffer.request_id == request_id)
                )
            ).all()
        )

    async def _reservation_rows(
        self,
        *,
        consumer_id: UUID | None = None,
        tenant_id: UUID | None = None,
        pharmacy_id: UUID | None = None,
        reservation_id: UUID | None = None,
        page: int | None = None,
        page_size: int | None = None,
    ):
        statement = (
            select(MarketplaceReservation, Pharmacy, MarketplaceOffer, MarketplaceDelivery)
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == MarketplaceReservation.tenant_id,
                    Pharmacy.id == MarketplaceReservation.pharmacy_id,
                ),
            )
            .join(MarketplaceOffer, MarketplaceOffer.id == MarketplaceReservation.offer_id)
            .outerjoin(
                MarketplaceDelivery, MarketplaceDelivery.reservation_id == MarketplaceReservation.id
            )
        )
        if consumer_id:
            statement = statement.where(MarketplaceReservation.consumer_id == consumer_id)
        if tenant_id:
            statement = statement.where(MarketplaceReservation.tenant_id == tenant_id)
        if pharmacy_id:
            statement = statement.where(MarketplaceReservation.pharmacy_id == pharmacy_id)
        if reservation_id:
            statement = statement.where(MarketplaceReservation.id == reservation_id)
        statement = statement.order_by(MarketplaceReservation.created_at.desc())
        if page is not None and page_size is not None:
            statement = statement.offset((page - 1) * page_size).limit(page_size)
        return list((await self.session.execute(statement)).all())

    def _medicine_read(self, row) -> MarketMedicineRead:
        policy, settings, pharmacy_product, pharmacy, product, manufacturer, units = row
        return MarketMedicineRead(
            id=product.id if product else pharmacy_product.id,
            pharmacy_product_id=pharmacy_product.id,
            name=product.commercial_name if product else pharmacy_product.name,
            generic_name=product.generic_name if product else None,
            strength=product.strength if product else None,
            dosage_form=product.dosage_form if product else pharmacy_product.dosage_form,
            presentation=product.presentation if product else pharmacy_product.pack_size,
            manufacturer_name=manufacturer.name if manufacturer else pharmacy_product.manufacturer,
            pharmacy_id=pharmacy.id,
            pharmacy_name=settings.display_name or pharmacy.trade_name or pharmacy.legal_name,
            country_code=pharmacy.country_code,
            region_name=pharmacy.region_name,
            locality=pharmacy.locality,
            public_address=settings.public_address,
            public_phone=settings.public_phone,
            availability="available" if int(units or 0) > 0 else "unavailable",
            pickup_supported=bool(
                settings.pickup_enabled
                and policy.channel_policy != MarketplaceChannelPolicy.INFORMATION_ONLY.value
            ),
            delivery_supported=bool(settings.delivery_enabled),
            channel_policy=policy.channel_policy,
            retail_price=policy.retail_price,
            currency_code=policy.currency_code,
        )

    def _offer_read(self, row) -> MarketOfferRead:
        offer, pharmacy, settings = row
        return MarketOfferRead(
            id=offer.id,
            request_id=offer.request_id,
            pharmacy_id=offer.pharmacy_id,
            pharmacy_product_id=offer.pharmacy_product_id,
            pharmacy_name=pharmacy.trade_name or pharmacy.legal_name,
            region_name=pharmacy.region_name,
            locality=pharmacy.locality,
            public_address=settings.public_address,
            status=offer.status,
            available_quantity=offer.available_quantity,
            retail_price=offer.retail_price,
            currency_code=offer.currency_code,
            pickup_enabled=offer.pickup_enabled,
            delivery_enabled=offer.delivery_enabled,
            valid_until=offer.valid_until,
        )

    def _reservation_read(self, row):
        reservation, pharmacy, offer, delivery = row
        return {
            "id": reservation.id,
            "request_id": reservation.request_id,
            "offer_id": reservation.offer_id,
            "pharmacy_id": reservation.pharmacy_id,
            "pharmacy_name": pharmacy.trade_name or pharmacy.legal_name,
            "pharmacy_product_id": reservation.pharmacy_product_id,
            "quantity": reservation.quantity,
            "status": reservation.status,
            "prescription_status": reservation.prescription_status,
            "delivery_mode": reservation.delivery_mode,
            "delivery_address": reservation.delivery_address,
            "delivery_city": reservation.delivery_city,
            "delivery_region_code": reservation.delivery_region_code,
            "expires_at": reservation.expires_at,
            "fulfilled_at": reservation.fulfilled_at,
            "delivery_status": delivery.status if delivery else None,
            "retail_price": offer.retail_price,
            "currency_code": offer.currency_code,
        }

    async def _expire_product_reservations(
        self, tenant_id: UUID, pharmacy_id: UUID, pharmacy_product_id: UUID, now
    ) -> None:
        await self.session.execute(
            update(MarketplaceReservation)
            .where(
                MarketplaceReservation.tenant_id == tenant_id,
                MarketplaceReservation.pharmacy_id == pharmacy_id,
                MarketplaceReservation.pharmacy_product_id == pharmacy_product_id,
                MarketplaceReservation.status.in_(
                    [
                        MarketplaceReservationStatus.PENDING.value,
                        MarketplaceReservationStatus.CONFIRMED.value,
                        MarketplaceReservationStatus.READY.value,
                    ]
                ),
                MarketplaceReservation.expires_at <= now,
            )
            .values(status=MarketplaceReservationStatus.EXPIRED.value, updated_at=now)
        )

    @staticmethod
    def _page(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > 100:
            raise MarketplaceValidation("Invalid pagination parameters.")
