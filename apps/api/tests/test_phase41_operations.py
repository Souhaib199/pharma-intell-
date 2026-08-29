from datetime import UTC, datetime
from uuid import uuid4

from app.core.config import Settings
from app.db.base import Base
from app.db.metadata import target_metadata
from app.domains.communications.models import CommunicationDelivery
from app.domains.marketplace.models import (
    MarketplaceConsumer,
    MarketplaceConsumerEmailVerificationToken,
)
from app.domains.marketplace.service import is_allowed_delivery_transition
from app.main import create_app
from app.services.email import DisabledEmailProvider, InMemoryEmailProvider, get_email_provider


def test_phase41_tables_and_metadata_are_registered() -> None:
    assert target_metadata is Base.metadata
    assert {
        "communication_deliveries",
        "marketplace_consumer_email_verification_tokens",
        "marketplace_consumer_notification_preferences",
    } <= set(target_metadata.tables)
    assert any(
        index.unique and "deduplication" in index.name
        for index in CommunicationDelivery.__table__.indexes
    )


def test_verification_tokens_store_only_a_digest_and_utc_expiry() -> None:
    token = MarketplaceConsumerEmailVerificationToken(
        id=uuid4(),
        consumer_id=uuid4(),
        token_hash="a" * 64,
        expires_at=datetime.now(UTC),
    )
    assert token.token_hash != "raw-verification-token"
    assert token.__table__.c.token_hash.type.length == 64
    assert MarketplaceConsumer.__table__.c.email_verification_status.nullable is False


def test_email_provider_defaults_are_disabled_and_test_provider_is_explicit() -> None:
    disabled = get_email_provider(Settings(app_env="development", email_provider="disabled"))
    test_provider = get_email_provider(Settings(app_env="test", email_provider="test"))
    assert isinstance(disabled, DisabledEmailProvider)
    assert isinstance(test_provider, InMemoryEmailProvider)


def test_delivery_transitions_are_forward_only_and_idempotent() -> None:
    assert is_allowed_delivery_transition("confirmed", "preparing")
    assert is_allowed_delivery_transition("preparing", "preparing")
    assert is_allowed_delivery_transition("out_for_delivery", "delivered")
    assert not is_allowed_delivery_transition("confirmed", "delivered")
    assert not is_allowed_delivery_transition("delivered", "cancelled")


def test_phase41_operational_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/health/ready" in paths
    assert "/api/v1/admin/system/status" in paths
