"""Transactional communication outbox with leased, bounded delivery attempts."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.communications.models import CommunicationDelivery, CommunicationStatus


class CommunicationValidation(Exception):
    pass


def _fernet(key: str) -> Fernet:
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise CommunicationValidation("Communication encryption key is invalid.") from exc


def encrypt_payload(payload: dict[str, str], key: str | None) -> str | None:
    """Encrypt transient delivery data; never persist a raw one-time token."""
    if not key:
        return None
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return _fernet(key).encrypt(encoded).decode("ascii")


def decrypt_payload(value: str | None, key: str | None) -> dict[str, str]:
    if not value or not key:
        raise CommunicationValidation("Communication payload is unavailable.")
    try:
        raw = _fernet(key).decrypt(value.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
    except (InvalidToken, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise CommunicationValidation("Communication payload is invalid.") from exc
    if not isinstance(payload, dict) or not all(
        isinstance(item, str) and isinstance(item_value, str)
        for item, item_value in payload.items()
    ):
        raise CommunicationValidation("Communication payload is invalid.")
    return payload


class CommunicationService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings

    async def enqueue(
        self,
        *,
        tenant_id: UUID | None,
        recipient_type: str,
        recipient_id: UUID,
        template_key: str,
        provider: str,
        deduplication_key: str,
        payload: dict[str, str] | None = None,
    ) -> CommunicationDelivery:
        if not all((recipient_type, template_key, provider, deduplication_key)):
            raise CommunicationValidation("Communication intent fields are required.")
        existing = await self.session.scalar(
            select(CommunicationDelivery).where(
                CommunicationDelivery.deduplication_key == deduplication_key
            )
        )
        if existing is not None:
            return existing
        encrypted_payload = None
        if payload and self.settings:
            encrypted_payload = encrypt_payload(
                payload, self.settings.communication_payload_encryption_key
            )
        delivery = CommunicationDelivery(
            tenant_id=tenant_id,
            recipient_type=recipient_type,
            recipient_id=recipient_id,
            template_key=template_key,
            deduplication_key=deduplication_key,
            provider=provider,
            status=CommunicationStatus.PENDING.value,
            next_attempt_at=utc_now(),
            encrypted_payload=encrypted_payload,
        )
        self.session.add(delivery)
        await self.session.flush()
        return delivery

    async def enqueue_email(
        self,
        *,
        tenant_id: UUID | None,
        recipient_type: str,
        recipient_id: UUID,
        template_key: str,
        provider: str,
        deduplication_key: str,
        payload: dict[str, str],
    ) -> CommunicationDelivery:
        return await self.enqueue(
            tenant_id=tenant_id,
            recipient_type=recipient_type,
            recipient_id=recipient_id,
            template_key=template_key,
            provider=provider,
            deduplication_key=deduplication_key,
            payload=payload,
        )

    async def claim(self, limit: int = 25, lease_seconds: int = 300) -> list[CommunicationDelivery]:
        if limit < 1 or limit > 100 or lease_seconds < 1:
            raise CommunicationValidation("Communication worker limits are invalid.")
        now = utc_now()
        rows = await self.session.scalars(
            select(CommunicationDelivery)
            .where(
                or_(
                    CommunicationDelivery.status.in_(
                        [
                            CommunicationStatus.PENDING.value,
                            CommunicationStatus.RETRY_PENDING.value,
                        ]
                    ),
                    (CommunicationDelivery.status == CommunicationStatus.PROCESSING.value)
                    & (CommunicationDelivery.lease_expires_at < now),
                ),
                or_(
                    CommunicationDelivery.next_attempt_at.is_(None),
                    CommunicationDelivery.next_attempt_at <= now,
                ),
            )
            .order_by(CommunicationDelivery.created_at, CommunicationDelivery.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        deliveries = list(rows.all())
        lease_until = now + timedelta(seconds=lease_seconds)
        for delivery in deliveries:
            delivery.status = CommunicationStatus.PROCESSING.value
            delivery.processing_started_at = now
            delivery.lease_expires_at = lease_until
            delivery.last_attempt_at = now
        await self.session.commit()
        return deliveries

    async def mark_sent(
        self, delivery: CommunicationDelivery, provider_message_id: str | None = None
    ) -> None:
        delivery.status = CommunicationStatus.SENT.value
        delivery.sent_at = utc_now()
        delivery.attempt_count += 1
        delivery.last_error_code = None
        delivery.next_attempt_at = None
        delivery.lease_expires_at = None
        delivery.provider_message_id = provider_message_id

    async def mark_failed(
        self,
        delivery: CommunicationDelivery,
        error_code: str,
        *,
        max_attempts: int = 5,
        base_seconds: int = 30,
        max_seconds: int = 3600,
    ) -> None:
        delivery.attempt_count += 1
        delivery.last_error_code = error_code[:80]
        delivery.lease_expires_at = None
        if delivery.attempt_count >= max_attempts:
            delivery.status = CommunicationStatus.DEAD_LETTER.value
            delivery.next_attempt_at = None
            return
        delivery.status = CommunicationStatus.RETRY_PENDING.value
        delay = min(max_seconds, base_seconds * (2 ** max(delivery.attempt_count - 1, 0)))
        delivery.next_attempt_at = utc_now() + timedelta(seconds=delay)

    async def retry(self, delivery: CommunicationDelivery) -> None:
        if delivery.status not in {
            CommunicationStatus.FAILED.value,
            CommunicationStatus.DEAD_LETTER.value,
        }:
            raise CommunicationValidation("Only failed deliveries can be retried.")
        delivery.status = CommunicationStatus.RETRY_PENDING.value
        delivery.next_attempt_at = utc_now()
        delivery.lease_expires_at = None
        delivery.last_error_code = None
        delivery.attempt_count = 0

    async def statistics(self, tenant_id: UUID | None = None) -> dict[str, object]:
        scope = [CommunicationDelivery.tenant_id == tenant_id] if tenant_id is not None else []
        result = await self.session.execute(
            select(CommunicationDelivery.status, func.count(CommunicationDelivery.id))
            .where(*scope)
            .group_by(CommunicationDelivery.status)
        )
        counts = dict(result.all())
        oldest = await self.session.scalar(
            select(func.min(CommunicationDelivery.created_at)).where(
                *scope,
                CommunicationDelivery.status.in_(
                    [
                        CommunicationStatus.PENDING.value,
                        CommunicationStatus.RETRY_PENDING.value,
                        CommunicationStatus.PROCESSING.value,
                    ]
                ),
            )
        )
        now = utc_now()
        recent_sent = await self.session.scalar(
            select(func.count(CommunicationDelivery.id)).where(
                *scope,
                CommunicationDelivery.status == CommunicationStatus.SENT.value,
                CommunicationDelivery.sent_at >= now - timedelta(days=7),
            )
        )
        last_sent = await self.session.scalar(
            select(func.max(CommunicationDelivery.sent_at)).where(
                *scope, CommunicationDelivery.status == CommunicationStatus.SENT.value
            )
        )
        return {
            "pending": int(counts.get(CommunicationStatus.PENDING.value, 0)),
            "processing": int(counts.get(CommunicationStatus.PROCESSING.value, 0)),
            "retrying": int(counts.get(CommunicationStatus.RETRY_PENDING.value, 0)),
            "failed": int(counts.get(CommunicationStatus.FAILED.value, 0)),
            "dead_letter": int(counts.get(CommunicationStatus.DEAD_LETTER.value, 0)),
            "sent_recent": int(recent_sent or 0),
            "oldest_pending_age_seconds": (
                max(0, int((now - oldest).total_seconds())) if oldest else None
            ),
            "last_successful_dispatch": last_sent,
        }

    @staticmethod
    def stale_cutoff(days: int = 30) -> datetime:
        return datetime.now(UTC) - timedelta(days=days)
