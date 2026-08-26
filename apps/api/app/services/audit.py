"""Append-only tenant security audit persistence and read operations."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent

AUDIT_PAGE_SIZE_MAX = 100
SAFE_METADATA_KEYS = frozenset({"permission_code", "role_id"})


class AuditNotFound(Exception):
    """An audit event is absent or outside the current tenant."""


class AuditValidation(Exception):
    """An audit read request is outside the supported contract."""


@dataclass(frozen=True, slots=True)
class AuditPageResult:
    items: list[AuditEvent]
    page: int
    page_size: int
    total: int


class AuditService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record_event(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID,
        action_code: AuditActionCode,
        target_type: str,
        target_id: UUID | None,
        request_id: str,
        metadata: dict[str, str] | None = None,
    ) -> AuditEvent:
        safe_metadata = dict(metadata or {})
        unexpected_keys = set(safe_metadata) - SAFE_METADATA_KEYS
        if unexpected_keys:
            raise AuditValidation("Audit metadata contains an unsupported field.")
        if any(not isinstance(value, str) or len(value) > 128 for value in safe_metadata.values()):
            raise AuditValidation("Audit metadata contains an unsafe value.")

        event = AuditEvent(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action_code=action_code.value,
            target_type=target_type,
            target_id=target_id,
            request_id=request_id,
            occurred_at=utc_now(),
            event_metadata=safe_metadata,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_tenant_events(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        action_code: AuditActionCode | None = None,
        actor_user_id: UUID | None = None,
        target_type: str | None = None,
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
    ) -> AuditPageResult:
        self._validate_pagination(page, page_size)
        if occurred_from and occurred_to and occurred_from > occurred_to:
            raise AuditValidation("The audit date range is invalid.")

        statement = select(AuditEvent).where(AuditEvent.tenant_id == tenant_id)
        if action_code is not None:
            statement = statement.where(AuditEvent.action_code == action_code.value)
        if actor_user_id is not None:
            statement = statement.where(AuditEvent.actor_user_id == actor_user_id)
        if target_type is not None:
            statement = statement.where(AuditEvent.target_type == target_type)
        if occurred_from is not None:
            statement = statement.where(AuditEvent.occurred_at >= occurred_from)
        if occurred_to is not None:
            statement = statement.where(AuditEvent.occurred_at <= occurred_to)

        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return AuditPageResult(
            items=list(result.scalars().all()),
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_tenant_event(self, tenant_id: UUID, event_id: UUID) -> AuditEvent:
        result = await self.session.execute(
            select(AuditEvent).where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.id == event_id,
            )
        )
        event = result.scalar_one_or_none()
        if event is None:
            raise AuditNotFound
        return event

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > AUDIT_PAGE_SIZE_MAX:
            raise AuditValidation("Invalid pagination parameters.")
