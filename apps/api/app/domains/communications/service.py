"""Transactional communication intent and bounded delivery bookkeeping."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.communications.models import CommunicationDelivery, CommunicationStatus


class CommunicationValidation(Exception):
    pass


class CommunicationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enqueue(
        self,
        *,
        tenant_id: UUID | None,
        recipient_type: str,
        recipient_id: UUID,
        template_key: str,
        provider: str,
        deduplication_key: str,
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
        delivery = CommunicationDelivery(
            tenant_id=tenant_id,
            recipient_type=recipient_type,
            recipient_id=recipient_id,
            template_key=template_key,
            deduplication_key=deduplication_key,
            provider=provider,
            status=CommunicationStatus.PENDING.value,
            next_attempt_at=utc_now(),
        )
        self.session.add(delivery)
        await self.session.flush()
        return delivery

    async def pending(self, limit: int = 25) -> list[CommunicationDelivery]:
        if limit < 1 or limit > 100:
            raise CommunicationValidation("Communication batch size is invalid.")
        now = utc_now()
        rows = await self.session.scalars(
            select(CommunicationDelivery)
            .where(
                CommunicationDelivery.status.in_(
                    [CommunicationStatus.PENDING.value, CommunicationStatus.FAILED.value]
                ),
                or_(
                    CommunicationDelivery.next_attempt_at.is_(None),
                    CommunicationDelivery.next_attempt_at <= now,
                ),
            )
            .order_by(CommunicationDelivery.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(rows.all())

    async def mark_sent(self, delivery: CommunicationDelivery) -> None:
        delivery.status = CommunicationStatus.SENT.value
        delivery.sent_at = utc_now()
        delivery.attempt_count += 1
        delivery.last_error_code = None
        delivery.next_attempt_at = None

    async def mark_failed(self, delivery: CommunicationDelivery, error_code: str) -> None:
        delivery.status = CommunicationStatus.FAILED.value
        delivery.attempt_count += 1
        delivery.last_error_code = error_code[:80]
        delivery.next_attempt_at = utc_now() + timedelta(
            seconds=min(3600, 2 ** min(delivery.attempt_count, 10))
        )

    @staticmethod
    def stale_cutoff(days: int = 30) -> datetime:
        return datetime.now(UTC) - timedelta(days=days)
