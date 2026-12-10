"""Action lifecycle.

The state machine is the point. Without it, "closed" means whatever the
last person to touch a row decided it meant, and the performance score
built on top measures nothing.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.models import Action, ActionEvidence, ActionTransition
from app.domains.actions.triggers import (
    ActionTrigger,
    notification_permission_for,
    policy_for,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService

#: Action severity is about how fast someone must act; notification severity is
#: about how loud the row looks. Four levels map onto three.
_NOTIFICATION_SEVERITY = {
    "low": NotificationSeverity.INFO,
    "normal": NotificationSeverity.INFO,
    "high": NotificationSeverity.WARNING,
    "critical": NotificationSeverity.CRITICAL,
}

#: Allowed transitions. Anything absent is refused, which is what stops a
#: frontend from setting any status it likes.
TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"assigned", "acknowledged", "rejected"}),
    "assigned": frozenset({"acknowledged", "assigned", "rejected"}),
    "acknowledged": frozenset({"in_progress", "assigned", "rejected"}),
    "in_progress": frozenset({"pending_review", "assigned", "rejected"}),
    "pending_review": frozenset({"closed", "in_progress", "rejected"}),
    "closed": frozenset({"in_progress"}),  # reopening
    "rejected": frozenset({"open", "assigned"}),
}

TERMINAL = frozenset({"closed", "rejected"})


class ActionError(Exception):
    pass


class ActionNotFound(ActionError):
    pass


class InvalidTransition(ActionError):
    pass


class EvidenceRequired(ActionError):
    pass


class SelfReviewRefused(ActionError):
    pass


@dataclass(frozen=True, slots=True)
class Raised:
    action: Action
    created: bool


@dataclass(frozen=True, slots=True)
class ActionPage:
    items: list[Action]
    page: int
    page_size: int
    total: int
    overdue_count: int
    #: The instant the page was computed, so the transport layer reports the
    #: same overdue verdict the ordering used.
    now: datetime


class ActionService:
    def __init__(
        self,
        session: AsyncSession,
        actor_user_id: UUID | None = None,
        now=None,
        notifications: NotificationService | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self._now = now or (lambda: datetime.now(UTC))
        self.notifications = notifications

    def now(self) -> datetime:
        """The service's clock, so callers computing `is_overdue` for a
        response agree with the ordering the query used."""
        return self._now()

    # ------------------------------------------------------------- raising

    async def raise_action(
        self,
        *,
        tenant_id: UUID,
        trigger: ActionTrigger,
        dedupe_key: str,
        title: str,
        description: str | None = None,
        source_type: str | None = None,
        source_id: UUID | None = None,
        assigned_user_id: UUID | None = None,
    ) -> Raised:
        """Create the Action, or return the open one already tracking this.

        Detection repeats. A cycle count that runs nightly will re-detect the
        same variance every night; a put-away scan re-detects the same
        misplaced batch on every pass. Without idempotency the owner wakes up
        to ninety copies of one problem and stops reading any of them.
        """
        existing = await self.session.scalar(
            select(Action).where(
                Action.tenant_id == tenant_id,
                Action.dedupe_key == dedupe_key,
            )
        )
        if existing is not None:
            if existing.status in TERMINAL:
                # The condition came back after being resolved. Reopening is
                # a louder signal than a fresh Action: it says the fix did
                # not hold.
                await self.reopen(
                    tenant_id, existing.id, reason="condition detected again after closure"
                )
            return Raised(action=existing, created=False)

        policy = policy_for(trigger)
        now = self._now()
        action = Action(
            tenant_id=tenant_id,
            reference=await self._next_reference(tenant_id, now),
            trigger_code=trigger.value,
            severity=policy.severity,
            title=title,
            description=description,
            source_type=source_type,
            source_id=source_id,
            dedupe_key=dedupe_key,
            assigned_role=policy.role,
            assigned_user_id=assigned_user_id,
            created_by=self.actor_user_id,
            status="assigned" if assigned_user_id else "open",
            due_at=now + timedelta(hours=policy.sla_hours),
            requires_evidence=policy.requires_evidence,
        )
        self.session.add(action)
        await self.session.flush()
        await self._record(action, None, action.status, reason="raised")
        await self._notify(action, trigger, event="raised")
        return Raised(action=action, created=True)

    # --------------------------------------------------------- transitions

    async def assign(self, tenant_id: UUID, action_id: UUID, user_id: UUID) -> Action:
        action = await self._load(tenant_id, action_id)
        self._check(action, "assigned")
        action.assigned_user_id = user_id
        return await self._move(action, "assigned", reason=f"assigned to {user_id}")

    async def acknowledge(self, tenant_id: UUID, action_id: UUID) -> Action:
        action = await self._load(tenant_id, action_id)
        self._check(action, "acknowledged")
        action.acknowledged_at = self._now()
        return await self._move(action, "acknowledged")

    async def start(self, tenant_id: UUID, action_id: UUID) -> Action:
        action = await self._load(tenant_id, action_id)
        self._check(action, "in_progress")
        action.started_at = action.started_at or self._now()
        return await self._move(action, "in_progress")

    async def submit_for_review(self, tenant_id: UUID, action_id: UUID) -> Action:
        """Work is done; a second person decides whether it actually is."""
        action = await self._load(tenant_id, action_id)
        self._check(action, "pending_review")
        if action.requires_evidence and not await self._has_evidence(tenant_id, action_id):
            raise EvidenceRequired("This action cannot be submitted without evidence attached.")
        action.submitted_at = self._now()
        return await self._move(action, "pending_review")

    async def close(
        self,
        tenant_id: UUID,
        action_id: UUID,
        *,
        reviewer_id: UUID,
        note: str | None = None,
    ) -> Action:
        """Closure is a review decision, not a button the owner presses.

        Letting the person who did the work also sign it off makes the
        reopen rate the only real quality signal, and that is a lagging one.
        """
        action = await self._load(tenant_id, action_id)
        self._check(action, "closed")
        if action.requires_evidence and not await self._has_evidence(tenant_id, action_id):
            raise EvidenceRequired("This action cannot be closed without evidence attached.")
        if action.assigned_user_id is not None and action.assigned_user_id == reviewer_id:
            raise SelfReviewRefused(
                "The person who did the work cannot be the only one reviewing it."
            )
        action.reviewer_id = reviewer_id
        action.closure_note = note
        action.closed_at = self._now()
        return await self._move(action, "closed", reason=note)

    async def reject(self, tenant_id: UUID, action_id: UUID, reason: str) -> Action:
        """Not a real problem, or not ours. Keeps its history either way."""
        if not reason or not reason.strip():
            raise ActionError("Rejecting an action requires a reason.")
        action = await self._load(tenant_id, action_id)
        self._check(action, "rejected")
        action.closed_at = self._now()
        return await self._move(action, "rejected", reason=reason.strip())

    async def reopen(self, tenant_id: UUID, action_id: UUID, reason: str) -> Action:
        action = await self._load(tenant_id, action_id)
        self._check(action, "in_progress")
        action.reopened_count += 1
        action.closed_at = None
        action.submitted_at = None
        action.reviewer_id = None
        moved = await self._move(action, "in_progress", reason=f"reopened: {reason}")
        await self._notify(moved, ActionTrigger(moved.trigger_code), event="reopened")
        return moved

    async def excuse_delay(
        self, tenant_id: UUID, action_id: UUID, minutes: int, reason: str
    ) -> Action:
        """Time the owner did not control, excluded from their score.

        Waiting on a supplier is not the warehouse's fault, and a score that
        pretends otherwise teaches people to stop raising problems.
        """
        action = await self._load(tenant_id, action_id)
        action.excused_minutes += max(minutes, 0)
        if action.due_at is not None:
            action.due_at = action.due_at + timedelta(minutes=max(minutes, 0))
        await self._record(action, action.status, action.status, reason=f"excused: {reason}")
        return action

    # ------------------------------------------------------------ evidence

    async def attach_evidence(
        self,
        tenant_id: UUID,
        action_id: UUID,
        *,
        document_id: UUID | None = None,
        note: str | None = None,
    ) -> ActionEvidence:
        if document_id is None and not (note or "").strip():
            raise ActionError("Evidence needs a document or a note.")
        await self._load(tenant_id, action_id)
        evidence = ActionEvidence(
            tenant_id=tenant_id,
            action_id=action_id,
            document_id=document_id,
            note=(note or "").strip() or None,
            submitted_by=self.actor_user_id,
        )
        self.session.add(evidence)
        await self.session.flush()
        return evidence

    # ------------------------------------------------------------ queries

    async def overdue(self, tenant_id: UUID) -> list[Action]:
        now = self._now()
        result = await self.session.scalars(
            select(Action).where(
                Action.tenant_id == tenant_id,
                Action.closed_at.is_(None),
                Action.due_at.is_not(None),
                Action.due_at < now,
            )
        )
        return list(result)

    async def open_for_role(self, tenant_id: UUID, role: str) -> list[Action]:
        result = await self.session.scalars(
            select(Action).where(
                Action.tenant_id == tenant_id,
                Action.assigned_role == role,
                Action.status.not_in(("closed", "rejected")),
            )
        )
        return list(result)

    async def get(self, tenant_id: UUID, action_id: UUID) -> Action:
        return await self._load(tenant_id, action_id)

    async def history(self, tenant_id: UUID, action_id: UUID) -> list[ActionTransition]:
        result = await self.session.scalars(
            select(ActionTransition)
            .where(
                ActionTransition.tenant_id == tenant_id,
                ActionTransition.action_id == action_id,
            )
            .order_by(ActionTransition.sequence)
        )
        return list(result)

    async def evidence(self, tenant_id: UUID, action_id: UUID) -> list[ActionEvidence]:
        result = await self.session.scalars(
            select(ActionEvidence)
            .where(
                ActionEvidence.tenant_id == tenant_id,
                ActionEvidence.action_id == action_id,
            )
            .order_by(ActionEvidence.created_at)
        )
        return list(result)

    async def page(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        role: str | None = None,
        roles: tuple[str, ...] | None = None,
        assignee_id: UUID | None = None,
        status: str | None = None,
        open_only: bool = False,
        overdue_only: bool = False,
    ) -> ActionPage:
        """The queue, ordered the way someone working it needs to see it.

        Overdue first, then by severity, then oldest due date: the row most
        likely to cost something sits at the top. Sorting by created date
        would bury a critical excursion under a week of reorder reminders.
        """
        now = self._now()
        filters = [Action.tenant_id == tenant_id]
        if roles is not None:
            # An empty tuple means the caller may see nothing, which must
            # match no rows rather than every row.
            filters.append(Action.assigned_role.in_(roles) if roles else false())
        if role is not None:
            filters.append(Action.assigned_role == role)
        if assignee_id is not None:
            filters.append(Action.assigned_user_id == assignee_id)
        if status is not None:
            filters.append(Action.status == status)
        if open_only:
            filters.append(Action.status.not_in(("closed", "rejected")))
        if overdue_only:
            filters.extend(
                [Action.closed_at.is_(None), Action.due_at.is_not(None), Action.due_at < now]
            )

        total = int(
            await self.session.scalar(select(func.count()).select_from(Action).where(*filters)) or 0
        )
        overdue_count = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Action)
                .where(
                    *filters,
                    Action.closed_at.is_(None),
                    Action.due_at.is_not(None),
                    Action.due_at < now,
                )
            )
            or 0
        )
        is_late = case(
            (
                and_(
                    Action.closed_at.is_(None),
                    Action.due_at.is_not(None),
                    Action.due_at < now,
                ),
                0,
            ),
            else_=1,
        )
        severity_rank = case(
            {"critical": 0, "high": 1, "normal": 2, "low": 3},
            value=Action.severity,
            else_=4,
        )
        rows = await self.session.scalars(
            select(Action)
            .where(*filters)
            .order_by(is_late, severity_rank, Action.due_at.asc(), Action.created_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return ActionPage(
            items=list(rows),
            page=page,
            page_size=page_size,
            total=total,
            overdue_count=overdue_count,
            now=now,
        )

    # ------------------------------------------------------------ internal

    async def _load(self, tenant_id: UUID, action_id: UUID) -> Action:
        action = await self.session.scalar(
            select(Action).where(Action.tenant_id == tenant_id, Action.id == action_id)
        )
        if action is None:
            raise ActionNotFound("No such action in this tenant.")
        return action

    @staticmethod
    def _check(action: Action, target: str) -> None:
        allowed = TRANSITIONS.get(action.status, frozenset())
        if target not in allowed:
            raise InvalidTransition(
                f"An action that is {action.status} cannot move to {target}. "
                f"Allowed from here: {sorted(allowed) or 'nothing'}."
            )

    async def _move(self, action: Action, target: str, reason: str | None = None) -> Action:
        previous = action.status
        action.status = target
        await self._record(action, previous, target, reason=reason)
        return action

    async def _record(
        self, action: Action, previous: str | None, target: str, reason: str | None = None
    ) -> None:
        nxt = await self.session.scalar(
            select(func.coalesce(func.max(ActionTransition.sequence), 0) + 1).where(
                ActionTransition.tenant_id == action.tenant_id,
                ActionTransition.action_id == action.id,
            )
        )
        self.session.add(
            ActionTransition(
                tenant_id=action.tenant_id,
                action_id=action.id,
                sequence=int(nxt or 1),
                from_status=previous,
                to_status=target,
                actor_id=self.actor_user_id,
                reason=reason,
                occurred_at=self._now(),
            )
        )
        await self.session.flush()

    async def _notify(self, action: Action, trigger: ActionTrigger, *, event: str) -> None:
        """Put the Action in the right inbox.

        No fan-out loop: the permission chosen for the owning role is one the
        owner and the auditor also hold, so a single row reaches everyone who
        should see it. Notification is best-effort relative to the Action —
        the Action is the record, the notification is how someone finds out.
        """
        if self.notifications is None:
            return
        await self.notifications.emit(
            tenant_id=action.tenant_id,
            event_type=f"action.{event}",
            aggregate_type="action",
            aggregate_id=action.id,
            deduplication_key=f"action:{action.id}:{event}:{action.reopened_count}",
            notification_type=f"action.{event}",
            title=action.title[:160],
            message=(action.description or action.title)[:500],
            severity=_NOTIFICATION_SEVERITY[action.severity],
            required_permission=notification_permission_for(trigger),
            entity_type="action",
            entity_id=action.id,
            metadata={
                "reference": action.reference,
                "trigger_code": action.trigger_code,
                "assigned_role": action.assigned_role,
                "due_at": action.due_at.isoformat() if action.due_at else None,
            },
        )

    async def _has_evidence(self, tenant_id: UUID, action_id: UUID) -> bool:
        count = await self.session.scalar(
            select(func.count())
            .select_from(ActionEvidence)
            .where(ActionEvidence.tenant_id == tenant_id, ActionEvidence.action_id == action_id)
        )
        return bool(count)

    async def _next_reference(self, tenant_id: UUID, now: datetime) -> str:
        """Human-readable handle, for talking about it on the phone.

        Deliberately not gapless: an Action is not a fiscal document, and
        paying the cost of a locked sequence here would buy nothing.
        """
        year = now.year
        count = await self.session.scalar(
            select(func.count())
            .select_from(Action)
            .where(Action.tenant_id == tenant_id, func.extract("year", Action.created_at) == year)
        )
        return f"ACT-{year}-{(count or 0) + 1:05d}"
