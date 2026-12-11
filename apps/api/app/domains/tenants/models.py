from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class TenantStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class Tenant(IDMixin, TimestampMixin, Base):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'",
            name="ck_tenants_slug_format",
        ),
        CheckConstraint(
            "status in ('active', 'inactive')",
            name="ck_tenants_status",
        ),
        CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_tenants_country_code_format",
        ),
        CheckConstraint(
            "default_currency_code = upper(default_currency_code) "
            "and length(default_currency_code) = 3",
            name="ck_tenants_currency_code_format",
        ),
        CheckConstraint(
            "default_payment_term_days >= 0", name="ck_tenants_payment_term_nonnegative"
        ),
        CheckConstraint(
            "default_grace_period_days >= 0", name="ck_tenants_grace_period_nonnegative"
        ),
        CheckConstraint(
            "near_expiry_review_days is null or near_expiry_review_days > 0",
            name="ck_tenants_near_expiry_review_positive",
        ),
        CheckConstraint(
            "pharmacy_shelf_days is null or pharmacy_shelf_days >= 0",
            name="ck_tenants_pharmacy_shelf_nonnegative",
        ),
        CheckConstraint(
            "demand_lookback_days is null or demand_lookback_days > 0",
            name="ck_tenants_demand_lookback_positive",
        ),
        CheckConstraint(
            "pricing_basis is null or pricing_basis in ('cost_markup', 'sale_margin')",
            name="ck_tenants_pricing_basis",
        ),
        CheckConstraint(
            "(pricing_local_rate is null or (pricing_local_rate >= 0 and pricing_local_rate < 1))"
            " and (pricing_imported_rate is null or "
            "(pricing_imported_rate >= 0 and pricing_imported_rate < 1))",
            name="ck_tenants_pricing_rates",
        ),
        Index("ix_tenants_slug", "slug", unique=True),
        Index("ix_tenants_status", "status"),
    )

    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=TenantStatus.ACTIVE.value,
        server_default=TenantStatus.ACTIVE.value,
    )
    country_code: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        default="DZ",
        server_default="DZ",
    )
    default_currency_code: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="DZD",
        server_default="DZD",
    )
    default_timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Africa/Algiers",
        server_default="Africa/Algiers",
    )
    default_payment_term_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=45, server_default="45"
    )
    default_grace_period_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )
    # The near-expiry check (inventory/near_expiry.py). No defaults: until
    # someone who knows this market sets all three, the check reports that it
    # is not configured rather than raising Actions on invented figures.
    near_expiry_review_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pharmacy_shelf_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    demand_lookback_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_terms_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    # Who this company legally is, as it must appear on a printed invoice
    # (décret exécutif 05-468). Nullable: a depot still works while its
    # papers are being typed in, and the document shows the gap instead of
    # inventing a number.
    legal_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    activity_nature: Mapped[str | None] = mapped_column(String(160), nullable=True)
    share_capital: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    register_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    statistical_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    taxation_article: Mapped[str | None] = mapped_column(String(40), nullable=True)
    postal_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    business_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    business_fax: Mapped[str | None] = mapped_column(String(32), nullable=True)
    business_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    bank_account_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Printed verbatim in the tax block of every invoice. MedixOS does not
    # decide the TVA treatment of a medicine; the accountant writes this
    # sentence once.
    invoice_tax_mention: Mapped[str | None] = mapped_column(String(240), nullable=True)
    # The company's own pricing rules. Empty until someone fills them in: the
    # engine suggests no price on a rule nobody chose. See pricing/policy.py.
    pricing_basis: Mapped[str | None] = mapped_column(String(16), nullable=True)
    pricing_local_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    pricing_imported_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    #: Regulated ceilings, cheapest band first: [{"up_to": "700.00" | null, "rate": "0.2000"}].
    pricing_bands: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
