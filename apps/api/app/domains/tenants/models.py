from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String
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
    payment_terms_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
