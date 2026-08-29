from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class ConsumerStatus(StrEnum):
    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class ConsumerEmailVerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class MarketplacePharmacyStatus(StrEnum):
    DISABLED = "disabled"
    ENABLED = "enabled"


class MarketplaceChannelPolicy(StrEnum):
    INFORMATION_ONLY = "information_only"
    PHARMACY_REQUEST_ALLOWED = "pharmacy_request_allowed"
    PRESCRIPTION_REQUIRED = "prescription_required"
    CONSUMER_CHANNEL_DISABLED = "consumer_channel_disabled"


class MarketplaceRequestStatus(StrEnum):
    OPEN = "open"
    OFFERED = "offered"
    RESERVED = "reserved"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class MarketplaceRecipientStatus(StrEnum):
    ROUTED = "routed"
    RESPONDED = "responded"
    CLOSED = "closed"


class MarketplaceOfferStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    WITHDRAWN = "withdrawn"
    SELECTED = "selected"
    EXPIRED = "expired"


class MarketplacePrescriptionStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    REQUIRED = "required"
    PENDING_VERIFICATION = "pending_verification"
    VERIFIED = "verified"
    REJECTED = "rejected"


class MarketplaceReservationStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    READY = "ready"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class MarketplaceDeliveryMode(StrEnum):
    PICKUP = "pickup"
    DELIVERY = "delivery"


class MarketplaceDeliveryStatus(StrEnum):
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class MarketplaceNotificationType(StrEnum):
    REQUEST_RECEIVED = "request_received"
    OFFER_AVAILABLE = "offer_available"
    RESERVATION_CONFIRMED = "reservation_confirmed"
    RESERVATION_READY = "reservation_ready"
    RESERVATION_EXPIRING = "reservation_expiring"
    RESERVATION_CANCELLED = "reservation_cancelled"
    DELIVERY_OUT = "delivery_out"
    FULFILLED = "fulfilled"


class MarketplaceConsumer(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_consumers"
    __table_args__ = (
        CheckConstraint("status in ('active', 'deactivated')", name="ck_market_consumers_status"),
        CheckConstraint(
            "email_verification_status in ('unverified', 'verified')",
            name="ck_market_consumers_email_verification",
        ),
        CheckConstraint(
            "normalized_email = lower(normalized_email)", name="ck_market_consumers_email_lowercase"
        ),
        UniqueConstraint("normalized_email", name="uq_market_consumers_normalized_email"),
        Index("ix_market_consumers_status", "status"),
    )

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ConsumerStatus.ACTIVE.value, server_default="active"
    )
    email_verification_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ConsumerEmailVerificationStatus.UNVERIFIED.value,
        server_default="unverified",
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketplaceConsumerSession(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_consumer_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_market_consumer_sessions_token_hash"),
        Index("ix_market_consumer_sessions_consumer", "consumer_id"),
        Index("ix_market_consumer_sessions_expires", "expires_at"),
    )

    consumer_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("marketplace_consumers.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketplaceConsumerEmailVerificationToken(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "marketplace_consumer_email_verification_tokens"
    __table_args__ = (
        ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="CASCADE"),
        UniqueConstraint("token_hash", name="uq_market_consumer_verification_token_hash"),
        Index("ix_market_consumer_verification_consumer_expiry", "consumer_id", "expires_at"),
        Index("ix_market_consumer_verification_expiry", "expires_at"),
    )

    consumer_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketplacePharmacySettings(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_pharmacy_settings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_pharmacy_scope",
            ondelete="CASCADE",
        ),
        CheckConstraint("delivery_fee >= 0", name="ck_market_pharmacy_delivery_fee"),
        CheckConstraint("min_delivery_amount >= 0", name="ck_market_pharmacy_min_delivery"),
        UniqueConstraint("tenant_id", "pharmacy_id", name="uq_market_pharmacy_settings_scope"),
        Index("ix_market_pharmacy_settings_enabled", "tenant_id", "enabled"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    public_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    public_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pickup_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    delivery_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    delivery_service_areas: Mapped[str | None] = mapped_column(String(500), nullable=True)
    min_delivery_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    updated_by_actor_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )


class MarketplaceProductPolicy(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_product_policies"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_product_policy_product",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "channel_policy in ("
            "'information_only', 'pharmacy_request_allowed', 'prescription_required', "
            "'consumer_channel_disabled')",
            name="ck_market_product_policy_channel",
        ),
        CheckConstraint(
            "retail_price is null or retail_price >= 0", name="ck_market_product_policy_price"
        ),
        UniqueConstraint(
            "tenant_id", "pharmacy_id", "pharmacy_product_id", name="uq_market_product_policy_scope"
        ),
        Index("ix_market_product_policy_channel", "tenant_id", "channel_policy"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    channel_policy: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=MarketplaceChannelPolicy.PHARMACY_REQUEST_ALLOWED.value,
        server_default="pharmacy_request_allowed",
    )
    retail_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="DZD", server_default="DZD"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class MarketplaceRequest(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "catalog_product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_market_request_catalog_product",
            ondelete="RESTRICT",
        ),
        CheckConstraint("requested_quantity > 0", name="ck_market_requests_positive_quantity"),
        CheckConstraint("length(requested_name) between 1 and 255", name="ck_market_requests_name"),
        CheckConstraint(
            "status in ('open', 'offered', 'reserved', 'fulfilled', 'cancelled', 'expired')",
            name="ck_market_requests_status",
        ),
        Index("ix_market_requests_consumer_status", "consumer_id", "status"),
        Index("ix_market_requests_catalog_status", "catalog_product_id", "status"),
    )

    consumer_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("marketplace_consumers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tenant_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    catalog_product_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    requested_name: Mapped[str] = mapped_column(String(255), nullable=False)
    strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    locality: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prescription_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    prescription_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MarketplacePrescriptionStatus.NOT_REQUIRED.value,
        server_default="not_required",
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=MarketplaceRequestStatus.OPEN.value,
        server_default="open",
    )


class MarketplaceRequestRecipient(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "marketplace_request_recipients"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_recipient_pharmacy",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["request_id"],
            ["marketplace_requests.id"],
            name="fk_market_recipient_request",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status in ('routed', 'responded', 'closed')", name="ck_market_recipient_status"
        ),
        UniqueConstraint(
            "request_id", "tenant_id", "pharmacy_id", name="uq_market_recipient_scope"
        ),
        Index("ix_market_recipient_pharmacy_status", "tenant_id", "pharmacy_id", "status"),
    )

    request_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=MarketplaceRecipientStatus.ROUTED.value,
        server_default="routed",
    )


class MarketplaceOffer(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_offers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_id"],
            ["marketplace_requests.id"],
            name="fk_market_offer_request",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_offer_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_offer_product",
            ondelete="RESTRICT",
        ),
        CheckConstraint("available_quantity > 0", name="ck_market_offer_positive_quantity"),
        CheckConstraint("retail_price >= 0", name="ck_market_offer_price"),
        CheckConstraint(
            "status in ('available', 'unavailable', 'withdrawn', 'selected', 'expired')",
            name="ck_market_offer_status",
        ),
        UniqueConstraint(
            "request_id", "tenant_id", "pharmacy_id", name="uq_market_offer_request_pharmacy"
        ),
        Index("ix_market_offers_request_status", "request_id", "status"),
    )

    request_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    created_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=MarketplaceOfferStatus.AVAILABLE.value,
        server_default="available",
    )
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    retail_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="DZD", server_default="DZD"
    )
    pickup_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    delivery_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MarketplaceReservation(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_id"],
            ["marketplace_requests.id"],
            name="fk_market_reservation_request",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["offer_id"],
            ["marketplace_offers.id"],
            name="fk_market_reservation_offer",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_reservation_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_reservation_product",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity > 0", name="ck_market_reservation_positive_quantity"),
        CheckConstraint(
            "status in ('pending', 'confirmed', 'ready', 'fulfilled', 'cancelled', 'expired')",
            name="ck_market_reservation_status",
        ),
        CheckConstraint(
            "delivery_mode in ('pickup', 'delivery')", name="ck_market_reservation_delivery_mode"
        ),
        UniqueConstraint(
            "consumer_id", "idempotency_key", name="uq_market_reservation_idempotency"
        ),
        UniqueConstraint("sale_movement_id", name="uq_market_reservation_sale_movement"),
        Index("ix_market_reservations_consumer_status", "consumer_id", "status"),
        Index("ix_market_reservations_pharmacy_status", "tenant_id", "pharmacy_id", "status"),
        Index("ix_market_reservations_expiry", "expires_at"),
        Index("ix_market_reservations_fulfillment_operation", "fulfillment_operation_id"),
    )

    consumer_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("marketplace_consumers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    request_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    offer_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=MarketplaceReservationStatus.PENDING.value,
        server_default="pending",
    )
    prescription_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MarketplacePrescriptionStatus.NOT_REQUIRED.value,
        server_default="not_required",
    )
    delivery_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=MarketplaceDeliveryMode.PICKUP.value,
        server_default="pickup",
    )
    delivery_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivery_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sale_movement_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    fulfillment_operation_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketplaceDelivery(IDMixin, TimestampMixin, Base):
    __tablename__ = "marketplace_deliveries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["reservation_id"],
            ["marketplace_reservations.id"],
            name="fk_market_delivery_reservation",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status in ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
            name="ck_market_delivery_status",
        ),
        UniqueConstraint("reservation_id", name="uq_market_delivery_reservation"),
    )

    reservation_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=MarketplaceDeliveryStatus.CONFIRMED.value,
        server_default="confirmed",
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketplaceNotification(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "marketplace_notifications"
    __table_args__ = (
        ForeignKeyConstraint(
            ["consumer_id"],
            ["marketplace_consumers.id"],
            name="fk_market_notification_consumer",
            ondelete="CASCADE",
        ),
        Index("ix_market_notifications_consumer_created", "consumer_id", "created_at"),
        Index("ix_market_notifications_consumer_read", "consumer_id", "read_at"),
    )

    consumer_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    request_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    reservation_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
