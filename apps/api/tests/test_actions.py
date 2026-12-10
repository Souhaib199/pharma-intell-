"""Action lifecycle: idempotent detection, controlled closure, honest overdue.

The performance view Sohaib asked for is computed from this data, so the
tests that matter are the ones about data nobody can forge: a closure that
needs a second person, a transition log that records every move, and an
overdue flag that cannot be set by changing a status.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.metadata  # noqa: F401
from app.db.base import Base
from app.domains.actions.models import Action, ActionTransition
from app.domains.actions.service import (
    ActionError,
    ActionNotFound,
    ActionService,
    EvidenceRequired,
    InvalidTransition,
    SelfReviewRefused,
)
from app.domains.actions.triggers import (
    ROLE_NOTIFICATION_PERMISSION,
    TRIGGER_POLICIES,
    ActionTrigger,
    notification_permission_for,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.rbac.role_templates import ROLE_TEMPLATES, permissions_for

pytestmark = pytest.mark.anyio

TENANT = uuid4()
OTHER_TENANT = uuid4()


class Clock:
    def __init__(self, start: datetime | None = None) -> None:
        self._at = start or datetime(2026, 3, 1, 8, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self._at

    def advance(self, **kwargs) -> None:
        self._at += timedelta(**kwargs)


class RecordingNotifier:
    """Stands in for NotificationService.

    What is under test here is the routing decision — which permission and
    which severity the Action hands over — not whether a notification row
    persists, which the notification tests already cover.
    """

    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def emit(self, **kwargs):
        self.calls.append(kwargs)
        return None


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            Base.metadata.create_all,
            tables=[
                Base.metadata.tables["actions"],
                Base.metadata.tables["action_transitions"],
                Base.metadata.tables["action_evidence"],
                # Assignment writes the assignee's name into the transition
                # log, so the table it reads that from has to exist. Left
                # empty on purpose: an id with no row falls back to the id,
                # and that fallback is worth exercising here.
                Base.metadata.tables["users"],
            ],
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


async def _raise(service: ActionService, *, key: str = "batch-1", **kwargs):
    return await service.raise_action(
        tenant_id=kwargs.pop("tenant_id", TENANT),
        trigger=kwargs.pop("trigger", ActionTrigger.BATCH_UNRELEASED_IN_SELLABLE_LOCATION),
        dedupe_key=key,
        title=kwargs.pop("title", "Batch in a sellable location without release"),
        **kwargs,
    )


# --------------------------------------------------------------- detection


async def test_raising_the_same_condition_twice_yields_one_action(session) -> None:
    """A nightly detector must not produce a new row every night."""
    service = ActionService(session, now=Clock())
    first = await _raise(service)
    second = await _raise(service)

    assert first.created is True
    assert second.created is False
    assert first.action.id == second.action.id
    assert len((await session.scalars(select(Action))).all()) == 1


async def test_different_conditions_are_different_actions(session) -> None:
    service = ActionService(session, now=Clock())
    a = await _raise(service, key="batch-1")
    b = await _raise(service, key="batch-2")
    assert a.action.id != b.action.id


async def test_due_date_comes_from_the_trigger_policy(session) -> None:
    clock = Clock()
    service = ActionService(session, now=clock)
    raised = await _raise(service, trigger=ActionTrigger.TEMPERATURE_EXCURSION, key="cold-1")
    policy = TRIGGER_POLICIES[ActionTrigger.TEMPERATURE_EXCURSION]
    assert raised.action.due_at == clock() + timedelta(hours=policy.sla_hours)
    assert raised.action.severity == "critical"
    assert raised.action.assigned_role == "quality_pharmacist"


async def test_an_action_raised_with_an_assignee_starts_assigned(session) -> None:
    service = ActionService(session, now=Clock())
    raised = await _raise(service, assigned_user_id=uuid4())
    assert raised.action.status == "assigned"


async def test_references_are_sequential_within_a_tenant(session) -> None:
    service = ActionService(session, now=Clock())
    first = await _raise(service, key="a")
    second = await _raise(service, key="b")
    mine = await _raise(service, key="c", tenant_id=OTHER_TENANT)

    assert first.action.reference == "ACT-2026-00001"
    assert second.action.reference == "ACT-2026-00002"
    # Another tenant's numbering is its own.
    assert mine.action.reference == "ACT-2026-00001"


# -------------------------------------------------------------- transitions


async def test_the_whole_path_from_detection_to_closure(session) -> None:
    clock = Clock()
    worker, reviewer = uuid4(), uuid4()
    service = ActionService(session, actor_user_id=worker, now=clock)

    action = (await _raise(service)).action
    await service.assign(TENANT, action.id, worker)
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.attach_evidence(TENANT, action.id, note="released after lab check")
    await service.submit_for_review(TENANT, action.id)
    closed = await service.close(TENANT, action.id, reviewer_id=reviewer, note="verified")

    assert closed.status == "closed"
    assert closed.reviewer_id == reviewer
    assert closed.closed_at == clock()
    assert closed.acknowledged_at is not None
    assert closed.started_at is not None

    log = (
        await session.scalars(
            select(ActionTransition)
            .where(ActionTransition.action_id == action.id)
            .order_by(ActionTransition.sequence)
        )
    ).all()
    assert [t.to_status for t in log] == [
        "open",
        "assigned",
        "acknowledged",
        "in_progress",
        "pending_review",
        "closed",
    ]


async def test_a_status_cannot_be_skipped(session) -> None:
    """Without this, "closed" means whatever the last caller decided."""
    service = ActionService(session, now=Clock())
    action = (await _raise(service)).action
    with pytest.raises(InvalidTransition):
        await service.close(TENANT, action.id, reviewer_id=uuid4())


async def test_work_cannot_be_submitted_without_the_evidence_its_policy_demands(
    session,
) -> None:
    service = ActionService(session, now=Clock())
    action = (await _raise(service)).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    with pytest.raises(EvidenceRequired):
        await service.submit_for_review(TENANT, action.id)


async def test_a_trigger_that_needs_no_evidence_closes_without_it(session) -> None:
    reviewer = uuid4()
    service = ActionService(session, now=Clock())
    action = (await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-9")).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.submit_for_review(TENANT, action.id)
    closed = await service.close(TENANT, action.id, reviewer_id=reviewer)
    assert closed.status == "closed"


async def test_the_person_who_did_the_work_cannot_sign_it_off(session) -> None:
    """Self-review makes the reopen rate the only quality signal, and that
    is a lagging one."""
    worker = uuid4()
    service = ActionService(session, actor_user_id=worker, now=Clock())
    action = (await _raise(service)).action
    await service.assign(TENANT, action.id, worker)
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.attach_evidence(TENANT, action.id, note="done")
    await service.submit_for_review(TENANT, action.id)
    with pytest.raises(SelfReviewRefused):
        await service.close(TENANT, action.id, reviewer_id=worker)


async def test_rejecting_requires_a_reason(session) -> None:
    service = ActionService(session, now=Clock())
    action = (await _raise(service)).action
    with pytest.raises(ActionError):
        await service.reject(TENANT, action.id, "   ")
    rejected = await service.reject(TENANT, action.id, "duplicate of ACT-2026-00001")
    assert rejected.status == "rejected"
    assert rejected.closed_at is not None


async def test_reopening_keeps_the_history_and_counts_against_quality(session) -> None:
    reviewer = uuid4()
    service = ActionService(session, now=Clock())
    action = (await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-1")).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.submit_for_review(TENANT, action.id)
    await service.close(TENANT, action.id, reviewer_id=reviewer)

    reopened = await service.reopen(TENANT, action.id, reason="customer still unpaid")
    assert reopened.status == "in_progress"
    assert reopened.reopened_count == 1
    assert reopened.closed_at is None
    assert reopened.reviewer_id is None

    log = (
        await session.scalars(
            select(ActionTransition).where(ActionTransition.action_id == action.id)
        )
    ).all()
    assert len(log) == 6  # nothing was rewritten


async def test_a_condition_detected_again_after_closure_reopens_rather_than_duplicates(
    session,
) -> None:
    """The fix did not hold. That is a louder signal than a fresh Action."""
    reviewer = uuid4()
    service = ActionService(session, now=Clock())
    action = (await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-7")).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.submit_for_review(TENANT, action.id)
    await service.close(TENANT, action.id, reviewer_id=reviewer)

    again = await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-7")
    assert again.created is False
    assert again.action.id == action.id
    assert again.action.status == "in_progress"
    assert again.action.reopened_count == 1
    assert len((await session.scalars(select(Action))).all()) == 1


async def test_an_action_from_another_tenant_is_not_found(session) -> None:
    service = ActionService(session, now=Clock())
    action = (await _raise(service)).action
    with pytest.raises(ActionNotFound):
        await service.acknowledge(OTHER_TENANT, action.id)


# ----------------------------------------------------------------- overdue


async def test_overdue_is_computed_so_an_action_can_be_both_in_progress_and_late(
    session,
) -> None:
    clock = Clock()
    service = ActionService(session, now=clock)
    action = (await _raise(service)).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)

    assert action.is_overdue_at(clock()) is False
    clock.advance(hours=5)  # the SLA for this trigger is 4 hours
    assert action.status == "in_progress"
    assert action.is_overdue_at(clock()) is True


async def test_a_closed_action_is_never_overdue(session) -> None:
    clock = Clock()
    reviewer = uuid4()
    service = ActionService(session, now=clock)
    action = (await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-2")).action
    await service.acknowledge(TENANT, action.id)
    await service.start(TENANT, action.id)
    await service.submit_for_review(TENANT, action.id)
    await service.close(TENANT, action.id, reviewer_id=reviewer)

    clock.advance(days=30)
    assert action.is_overdue_at(clock()) is False


async def test_the_overdue_query_returns_only_open_past_due_work(session) -> None:
    clock = Clock()
    service = ActionService(session, now=clock)
    late = (await _raise(service, key="late")).action
    await _raise(service, trigger=ActionTrigger.NEAR_EXPIRY_AT_RISK, key="soon")

    clock.advance(hours=5)  # past the 4-hour SLA, inside the 72-hour one
    overdue = await service.overdue(TENANT)
    assert [a.id for a in overdue] == [late.id]


async def test_delay_outside_the_owners_control_is_excused_not_counted(session) -> None:
    """Waiting on a supplier is not the warehouse's fault, and a score that
    pretends otherwise teaches people to stop raising problems."""
    clock = Clock()
    service = ActionService(session, now=clock)
    action = (await _raise(service)).action
    original_due = action.due_at

    await service.excuse_delay(TENANT, action.id, 180, reason="supplier closed for the weekend")

    assert action.excused_minutes == 180
    assert action.due_at == original_due + timedelta(minutes=180)
    clock.advance(hours=5)
    assert action.is_overdue_at(clock()) is False

    log = (
        await session.scalars(
            select(ActionTransition).where(ActionTransition.action_id == action.id)
        )
    ).all()
    assert any("excused" in (t.reason or "") for t in log)


async def test_open_work_for_a_role_excludes_what_is_finished(session) -> None:
    reviewer = uuid4()
    service = ActionService(session, now=Clock())
    kept = (await _raise(service, key="open-one")).action
    done = (await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-3")).action
    await service.acknowledge(TENANT, done.id)
    await service.start(TENANT, done.id)
    await service.submit_for_review(TENANT, done.id)
    await service.close(TENANT, done.id, reviewer_id=reviewer)

    assert [a.id for a in await service.open_for_role(TENANT, "quality_pharmacist")] == [kept.id]
    assert await service.open_for_role(TENANT, "comptable") == []


# ------------------------------------------------------------------ routing


async def test_every_trigger_routes_to_a_role_that_exists(session) -> None:
    """A policy naming a role nobody has is an Action nobody receives."""
    for trigger, policy in TRIGGER_POLICIES.items():
        assert policy.role in ROLE_TEMPLATES, f"{trigger} is assigned to an unknown role"
        assert policy.role in ROLE_NOTIFICATION_PERMISSION, f"{trigger} has no inbox"


async def test_the_owner_and_the_auditor_see_every_action(session) -> None:
    """Sohaib's requirement — the admin sees everything — holds because of
    the permission model, not because this module fans out to him."""
    owner = permissions_for("owner")
    auditor = permissions_for("auditor")
    for trigger, policy in TRIGGER_POLICIES.items():
        permission = notification_permission_for(trigger)
        assert permission in owner, f"the owner would not see {trigger}"
        assert permission in auditor, f"the auditor would not see {trigger}"
        assert permission in permissions_for(policy.role), (
            f"{policy.role} would not see its own {trigger}"
        )


async def test_raising_an_action_notifies_the_role_that_owns_it(session) -> None:
    notifier = RecordingNotifier()
    service = ActionService(session, now=Clock(), notifications=notifier)
    raised = await _raise(service)

    assert len(notifier.calls) == 1
    call = notifier.calls[0]
    assert call["required_permission"] == "quality.read"
    assert call["severity"] is NotificationSeverity.CRITICAL
    assert call["entity_id"] == raised.action.id
    assert call["metadata"]["reference"] == raised.action.reference


async def test_a_repeat_detection_does_not_notify_again(session) -> None:
    """Ninety copies of one problem is how an owner learns to ignore the bell."""
    notifier = RecordingNotifier()
    service = ActionService(session, now=Clock(), notifications=notifier)
    await _raise(service)
    await _raise(service)
    assert len(notifier.calls) == 1


async def test_severity_maps_onto_the_notification_scale(session) -> None:
    notifier = RecordingNotifier()
    service = ActionService(session, now=Clock(), notifications=notifier)
    await _raise(service, trigger=ActionTrigger.PAYMENT_OVERDUE, key="inv-4")
    assert notifier.calls[-1]["severity"] is NotificationSeverity.INFO
    await _raise(service, trigger=ActionTrigger.DELIVERY_FAILED, key="dlv-1")
    assert notifier.calls[-1]["severity"] is NotificationSeverity.WARNING


async def test_evidence_needs_a_document_or_a_note(session) -> None:
    service = ActionService(session, now=Clock())
    action = (await _raise(service)).action
    with pytest.raises(ActionError):
        await service.attach_evidence(TENANT, action.id, note="  ")
    evidence = await service.attach_evidence(TENANT, action.id, document_id=uuid4())
    assert evidence.action_id == action.id


async def test_the_history_is_ordered_by_sequence_not_by_clock(session) -> None:
    """Two moves in the same instant must still have an order. A UUID primary
    key breaks that tie at random, which makes the audit trail unreadable."""
    clock = Clock()  # deliberately frozen
    worker = uuid4()
    service = ActionService(session, actor_user_id=worker, now=clock)
    action = (await _raise(service)).action
    await service.assign(TENANT, action.id, worker)
    await service.acknowledge(TENANT, action.id)

    log = (
        await session.scalars(
            select(ActionTransition)
            .where(ActionTransition.action_id == action.id)
            .order_by(ActionTransition.sequence)
        )
    ).all()
    assert [t.sequence for t in log] == [1, 2, 3]
    assert len({t.occurred_at for t in log}) == 1  # same instant, still ordered
    assert [t.to_status for t in log] == ["open", "assigned", "acknowledged"]
