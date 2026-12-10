"""Action queue over HTTP, including the part that decides whose business it is.

These run against a real ActionService on in-memory SQLite rather than a fake,
because the thing worth testing is the wiring: that the permission gate and the
scope check together stop the order desk from closing a quality action.
"""

from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.metadata  # noqa: F401
from app.api.dependencies import get_action_service, get_current_actor
from app.db.base import Base
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.rbac.permissions import PermissionCode as P
from app.domains.rbac.role_templates import permissions_for
from app.main import create_app
from app.services.authorization import CurrentActor

pytestmark = pytest.mark.anyio

TENANT = uuid4()


@pytest.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            Base.metadata.create_all,
            tables=[
                Base.metadata.tables["actions"],
                Base.metadata.tables["action_transitions"],
                Base.metadata.tables["action_evidence"],
                # The endpoint resolves an owner's id to a name, so the
                # table it reads from has to exist. Left empty: an id with
                # no row yields no name, which is what these tests want —
                # they are about the state machine, not the labelling.
                Base.metadata.tables["users"],
            ],
        )
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


class Client:
    """One app, one session, one actor that the test can swap."""

    def __init__(self, app, session: AsyncSession, actor: CurrentActor) -> None:
        self.app = app
        self.session = session
        self.actor = actor

    def become(self, role: str, user_id: UUID | None = None) -> None:
        self.actor = CurrentActor(
            user_id=user_id or uuid4(),
            tenant_id=TENANT,
            permissions=frozenset(permissions_for(role)),
        )
        self.app.dependency_overrides[get_current_actor] = lambda: self.actor

    async def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        transport = httpx.ASGITransport(app=self.app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await c.request(method, path, **kwargs)


@pytest.fixture
async def client(factory):
    app = create_app()
    async with factory() as session:
        service = ActionService(session)
        c = Client(app, session, CurrentActor(user_id=uuid4(), tenant_id=TENANT))
        c.become("owner")
        app.dependency_overrides[get_action_service] = lambda: service
        c.service = service
        yield c
    app.dependency_overrides.clear()


async def _seed(client: Client, trigger: ActionTrigger, key: str, title: str = "Needs a look"):
    raised = await client.service.raise_action(
        tenant_id=TENANT, trigger=trigger, dedupe_key=key, title=title
    )
    await client.session.commit()
    return raised.action


# ------------------------------------------------------------------- reading


async def test_the_queue_puts_overdue_and_critical_work_first(client) -> None:
    await _seed(client, ActionTrigger.REORDER_POINT_BREACHED, "reorder-1", "Reorder paracetamol")
    await _seed(client, ActionTrigger.TEMPERATURE_EXCURSION, "cold-1", "Cold room excursion")

    response = await client.request("GET", "/api/v1/actions")
    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert [item["title"] for item in body["items"]] == [
        "Cold room excursion",
        "Reorder paracetamol",
    ]
    assert body["total"] == 2


async def test_the_detail_carries_the_history(client) -> None:
    action = await _seed(client, ActionTrigger.PAYMENT_OVERDUE, "inv-1")
    response = await client.request("GET", f"/api/v1/actions/{action.id}")
    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert body["reference"] == action.reference
    assert [t["to_status"] for t in body["transitions"]] == ["open"]
    assert body["is_overdue"] is False


async def test_an_unknown_action_is_not_found(client) -> None:
    response = await client.request("GET", f"/api/v1/actions/{uuid4()}")
    assert response.status_code == HTTPStatus.NOT_FOUND


async def test_reading_the_queue_needs_the_permission(client) -> None:
    client.actor = CurrentActor(user_id=uuid4(), tenant_id=TENANT, permissions=frozenset())
    client.app.dependency_overrides[get_current_actor] = lambda: client.actor
    response = await client.request("GET", "/api/v1/actions")
    assert response.status_code == HTTPStatus.FORBIDDEN


# ----------------------------------------------------------------- authority


async def test_the_order_desk_cannot_reach_into_a_quality_action(client) -> None:
    """Different functions, different queues. The desk holds neither
    quality.read nor actions.review, and either one alone would stop it."""
    action = await _seed(client, ActionTrigger.CERTIFICATE_MISSING, "cert-1")
    client.become("order_desk")

    detail = await client.request("GET", f"/api/v1/actions/{action.id}")
    assert detail.status_code == HTTPStatus.FORBIDDEN

    queue = await client.request("GET", "/api/v1/actions")
    assert queue.json()["items"] == []


async def test_the_warehouse_cannot_close_its_own_variance(client) -> None:
    """A count variance is raised for approval, never written off by the
    person who counted."""
    action = await _seed(client, ActionTrigger.STOCK_COUNT_VARIANCE, "count-1")
    client.become("warehouse")
    response = await client.request("POST", f"/api/v1/actions/{action.id}/close", json={})
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert P.ACTIONS_REVIEW.value not in permissions_for("warehouse")


async def test_the_owner_cannot_do_the_work_only_review_it(client) -> None:
    action = await _seed(client, ActionTrigger.PAYMENT_OVERDUE, "inv-2")
    response = await client.request("POST", f"/api/v1/actions/{action.id}/acknowledge")
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert P.ACTIONS_WORK.value not in permissions_for("owner")


# ---------------------------------------------------------------- the path


async def test_a_comptable_works_an_invoice_action_and_the_owner_closes_it(client) -> None:
    action = await _seed(client, ActionTrigger.RECEIPT_MISMATCH, "rec-1")
    worker = uuid4()
    client.become("comptable", user_id=worker)

    assert (
        await client.request("POST", f"/api/v1/actions/{action.id}/acknowledge")
    ).status_code == HTTPStatus.OK
    assert (
        await client.request("POST", f"/api/v1/actions/{action.id}/start")
    ).status_code == HTTPStatus.OK

    # This trigger demands evidence, so submitting without it is refused.
    refused = await client.request("POST", f"/api/v1/actions/{action.id}/submit")
    assert refused.status_code == HTTPStatus.CONFLICT
    assert refused.json()["error"]["code"] == "evidence_required"

    attached = await client.request(
        "POST",
        f"/api/v1/actions/{action.id}/evidence",
        json={"note": "supplier credit note 2026-114 received"},
    )
    assert attached.status_code == HTTPStatus.OK

    submitted = await client.request("POST", f"/api/v1/actions/{action.id}/submit")
    assert submitted.json()["status"] == "pending_review"

    client.become("owner")
    closed = await client.request(
        "POST", f"/api/v1/actions/{action.id}/close", json={"note": "credit note matches"}
    )
    body = closed.json()
    assert body["status"] == "closed"
    assert [t["to_status"] for t in body["transitions"]] == [
        "open",
        "acknowledged",
        "in_progress",
        "pending_review",
        "closed",
    ]
    assert len(body["evidence"]) == 1


async def test_skipping_a_step_is_a_conflict_not_a_silent_success(client) -> None:
    action = await _seed(client, ActionTrigger.PAYMENT_OVERDUE, "inv-3")
    response = await client.request("POST", f"/api/v1/actions/{action.id}/close", json={})
    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["error"]["code"] == "invalid_transition"


async def test_rejecting_without_a_reason_is_refused_by_the_schema(client) -> None:
    action = await _seed(client, ActionTrigger.PAYMENT_OVERDUE, "inv-4")
    response = await client.request(
        "POST", f"/api/v1/actions/{action.id}/reject", json={"reason": "no"}
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def test_staff_can_raise_an_error_report_themselves(client) -> None:
    """Interface four: the desk reports what it finds, and it lands in a
    queue with an owner and a clock rather than in a chat message."""
    client.become("order_desk")
    response = await client.request(
        "POST",
        "/api/v1/actions",
        json={
            "trigger": ActionTrigger.STAFF_REPORTED_ERROR.value,
            "title": "Pharmacy 118 was charged twice for order 4471",
            "description": "Caller says both cards were debited.",
        },
    )
    assert response.status_code == HTTPStatus.CREATED
    body = response.json()
    assert body["assigned_role"] == "order_desk"
    assert body["due_at"] is not None
    assert body["reference"].startswith("ACT-")


async def test_raising_the_same_report_twice_returns_the_same_action(client) -> None:
    client.become("order_desk", user_id=uuid4())
    payload = {
        "trigger": ActionTrigger.STAFF_REPORTED_ERROR.value,
        "title": "Scanner at dock 2 is not reading DataMatrix",
        "dedupe_key": "dock-2-scanner",
    }
    first = await client.request("POST", "/api/v1/actions", json=payload)
    second = await client.request("POST", "/api/v1/actions", json=payload)
    assert first.json()["id"] == second.json()["id"]


async def test_the_overdue_filter_and_flag_agree(client) -> None:
    action = await _seed(client, ActionTrigger.TEMPERATURE_EXCURSION, "cold-2")
    action.due_at = action.created_at.replace(year=2020)
    await client.session.commit()

    response = await client.request("GET", "/api/v1/actions?overdue_only=true")
    body = response.json()
    assert [item["id"] for item in body["items"]] == [str(action.id)]
    assert body["items"][0]["is_overdue"] is True
    assert body["overdue_count"] == 1


async def test_the_total_describes_the_list_it_came_with(client) -> None:
    """Filtering the page after counting returns "9 actions" above four rows,
    and silently shrinks every page the further down you scroll."""
    await _seed(client, ActionTrigger.CERTIFICATE_MISSING, "cert-9")
    await _seed(client, ActionTrigger.TEMPERATURE_EXCURSION, "cold-9")
    await _seed(client, ActionTrigger.PAYMENT_OVERDUE, "inv-9")
    await _seed(client, ActionTrigger.STAFF_REPORTED_ERROR, "desk-9")

    client.become("owner")
    everything = (await client.request("GET", "/api/v1/actions")).json()
    assert everything["total"] == 4
    assert len(everything["items"]) == 4

    client.become("order_desk")
    desk = (await client.request("GET", "/api/v1/actions")).json()
    # The desk holds orders.read but neither quality.read nor
    # finance.receivables.read, so the two quality rows and the invoice row
    # are not its business and are not counted either.
    assert len(desk["items"]) == 1
    assert desk["total"] == 1
    assert desk["items"][0]["assigned_role"] == "order_desk"


async def test_asking_for_another_functions_queue_returns_nothing_not_everything(
    client,
) -> None:
    await _seed(client, ActionTrigger.CERTIFICATE_MISSING, "cert-10")
    client.become("order_desk")
    response = await client.request("GET", "/api/v1/actions?role=quality_pharmacist")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {
        "items": [],
        "page": 1,
        "page_size": 25,
        "total": 0,
        "overdue_count": 0,
    }


async def test_the_overdue_count_respects_the_same_scope(client) -> None:
    late = await _seed(client, ActionTrigger.CERTIFICATE_MISSING, "cert-11")
    late.due_at = late.created_at.replace(year=2020)
    await client.session.commit()

    assert (await client.request("GET", "/api/v1/actions")).json()["overdue_count"] == 1
    client.become("order_desk")
    assert (await client.request("GET", "/api/v1/actions")).json()["overdue_count"] == 0
