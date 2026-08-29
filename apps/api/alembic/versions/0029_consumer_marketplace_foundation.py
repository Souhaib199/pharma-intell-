"""add isolated consumer marketplace and pharmacy opt-in foundations"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0029_consumer_marketplace_foundation"
down_revision: str | None = "0028_institutional_commercial_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.create_table(
        "marketplace_consumers",
        _uuid("id"),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("normalized_email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column(
            "email_verification_status", sa.String(16), nullable=False, server_default="unverified"
        ),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status in ('active', 'deactivated')", name="ck_market_consumers_status"
        ),
        sa.CheckConstraint(
            "email_verification_status in ('unverified', 'verified')",
            name="ck_market_consumers_email_verification",
        ),
        sa.CheckConstraint(
            "normalized_email = lower(normalized_email)", name="ck_market_consumers_email_lowercase"
        ),
        sa.UniqueConstraint("normalized_email", name="uq_market_consumers_normalized_email"),
    )
    op.create_index("ix_market_consumers_status", "marketplace_consumers", ["status"])

    op.create_table(
        "marketplace_consumer_sessions",
        _uuid("id"),
        _uuid("consumer_id"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_market_consumer_sessions_token_hash"),
    )
    op.create_index(
        "ix_market_consumer_sessions_consumer", "marketplace_consumer_sessions", ["consumer_id"]
    )
    op.create_index(
        "ix_market_consumer_sessions_expires", "marketplace_consumer_sessions", ["expires_at"]
    )

    op.create_table(
        "marketplace_pharmacy_settings",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("public_address", sa.String(500), nullable=True),
        sa.Column("public_phone", sa.String(32), nullable=True),
        sa.Column("pickup_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("delivery_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("delivery_service_areas", sa.String(500), nullable=True),
        sa.Column("min_delivery_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("delivery_fee", sa.Numeric(18, 2), nullable=False, server_default="0"),
        _uuid("updated_by_actor_id", nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_pharmacy_scope",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("delivery_fee >= 0", name="ck_market_pharmacy_delivery_fee"),
        sa.CheckConstraint("min_delivery_amount >= 0", name="ck_market_pharmacy_min_delivery"),
        sa.UniqueConstraint("tenant_id", "pharmacy_id", name="uq_market_pharmacy_settings_scope"),
    )
    op.create_index(
        "ix_market_pharmacy_settings_enabled",
        "marketplace_pharmacy_settings",
        ["tenant_id", "enabled"],
    )

    op.create_table(
        "marketplace_product_policies",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("pharmacy_product_id"),
        sa.Column(
            "channel_policy",
            sa.String(40),
            nullable=False,
            server_default="pharmacy_request_allowed",
        ),
        sa.Column("retail_price", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="DZD"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_product_policy_product",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "channel_policy in ("
            "'information_only', 'pharmacy_request_allowed', 'prescription_required', "
            "'consumer_channel_disabled')",
            name="ck_market_product_policy_channel",
        ),
        sa.CheckConstraint(
            "retail_price is null or retail_price >= 0", name="ck_market_product_policy_price"
        ),
        sa.UniqueConstraint(
            "tenant_id", "pharmacy_id", "pharmacy_product_id", name="uq_market_product_policy_scope"
        ),
    )
    op.create_index(
        "ix_market_product_policy_channel",
        "marketplace_product_policies",
        ["tenant_id", "channel_policy"],
    )

    op.create_table(
        "marketplace_requests",
        _uuid("id"),
        _uuid("consumer_id"),
        _uuid("tenant_id", nullable=True),
        _uuid("catalog_product_id", nullable=True),
        sa.Column("requested_name", sa.String(255), nullable=False),
        sa.Column("strength", sa.String(120), nullable=True),
        sa.Column("dosage_form", sa.String(80), nullable=True),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("region_code", sa.String(32), nullable=True),
        sa.Column("locality", sa.String(120), nullable=True),
        sa.Column("prescription_available", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "prescription_status", sa.String(32), nullable=False, server_default="not_required"
        ),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "catalog_product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_market_request_catalog_product",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("requested_quantity > 0", name="ck_market_requests_positive_quantity"),
        sa.CheckConstraint(
            "length(requested_name) between 1 and 255", name="ck_market_requests_name"
        ),
        sa.CheckConstraint(
            "status in ('open', 'offered', 'reserved', 'fulfilled', 'cancelled', 'expired')",
            name="ck_market_requests_status",
        ),
    )
    op.create_index(
        "ix_market_requests_consumer_status", "marketplace_requests", ["consumer_id", "status"]
    )
    op.create_index(
        "ix_market_requests_catalog_status",
        "marketplace_requests",
        ["catalog_product_id", "status"],
    )

    op.create_table(
        "marketplace_request_recipients",
        _uuid("id"),
        _uuid("request_id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        sa.Column("status", sa.String(16), nullable=False, server_default="routed"),
        *_timestamps()[:1],
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["request_id"], ["marketplace_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_recipient_pharmacy",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status in ('routed', 'responded', 'closed')", name="ck_market_recipient_status"
        ),
        sa.UniqueConstraint(
            "request_id", "tenant_id", "pharmacy_id", name="uq_market_recipient_scope"
        ),
    )
    op.create_index(
        "ix_market_recipient_pharmacy_status",
        "marketplace_request_recipients",
        ["tenant_id", "pharmacy_id", "status"],
    )

    op.create_table(
        "marketplace_offers",
        _uuid("id"),
        _uuid("request_id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("pharmacy_product_id"),
        _uuid("created_by_portal_user_id"),
        sa.Column("status", sa.String(16), nullable=False, server_default="available"),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("retail_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="DZD"),
        sa.Column("pickup_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("delivery_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["marketplace_requests.id"],
            name="fk_market_offer_request",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_offer_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_offer_product",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("available_quantity > 0", name="ck_market_offer_positive_quantity"),
        sa.CheckConstraint("retail_price >= 0", name="ck_market_offer_price"),
        sa.CheckConstraint(
            "status in ('available', 'unavailable', 'withdrawn', 'selected', 'expired')",
            name="ck_market_offer_status",
        ),
        sa.UniqueConstraint(
            "request_id", "tenant_id", "pharmacy_id", name="uq_market_offer_request_pharmacy"
        ),
    )
    op.create_index(
        "ix_market_offers_request_status", "marketplace_offers", ["request_id", "status"]
    )

    op.create_table(
        "marketplace_reservations",
        _uuid("id"),
        _uuid("consumer_id"),
        _uuid("request_id"),
        _uuid("offer_id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("pharmacy_product_id"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "prescription_status", sa.String(32), nullable=False, server_default="not_required"
        ),
        sa.Column("delivery_mode", sa.String(16), nullable=False, server_default="pickup"),
        sa.Column("delivery_address", sa.String(500), nullable=True),
        sa.Column("delivery_city", sa.String(120), nullable=True),
        sa.Column("delivery_region_code", sa.String(32), nullable=True),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        _uuid("sale_movement_id", nullable=True),
        sa.Column("fulfilled_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["marketplace_requests.id"],
            name="fk_market_reservation_request",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["offer_id"],
            ["marketplace_offers.id"],
            name="fk_market_reservation_offer",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_market_reservation_pharmacy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id", "pharmacy_product_id"],
            [
                "pharmacy_products.tenant_id",
                "pharmacy_products.pharmacy_id",
                "pharmacy_products.id",
            ],
            name="fk_market_reservation_product",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_market_reservation_positive_quantity"),
        sa.CheckConstraint(
            "status in ('pending', 'confirmed', 'ready', 'fulfilled', 'cancelled', 'expired')",
            name="ck_market_reservation_status",
        ),
        sa.CheckConstraint(
            "delivery_mode in ('pickup', 'delivery')", name="ck_market_reservation_delivery_mode"
        ),
        sa.UniqueConstraint(
            "consumer_id", "idempotency_key", name="uq_market_reservation_idempotency"
        ),
        sa.UniqueConstraint("sale_movement_id", name="uq_market_reservation_sale_movement"),
    )
    op.create_index(
        "ix_market_reservations_consumer_status",
        "marketplace_reservations",
        ["consumer_id", "status"],
    )
    op.create_index(
        "ix_market_reservations_pharmacy_status",
        "marketplace_reservations",
        ["tenant_id", "pharmacy_id", "status"],
    )
    op.create_index("ix_market_reservations_expiry", "marketplace_reservations", ["expires_at"])

    op.create_table(
        "marketplace_deliveries",
        _uuid("id"),
        _uuid("reservation_id"),
        sa.Column("status", sa.String(24), nullable=False, server_default="confirmed"),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["marketplace_reservations.id"],
            name="fk_market_delivery_reservation",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status in ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
            name="ck_market_delivery_status",
        ),
        sa.UniqueConstraint("reservation_id", name="uq_market_delivery_reservation"),
    )

    op.create_table(
        "marketplace_notifications",
        _uuid("id"),
        _uuid("consumer_id"),
        sa.Column("notification_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        _uuid("request_id", nullable=True),
        _uuid("reservation_id", nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps()[:1],
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["consumer_id"],
            ["marketplace_consumers.id"],
            name="fk_market_notification_consumer",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_market_notifications_consumer_created",
        "marketplace_notifications",
        ["consumer_id", "created_at"],
    )
    op.create_index(
        "ix_market_notifications_consumer_read",
        "marketplace_notifications",
        ["consumer_id", "read_at"],
    )

    permissions = {
        "marketplace.read": "Read consumer marketplace operations.",
        "marketplace.manage": "Manage consumer marketplace operations.",
        "marketplace.policy.manage": "Manage consumer marketplace channel policies.",
    }
    for code, description in permissions.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) VALUES "
                "(gen_random_uuid(), :code, :description) "
                "ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in ("marketplace.policy.manage", "marketplace.manage", "marketplace.read"):
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))
    op.drop_index("ix_market_notifications_consumer_read", table_name="marketplace_notifications")
    op.drop_index(
        "ix_market_notifications_consumer_created", table_name="marketplace_notifications"
    )
    op.drop_table("marketplace_notifications")
    op.drop_table("marketplace_deliveries")
    op.drop_index("ix_market_reservations_expiry", table_name="marketplace_reservations")
    op.drop_index("ix_market_reservations_pharmacy_status", table_name="marketplace_reservations")
    op.drop_index("ix_market_reservations_consumer_status", table_name="marketplace_reservations")
    op.drop_table("marketplace_reservations")
    op.drop_index("ix_market_offers_request_status", table_name="marketplace_offers")
    op.drop_table("marketplace_offers")
    op.drop_index(
        "ix_market_recipient_pharmacy_status", table_name="marketplace_request_recipients"
    )
    op.drop_table("marketplace_request_recipients")
    op.drop_index("ix_market_requests_catalog_status", table_name="marketplace_requests")
    op.drop_index("ix_market_requests_consumer_status", table_name="marketplace_requests")
    op.drop_table("marketplace_requests")
    op.drop_index("ix_market_product_policy_channel", table_name="marketplace_product_policies")
    op.drop_table("marketplace_product_policies")
    op.drop_index("ix_market_pharmacy_settings_enabled", table_name="marketplace_pharmacy_settings")
    op.drop_table("marketplace_pharmacy_settings")
    op.drop_index("ix_market_consumer_sessions_expires", table_name="marketplace_consumer_sessions")
    op.drop_index(
        "ix_market_consumer_sessions_consumer", table_name="marketplace_consumer_sessions"
    )
    op.drop_table("marketplace_consumer_sessions")
    op.drop_index("ix_market_consumers_status", table_name="marketplace_consumers")
    op.drop_table("marketplace_consumers")
