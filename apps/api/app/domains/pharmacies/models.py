from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin
from app.domains.tenants.models import Tenant


class PharmacyStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


class Pharmacy(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacies"
    __table_args__ = (
        CheckConstraint(
            "customer_code = upper(customer_code) and customer_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_pharmacies_customer_code_format",
        ),
        CheckConstraint(
            "status in ('active', 'inactive', 'suspended')",
            name="ck_pharmacies_status",
        ),
        CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_pharmacies_country_code_format",
        ),
        CheckConstraint(
            "(latitude is null and longitude is null) or "
            "(latitude is not null and longitude is not null)",
            name="ck_pharmacies_coordinates_pair",
        ),
        CheckConstraint(
            "latitude between -90 and 90",
            name="ck_pharmacies_latitude_range",
        ),
        CheckConstraint(
            "longitude between -180 and 180",
            name="ck_pharmacies_longitude_range",
        ),
        CheckConstraint(
            "payment_term_days is null or payment_term_days >= 0",
            name="ck_pharmacies_payment_term_nonnegative",
        ),
        CheckConstraint(
            "grace_period_days is null or grace_period_days >= 0",
            name="ck_pharmacies_grace_period_nonnegative",
        ),
        CheckConstraint(
            "credit_limit is null or credit_limit >= 0",
            name="ck_pharmacies_credit_limit_nonnegative",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacies_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "customer_code", name="uq_pharmacies_tenant_id_customer_code"
        ),
        Index("ix_pharmacies_tenant_id", "tenant_id"),
        Index("ix_pharmacies_tenant_id_status", "tenant_id", "status"),
        Index("ix_pharmacies_tenant_id_region", "tenant_id", "region_code"),
        Index("ix_pharmacies_tenant_id_locality", "tenant_id", "locality"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    trade_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_code: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=PharmacyStatus.ACTIVE.value,
        server_default=PharmacyStatus.ACTIVE.value,
    )
    country_code: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        default="DZ",
        server_default="DZ",
    )
    region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    locality: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    business_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    business_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    payment_term_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grace_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_terms_enabled: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    #: The most this customer may owe, open invoices and uninvoiced orders
    #: together. Null means no limit has been set, which is not the same as
    #: zero: a figure per customer is the comptable's to give, never a default.
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    # The buyer's identifiers. A missing or wrong NIF on an invoice is a
    # billing default under law 04-02 article 33, fined at 80% of the
    # amount, so these are the most expensive blank fields in the system.
    legal_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    register_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    statistical_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    taxation_article: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Who is licensed to receive medicines at this address.
    pharmacist_licence_number: Mapped[str | None] = mapped_column(String(40), nullable=True)

    tenant: Mapped[Tenant] = relationship()
