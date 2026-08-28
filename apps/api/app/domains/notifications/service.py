from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.notifications.models import (
    ApplicationEvent,
    EventStatus,
    Notification,
    NotificationAudience,
    NotificationSeverity,
)


@dataclass(frozen=True, slots=True)
class NotificationPageResult:
    items: list[Notification]
    page: int
    page_size: int
    total: int
    unread_count: int


class NotificationValidation(Exception):
    pass


class NotificationService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID) -> None:
        self.session = session
        self.actor_user_id = actor_user_id

    async def emit(
        self,
        *,
        tenant_id: UUID,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID | None,
        deduplication_key: str,
        notification_type: str,
        title: str,
        message: str,
        severity: NotificationSeverity,
        required_permission: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ApplicationEvent:
        if len(title) > 160 or len(message) > 500 or len(deduplication_key) > 180:
            raise NotificationValidation("Notification content exceeds the supported limits.")
        safe_metadata = self._safe_metadata(metadata or {})
        event = await self.session.scalar(
            select(ApplicationEvent).where(
                ApplicationEvent.tenant_id == tenant_id,
                ApplicationEvent.deduplication_key == deduplication_key,
            )
        )
        if event is not None:
            return event
        event = ApplicationEvent(
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            deduplication_key=deduplication_key,
            event_metadata=safe_metadata,
            status=EventStatus.PROCESSED.value,
            processed_at=utc_now(),
            attempts=1,
        )
        self.session.add(event)
        await self.session.flush()
        notification = Notification(
            tenant_id=tenant_id,
            user_id=None,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity.value,
            required_permission=required_permission,
            entity_type=entity_type,
            entity_id=entity_id,
            deduplication_key=deduplication_key,
        )
        self.session.add(notification)
        await self.session.flush()
        return event

    async def emit_portal_for_pharmacy(
        self,
        *,
        tenant_id: UUID,
        pharmacy_id: UUID,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        notification_type: str,
        title: str,
        message: str,
        severity: NotificationSeverity,
        entity_type: str,
        entity_id: UUID,
        event_key_suffix: str | None = None,
    ) -> ApplicationEvent:
        """Create one safe, deduplicated notification per active pharmacy member."""
        from app.domains.portal.models import (
            PharmacyMembership,
            PortalMembershipStatus,
            PortalUser,
            PortalUserStatus,
        )

        event_key = f"portal:{event_type}:{aggregate_type}:{aggregate_id}"
        if event_key_suffix:
            event_key = f"{event_key}:{event_key_suffix}"
        event = await self.session.scalar(
            select(ApplicationEvent).where(
                ApplicationEvent.tenant_id == tenant_id,
                ApplicationEvent.deduplication_key == event_key,
            )
        )
        if event is None:
            event = ApplicationEvent(
                tenant_id=tenant_id,
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                deduplication_key=event_key,
                event_metadata={},
                status=EventStatus.PROCESSED.value,
                processed_at=utc_now(),
                attempts=1,
            )
            self.session.add(event)
            await self.session.flush()

        members = await self.session.execute(
            select(PharmacyMembership.portal_user_id)
            .join(PortalUser, PortalUser.id == PharmacyMembership.portal_user_id)
            .where(
                PharmacyMembership.tenant_id == tenant_id,
                PharmacyMembership.pharmacy_id == pharmacy_id,
                PharmacyMembership.status == PortalMembershipStatus.ACTIVE.value,
                PortalUser.status == PortalUserStatus.ACTIVE.value,
            )
        )
        for (portal_user_id,) in members.all():
            notification_key = f"{event_key}:{portal_user_id}"
            exists = await self.session.scalar(
                select(Notification.id).where(
                    Notification.tenant_id == tenant_id,
                    Notification.deduplication_key == notification_key,
                )
            )
            if exists is not None:
                continue
            self.session.add(
                Notification(
                    tenant_id=tenant_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    severity=severity.value,
                    audience=NotificationAudience.PORTAL.value,
                    required_permission="notification.read",
                    portal_user_id=portal_user_id,
                    pharmacy_id=pharmacy_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    deduplication_key=notification_key,
                )
            )
        await self.session.flush()
        return event

    async def emit_portal_for_institution(
        self,
        *,
        tenant_id: UUID,
        workspace_id: UUID,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        event_key: str,
        title: str,
        message: str,
        severity: NotificationSeverity,
        required_permission: str,
    ) -> ApplicationEvent:
        """Create customer-safe notifications for one institutional workspace."""
        from app.domains.customer_segments.models import WorkspaceMembership
        from app.domains.portal.models import PortalUser, PortalUserStatus

        event = await self.session.scalar(
            select(ApplicationEvent).where(
                ApplicationEvent.tenant_id == tenant_id,
                ApplicationEvent.deduplication_key == event_key,
            )
        )
        if event is None:
            event = ApplicationEvent(
                tenant_id=tenant_id,
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                deduplication_key=event_key,
                event_metadata={"workspace_id": str(workspace_id)},
                status=EventStatus.PROCESSED.value,
                processed_at=utc_now(),
                attempts=1,
            )
            self.session.add(event)
            await self.session.flush()

        members = await self.session.execute(
            select(WorkspaceMembership.portal_user_id)
            .join(PortalUser, PortalUser.id == WorkspaceMembership.portal_user_id)
            .where(
                WorkspaceMembership.tenant_id == tenant_id,
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == "active",
                PortalUser.status == PortalUserStatus.ACTIVE.value,
            )
        )
        for (portal_user_id,) in members.all():
            notification_key = f"{event_key}:{portal_user_id}"
            exists = await self.session.scalar(
                select(Notification.id).where(
                    Notification.tenant_id == tenant_id,
                    Notification.deduplication_key == notification_key,
                )
            )
            if exists is not None:
                continue
            self.session.add(
                Notification(
                    tenant_id=tenant_id,
                    notification_type=event_type,
                    title=title,
                    message=message,
                    severity=severity.value,
                    audience=NotificationAudience.PORTAL.value,
                    required_permission=required_permission,
                    portal_user_id=portal_user_id,
                    institution_workspace_id=workspace_id,
                    entity_type=aggregate_type,
                    entity_id=aggregate_id,
                    deduplication_key=notification_key,
                )
            )
        await self.session.flush()
        return event

    async def list_notifications(
        self,
        tenant_id: UUID,
        permissions: frozenset[str],
        *,
        page: int,
        page_size: int,
        unread_only: bool = False,
    ) -> NotificationPageResult:
        if page < 1 or page_size < 1 or page_size > 100:
            raise NotificationValidation("Invalid pagination parameters.")
        visibility = Notification.required_permission.in_(permissions)
        base = select(Notification).where(
            Notification.tenant_id == tenant_id,
            Notification.audience == NotificationAudience.INTERNAL.value,
            visibility,
            or_(Notification.user_id.is_(None), Notification.user_id == self.actor_user_id),
        )
        if unread_only:
            base = base.where(Notification.read_at.is_(None))
        total = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        unread = int(
            await self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.tenant_id == tenant_id,
                    Notification.audience == NotificationAudience.INTERNAL.value,
                    visibility,
                    or_(Notification.user_id.is_(None), Notification.user_id == self.actor_user_id),
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )
        result = await self.session.execute(
            base.order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return NotificationPageResult(list(result.scalars().all()), page, page_size, total, unread)

    async def unread_count(self, tenant_id: UUID, permissions: frozenset[str]) -> int:
        return int(
            await self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.tenant_id == tenant_id,
                    Notification.audience == NotificationAudience.INTERNAL.value,
                    Notification.required_permission.in_(permissions),
                    or_(Notification.user_id.is_(None), Notification.user_id == self.actor_user_id),
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )

    async def mark_read(
        self, tenant_id: UUID, notification_id: UUID, permissions: frozenset[str]
    ) -> bool:
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.tenant_id == tenant_id,
                Notification.audience == NotificationAudience.INTERNAL.value,
                Notification.id == notification_id,
                Notification.required_permission.in_(permissions),
                or_(Notification.user_id.is_(None), Notification.user_id == self.actor_user_id),
                Notification.read_at.is_(None),
            )
            .values(read_at=utc_now(), updated_at=utc_now())
        )
        return bool(result.rowcount)

    async def mark_all_read(self, tenant_id: UUID, permissions: frozenset[str]) -> int:
        now = utc_now()
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.tenant_id == tenant_id,
                Notification.audience == NotificationAudience.INTERNAL.value,
                Notification.required_permission.in_(permissions),
                or_(Notification.user_id.is_(None), Notification.user_id == self.actor_user_id),
                Notification.read_at.is_(None),
            )
            .values(read_at=now, updated_at=now)
        )
        return int(result.rowcount or 0)

    @staticmethod
    def _safe_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
        if len(metadata) > 12:
            raise NotificationValidation("Event metadata contains too many fields.")
        safe: dict[str, Any] = {}
        for key, value in metadata.items():
            if len(key) > 64 or not isinstance(value, (str, int, bool, float, type(None))):
                raise NotificationValidation("Event metadata contains an unsupported value.")
            if isinstance(value, str) and len(value) > 160:
                raise NotificationValidation("Event metadata contains an oversized value.")
            safe[key] = value
        return safe
