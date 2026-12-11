"""The portal's front door, read by someone who cannot sign in yet.

A pharmacist arriving from the depot's link has no session and no tenant.
The page needs one fact, whom to telephone, and it has to come from the
depot that sent the link, because two depots share this system. These run
against PostgreSQL as the application role, because a lookup that works
as the owner and returns nothing under row-level security is the failure
this codebase has already had four times.
"""

import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

import app.db.metadata  # noqa: F401  (registers every model)
from app.db.session import create_db_engine, create_session_factory, get_db_session
from app.main import app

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
async def client(session):
    async def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c
    app.dependency_overrides.pop(get_db_session, None)


async def _depot(session, *, phone: str | None, status: str = "active") -> str:
    slug = f"depot-{uuid4().hex[:8]}"
    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, business_phone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, :status, 'DZ', 'DZD', "
            "'Africa/Algiers', :phone, now(), now())"
        ),
        {"id": uuid4(), "name": "Dépôt Test", "slug": slug, "status": status, "phone": phone},
    )
    return slug


async def test_a_depot_link_gives_that_depots_own_number(session, client):
    first = await _depot(session, phone="000 00 00 01")
    second = await _depot(session, phone="000 00 00 02")

    one = await client.get(f"/api/v1/portal/depots/{first}")
    two = await client.get(f"/api/v1/portal/depots/{second}")

    assert one.status_code == 200
    assert one.json() == {"name": "Dépôt Test", "phone": "000 00 00 01"}
    assert two.json()["phone"] == "000 00 00 02"


async def test_a_depot_with_no_number_says_so_rather_than_inventing_one(session, client):
    slug = await _depot(session, phone=None)

    response = await client.get(f"/api/v1/portal/depots/{slug}")

    assert response.status_code == 200
    assert response.json()["phone"] is None


async def test_an_unknown_or_inactive_depot_is_not_found(session, client):
    inactive = await _depot(session, phone="000 00 00 03", status="inactive")

    for slug in (inactive, "no-such-depot", "Not A Slug"):
        response = await client.get(f"/api/v1/portal/depots/{slug}")
        assert response.status_code == 404, slug
        assert response.json()["error"]["code"] == "depot_not_found"
