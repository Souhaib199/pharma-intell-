from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.domains.communications.models import CommunicationStatus
from app.domains.communications.service import (
    CommunicationService,
    CommunicationValidation,
    decrypt_payload,
    encrypt_payload,
)
from app.services.communication_templates import render_email
from app.services.document_storage import (
    DocumentStorageError,
    LocalDevelopmentStorage,
    S3CompatibleStorage,
    UnconfiguredDocumentStorage,
    get_document_storage,
    validate_document,
)
from app.services.email import EmailMessage, InMemoryEmailProvider, SMTPEmailProvider
from app.services.throttling import LoginThrottleService
from app.workers.communications import CommunicationsWorker, classify_delivery_error


def test_outbox_payload_is_encrypted_and_templates_are_controlled() -> None:
    key = Fernet.generate_key().decode()
    raw_token = "one-time-secret"
    encrypted = encrypt_payload({"recipient": "user@example.test", "token": raw_token}, key)
    assert encrypted is not None
    assert raw_token not in encrypted
    assert decrypt_payload(encrypted, key)["token"] == raw_token
    message = render_email(
        "portal_password_reset",
        {"recipient": "user@example.test", "token": raw_token},
        Settings(frontend_public_base_url="https://example.test"),
    )
    assert raw_token in message.text_body
    assert "<script>" not in message.text_body


def test_invalid_or_missing_outbox_payload_is_rejected() -> None:
    with pytest.raises(CommunicationValidation):
        decrypt_payload("not-encrypted", Fernet.generate_key().decode())
    with pytest.raises(CommunicationValidation):
        decrypt_payload(None, None)


@pytest.mark.anyio
async def test_retry_policy_reaches_dead_letter() -> None:
    delivery = SimpleNamespace(
        status=CommunicationStatus.PROCESSING.value,
        attempt_count=0,
        last_error_code=None,
        next_attempt_at=None,
        lease_expires_at=None,
    )
    service = CommunicationService(None)  # type: ignore[arg-type]
    for _ in range(4):
        await service.mark_failed(delivery, "timeout", max_attempts=5)
    assert delivery.status == CommunicationStatus.RETRY_PENDING.value
    await service.mark_failed(delivery, "timeout", max_attempts=5)
    assert delivery.status == CommunicationStatus.DEAD_LETTER.value
    assert delivery.next_attempt_at is None


class _SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return None


class _SessionFactory:
    def __init__(self, session):
        self.session = session

    def __call__(self):
        return _SessionContext(self.session)


class _WorkerSession:
    async def commit(self):
        return None


@pytest.mark.anyio
async def test_worker_delivers_encrypted_payload_without_persisting_raw_token(monkeypatch) -> None:
    from app.workers import communications as worker_module

    key = Fernet.generate_key().decode()
    settings = Settings(
        app_env="test",
        email_provider="test",
        communication_payload_encryption_key=key,
        frontend_public_base_url="https://example.test",
    )
    token = "verification-secret"
    delivery = SimpleNamespace(
        id=uuid4(),
        template_key="consumer_email_verification",
        encrypted_payload=encrypt_payload({"recipient": "user@example.test", "token": token}, key),
        attempt_count=0,
        status=CommunicationStatus.PENDING.value,
        last_error_code=None,
        lease_expires_at=None,
        provider_message_id=None,
    )
    provider = InMemoryEmailProvider()

    class FakeOutbox:
        def __init__(self, session, settings):
            self.delivery = delivery

        async def claim(self, limit, lease_seconds):
            delivery.status = CommunicationStatus.PROCESSING.value
            return [delivery]

        async def mark_sent(self, item, message_id):
            item.status = CommunicationStatus.SENT.value
            item.provider_message_id = message_id

        async def mark_failed(self, *args, **kwargs):
            raise AssertionError("delivery should succeed")

    monkeypatch.setattr(worker_module, "CommunicationService", FakeOutbox)
    worker = CommunicationsWorker(_SessionFactory(_WorkerSession()), settings, provider)
    await worker.process_once()
    assert delivery.status == CommunicationStatus.SENT.value
    assert provider.sent[0].recipient == "user@example.test"
    assert token not in delivery.encrypted_payload


def test_s3_storage_uses_opaque_tenant_keys_and_production_local_is_disabled() -> None:
    settings = Settings(
        app_env="production",
        document_storage_backend="local",
        redis_url="redis://localhost",
        auth_throttle_key_secret="test-secret",
    )
    assert isinstance(get_document_storage(settings), UnconfiguredDocumentStorage)
    s3_settings = Settings(
        document_storage_backend="s3",
        document_storage_s3_bucket="bucket",
        document_storage_s3_access_key="access",
        document_storage_s3_secret_key="secret",
    )
    storage = S3CompatibleStorage(s3_settings, client=object())
    tenant_id = uuid4()
    assert storage._key(tenant_id, "a" * 32, ".pdf").startswith(f"tenants/{tenant_id}/documents/")
    with pytest.raises(DocumentStorageError):
        storage._key(tenant_id, "../outside", ".pdf")


def test_worker_error_categories_are_safe() -> None:
    assert classify_delivery_error(TimeoutError()) == "timeout"
    assert classify_delivery_error(ConnectionError()) == "connection_failure"
    assert "password" not in classify_delivery_error(ValueError("password"))


def test_smtp_provider_uses_bounded_timeout_and_returns_provider_id() -> None:
    settings = Settings(
        email_provider="smtp",
        email_smtp_host="smtp.example.test",
        email_from_address="noreply@example.test",
        email_smtp_username="smtp-user",
        email_smtp_password="smtp-password",
        email_smtp_timeout_seconds=7.5,
        communication_payload_encryption_key=Fernet.generate_key().decode(),
    )
    client = MagicMock()
    client.__enter__.return_value = client
    with patch("app.services.email.smtplib.SMTP", return_value=client) as smtp:
        message_id = SMTPEmailProvider(settings)._send_sync(
            EmailMessage("recipient@example.test", "Subject", "Body")
        )
    smtp.assert_called_once_with("smtp.example.test", 587, timeout=7.5)
    client.starttls.assert_called_once_with()
    client.login.assert_called_once_with("smtp-user", "smtp-password")
    client.send_message.assert_called_once()
    assert message_id.startswith("<")


@pytest.mark.anyio
async def test_local_storage_is_tenant_scoped_and_rejects_malicious_files(tmp_path: Path) -> None:
    storage = LocalDevelopmentStorage(tmp_path, 1024)
    tenant_id = uuid4()
    other_tenant_id = uuid4()
    stored = await storage.store(tenant_id, "../../secret.pdf", "application/pdf", b"%PDF-test")
    assert await storage.read(tenant_id, stored.storage_id, stored.content_type) == b"%PDF-test"
    with pytest.raises(DocumentStorageError):
        await storage.read(other_tenant_id, stored.storage_id, stored.content_type)
    with pytest.raises(DocumentStorageError):
        validate_document("report.pdf", "application/pdf", b"not-a-pdf", 1024)
    with pytest.raises(DocumentStorageError):
        storage._path(tenant_id, "../outside", "application/pdf")


@pytest.mark.anyio
async def test_production_redis_failure_fails_closed_for_throttling() -> None:
    class BrokenRedis:
        async def eval(self, *args, **kwargs):
            raise ConnectionError("redis unavailable")

    settings = Settings(
        app_env="production",
        redis_url="redis://localhost",
        auth_throttle_key_secret="test-secret",
    )
    decision = await LoginThrottleService(BrokenRedis(), settings).record_action(
        "market_login", "user@example.test", "127.0.0.1"
    )
    assert decision.allowed is False
    assert decision.degraded is True
