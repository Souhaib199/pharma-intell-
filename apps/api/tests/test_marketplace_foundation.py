from datetime import UTC
from unittest.mock import Mock
from uuid import uuid4

from fastapi import Response

from app.core.config import Settings
from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.marketplace.models import (
    MarketplaceConsumer,
    MarketplaceConsumerSession,
    MarketplaceNotification,
    MarketplacePharmacySettings,
    MarketplaceProductPolicy,
    MarketplaceReservation,
)
from app.domains.marketplace.service import MarketplaceService
from app.main import create_app


def test_marketplace_tables_and_identity_are_separate_from_existing_accounts() -> None:
    expected = {
        "marketplace_consumers",
        "marketplace_consumer_sessions",
        "marketplace_pharmacy_settings",
        "marketplace_product_policies",
        "marketplace_requests",
        "marketplace_request_recipients",
        "marketplace_offers",
        "marketplace_reservations",
        "marketplace_deliveries",
        "marketplace_notifications",
    }
    assert target_metadata is Base.metadata
    assert expected <= set(target_metadata.tables)
    assert MarketplaceConsumer.__tablename__ != "users"
    assert MarketplaceConsumerSession.__tablename__ != "auth_sessions"
    assert "uq_market_consumers_normalized_email" in {
        constraint.name for constraint in MarketplaceConsumer.__table__.constraints
    }


def test_marketplace_ids_and_timestamps_use_uuid_and_utc_defaults() -> None:
    consumer = MarketplaceConsumer(
        id=uuid4(),
        email="consumer@example.test",
        normalized_email="consumer@example.test",
        password_hash="argon2id-hash",
        first_name="Consumer",
        last_name="Test",
    )
    other = MarketplaceConsumer(
        id=uuid4(),
        email="other@example.test",
        normalized_email="other@example.test",
        password_hash="argon2id-hash",
        first_name="Other",
        last_name="Test",
    )
    assert consumer.id != other.id
    assert consumer.__table__.c.id.type.as_uuid is True
    assert consumer.__table__.c.created_at.default.arg(None).tzinfo == UTC
    assert consumer.__table__.c.updated_at.default.arg(None).tzinfo == UTC
    assert utc_now().tzinfo == UTC


def test_marketplace_defaults_keep_pharmacy_participation_off() -> None:
    settings = MarketplacePharmacySettings.__table__.c
    policy = MarketplaceProductPolicy.__table__.c
    assert settings.enabled.server_default.arg == "false"
    assert settings.pickup_enabled.server_default.arg == "true"
    assert policy.active.server_default.arg == "true"
    assert MarketplaceReservation.__table__.c.quantity.nullable is False
    assert MarketplaceNotification.__table__.c.message.type.length == 500


def test_public_stock_subquery_subtracts_active_reservations() -> None:
    service = MarketplaceService(Mock(), Settings())
    rendered = str(service._stock_subquery())
    assert "marketplace_reservations" in rendered
    assert "expires_at" in rendered
    assert "greatest" in rendered.lower()


def test_marketplace_api_surfaces_are_separate_and_health_remains_available() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/market/auth/register" in paths
    assert "/api/v1/market/medicines" in paths
    assert "/api/v1/portal/marketplace/settings" in paths
    assert "/api/v1/admin/marketplace/pharmacies" in paths
    assert "/api/v1/health" in paths


def test_marketplace_auth_cookies_use_dedicated_names_and_safe_attributes() -> None:
    from app.api.v1.market import _set_cookies

    response = Response()
    _set_cookies(response, Settings(session_cookie_secure=False), "opaque-market-token")
    cookies = response.headers.getlist("set-cookie")
    assert any("pharma_market_session=opaque-market-token" in cookie for cookie in cookies)
    assert any(
        "pharma_market_session=opaque-market-token" in cookie and "HttpOnly" in cookie
        for cookie in cookies
    )
    assert any("pharma_market_csrf=" in cookie and "HttpOnly" not in cookie for cookie in cookies)
    assert not any("pharma_session=" in cookie for cookie in cookies)
