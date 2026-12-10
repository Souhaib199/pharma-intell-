"""An action queue read as people and lots rather than as identifiers.

An action stores who owns it and what it concerns as foreign keys, which
is right for the table and useless on a screen: nobody acts on "assigned
to 946bedea-4458-…". These run against a real database because the point
is the joins — a mock would prove only that the code calls itself.
"""

import os
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.catalog.models import Product, ProductStatus
from app.domains.inventory.models import Batch, BatchQualityStatus
from app.domains.users.models import User

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]


@pytest.fixture
async def session():
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
        await s.rollback()
    await engine.dispose()


@pytest.fixture
async def tenant(session: AsyncSession):
    tenant_id = uuid4()
    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": "AT PHARM", "slug": f"labels-{tenant_id.hex[:8]}"},
    )
    await session.flush()
    async with tenant_scope(session, tenant_id):
        yield tenant_id


async def _user(session: AsyncSession, tenant, first: str, last: str) -> User:
    email = f"{first.lower()}-{uuid4().hex[:6]}@atpharm.dz"
    user = User(
        tenant_id=tenant,
        email=email,
        normalized_email=email,
        first_name=first,
        last_name=last,
    )
    session.add(user)
    await session.flush()
    return user


async def _batch(session: AsyncSession, tenant) -> tuple[Batch, Product]:
    product = Product(
        tenant_id=tenant,
        product_code=f"P{uuid4().hex[:8].upper()}",
        commercial_name="Ventoline 100 µg suspension",
        category="medicine",
        storage_class="ambient",
        status=ProductStatus.ACTIVE.value,
    )
    session.add(product)
    await session.flush()
    batch = Batch(
        tenant_id=tenant,
        product_id=product.id,
        batch_number="VEN-2208",
        expiry_date=date.today() + timedelta(days=400),
        quality_status=BatchQualityStatus.QUARANTINED.value,
    )
    session.add(batch)
    await session.flush()
    return batch, product


async def test_an_owner_is_named_not_numbered(session: AsyncSession, tenant) -> None:
    pharmacist = await _user(session, tenant, "Amina", "Belkacem")
    service = ActionService(session)
    result = await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.EXPIRED_STOCK_ON_HAND,
        title="Expired stock on hand",
        dedupe_key=f"expired-{uuid4().hex}",
    )
    await service.assign(tenant, result.action.id, pharmacist.id)

    labels = await service.labels(tenant, [result.action])

    assert labels.user(pharmacist.id) == "Amina Belkacem"


async def test_a_lot_is_named_by_its_product_and_number(session: AsyncSession, tenant) -> None:
    """ "Ventoline 100 µg suspension · VEN-2208" sends somebody to a shelf.

    A bare id sends them to a database.
    """
    batch, _ = await _batch(session, tenant)
    service = ActionService(session)
    result = await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.PUTAWAY_INCOMPLETE,
        title="Lot put away in a sellable zone without release",
        source_type="batch",
        source_id=batch.id,
        dedupe_key=f"putaway-{uuid4().hex}",
    )

    labels = await service.labels(tenant, [result.action])

    assert labels.source("batch", batch.id) == "Ventoline 100 µg suspension · VEN-2208"


async def test_a_source_this_build_cannot_name_gets_no_invented_label(
    session: AsyncSession, tenant
) -> None:
    """An unknown kind is left blank rather than dressed up.

    "Adjustment 3f2a8e…" reads like information and is not; the reference
    on the action already identifies it.
    """
    service = ActionService(session)
    result = await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.EXPIRED_STOCK_ON_HAND,
        title="Stock adjustment needs review",
        source_type="adjustment",
        source_id=uuid4(),
        dedupe_key=f"adj-{uuid4().hex}",
    )

    labels = await service.labels(tenant, [result.action])

    assert labels.source("adjustment", result.action.source_id) is None


async def test_a_queue_of_many_actions_costs_a_handful_of_queries(
    session: AsyncSession, tenant
) -> None:
    """One query per name would make a fifty-row queue fifty round trips."""
    pharmacist = await _user(session, tenant, "Amina", "Belkacem")
    storeman = await _user(session, tenant, "Yacine", "Mebarki")
    batch, _ = await _batch(session, tenant)

    service = ActionService(session)
    actions = []
    for index in range(12):
        result = await service.raise_action(
            tenant_id=tenant,
            trigger=ActionTrigger.PUTAWAY_INCOMPLETE,
            title=f"Lot {index} needs putting away",
            source_type="batch",
            source_id=batch.id,
            dedupe_key=f"bulk-{index}-{uuid4().hex}",
        )
        await service.assign(tenant, result.action.id, pharmacist.id if index % 2 else storeman.id)
        actions.append(result.action)

    labels = await service.labels(tenant, actions)

    assert labels.user(pharmacist.id) == "Amina Belkacem"
    assert labels.user(storeman.id) == "Yacine Mebarki"
    assert len(labels.users) == 2, "one row per distinct person, not per action"
    assert len(labels.sources) == 1, "one row per distinct lot, not per action"


# ------------------------------------------------------------------ summary


async def test_the_strip_counts_everything_not_just_the_visible_page(
    session: AsyncSession, tenant
) -> None:
    """A strip reading "4 overdue" while eleven are outstanding is a number
    somebody will plan around. It is counted in the database."""
    service = ActionService(session)

    # Thirty open actions: more than any page the screen will show.
    for index in range(30):
        await service.raise_action(
            tenant_id=tenant,
            trigger=ActionTrigger.PUTAWAY_INCOMPLETE,
            title=f"Lot {index} needs putting away",
            dedupe_key=f"summary-{index}-{uuid4().hex}",
        )

    summary = await service.summary(tenant)

    assert summary.open == 30


async def test_the_summary_respects_the_same_scope_as_the_queue(
    session: AsyncSession, tenant
) -> None:
    """Someone who cannot see the accountant's queue must not be told how
    long it is either."""
    service = ActionService(session)
    await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.PUTAWAY_INCOMPLETE,  # warehouse
        title="Lot needs putting away",
        dedupe_key=f"scope-wh-{uuid4().hex}",
    )
    await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.PAYMENT_OVERDUE,  # the accountant's queue
        title="Pharmacy El Nour is 52 days late",
        dedupe_key=f"scope-c-{uuid4().hex}",
    )

    everything = await service.summary(tenant)
    warehouse_only = await service.summary(tenant, roles=("warehouse",))
    nothing = await service.summary(tenant, roles=())

    assert everything.open == 2
    assert warehouse_only.open == 1
    assert nothing.open == 0, "an empty scope must count nothing, not everything"


async def test_a_closed_action_leaves_the_open_count_and_joins_the_week(
    session: AsyncSession, tenant
) -> None:
    storeman = await _user(session, tenant, "Yacine", "Mebarki")
    owner = await _user(session, tenant, "Sohaib", "Owner")
    service = ActionService(session)
    raised = await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.PUTAWAY_INCOMPLETE,
        title="Lot needs putting away",
        dedupe_key=f"close-{uuid4().hex}",
    )
    action_id = raised.action.id
    await service.assign(tenant, action_id, storeman.id)
    await service.acknowledge(tenant, action_id)
    await service.start(tenant, action_id)
    await service.submit_for_review(tenant, action_id)
    # A second person closes it: the one who did the work may not sign it off.
    await service.close(tenant, action_id, reviewer_id=owner.id, note="Put away in A-03.")

    summary = await service.summary(tenant)

    assert summary.open == 0
    assert summary.closed_this_week == 1


async def test_the_transition_log_names_the_person_it_was_assigned_to(
    session: AsyncSession, tenant
) -> None:
    """The log is read by an inspector, not by a machine.

    "assigned to 946bedea-4458-…" cannot be checked against a staff list,
    which is the only reason the line exists.
    """
    storeman = await _user(session, tenant, "Yacine", "Mebarki")
    service = ActionService(session)
    raised = await service.raise_action(
        tenant_id=tenant,
        trigger=ActionTrigger.PUTAWAY_INCOMPLETE,
        title="Lot needs putting away",
        dedupe_key=f"named-{uuid4().hex}",
    )
    await service.assign(tenant, raised.action.id, storeman.id)

    history = await service.history(tenant, raised.action.id)
    assigned = next(item for item in history if item.to_status == "assigned")

    assert assigned.reason == "assigned to Yacine Mebarki"
    assert str(storeman.id) not in (assigned.reason or "")
