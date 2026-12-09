"""Tenant isolation, proved against a real PostgreSQL rather than asserted.

The repository audit found that isolation rested on hand-written predicates
and that no test demonstrated PostgreSQL behaviour under contention. These
tests need a real database; they skip without one so the suite still runs
locally on SQLite, and CI always provides PostgreSQL.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text

import app.db.metadata  # noqa: F401  (registers every model)
from app.db.base import Base
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import GLOBAL_TABLES, clear_tenant, platform_scope, set_tenant, tenant_scope

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]


TENANT_TABLES = sorted(
    name for name, table in Base.metadata.tables.items() if "tenant_id" in table.columns
)


@pytest.fixture
async def session():
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
    await engine.dispose()


# ----------------------------------------------------------------- structure


async def test_every_tenant_table_has_row_level_security(session) -> None:
    """A new tenant-scoped table without a policy is a cross-tenant leak.

    This is the test that makes the omission impossible to merge.
    """
    rows = await session.execute(
        text(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
            """
        )
    )
    state = {name: (enabled, forced) for name, enabled, forced in rows}

    unprotected = [t for t in TENANT_TABLES if not state.get(t, (False, False))[0]]
    assert not unprotected, f"tenant tables without RLS enabled: {unprotected}"

    unforced = [t for t in TENANT_TABLES if not state.get(t, (False, False))[1]]
    assert not unforced, (
        f"tenant tables without FORCE RLS: {unforced}. "
        "Without FORCE, the table owner — which the application connects as — is exempt."
    )


async def test_every_tenant_table_has_an_isolation_policy(session) -> None:
    rows = await session.execute(
        text(
            "SELECT tablename FROM pg_policies "
            "WHERE schemaname='public' AND policyname='tenant_isolation'"
        )
    )
    covered = {row[0] for row in rows}
    missing = [t for t in TENANT_TABLES if t not in covered]
    assert not missing, f"tenant tables without a tenant_isolation policy: {missing}"


async def test_global_tables_are_deliberate(session) -> None:
    """Anything without tenant_id must be on the allow-list, with a reason."""
    rows = await session.execute(
        text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relkind='r'"
        )
    )
    present = {row[0] for row in rows}
    unexplained = sorted(present - set(TENANT_TABLES) - GLOBAL_TABLES)
    assert not unexplained, (
        f"tables that are neither tenant-scoped nor on the global allow-list: {unexplained}"
    )


# ----------------------------------------------------------------- behaviour


async def _seed_two_tenants(session):
    a, b = uuid4(), uuid4()
    async with platform_scope(session):
        for tenant_id, slug in ((a, f"a-{a.hex[:8]}"), (b, f"b-{b.hex[:8]}")):
            await session.execute(
                text(
                    "INSERT INTO tenants (id, slug, legal_name, display_name) "
                    "VALUES (:id, :slug, :name, :name)"
                ),
                {"id": tenant_id, "slug": slug, "name": slug},
            )
        for tenant_id, code in ((a, "A-PROD"), (b, "B-PROD")):
            await session.execute(
                text(
                    "INSERT INTO products (id, tenant_id, product_code, commercial_name, category) "
                    "VALUES (:id, :tenant, :code, :code, 'medicine')"
                ),
                {"id": uuid4(), "tenant": tenant_id, "code": code},
            )
    await session.commit()
    return a, b


async def test_a_tenant_cannot_see_another_tenants_rows(session) -> None:
    a, b = await _seed_two_tenants(session)

    async with tenant_scope(session, a):
        codes = {row[0] for row in await session.execute(text("SELECT product_code FROM products"))}
    assert "A-PROD" in codes
    assert "B-PROD" not in codes, "tenant A can read tenant B's catalogue"

    async with tenant_scope(session, b):
        codes = {row[0] for row in await session.execute(text("SELECT product_code FROM products"))}
    assert "B-PROD" in codes
    assert "A-PROD" not in codes


async def test_without_tenant_context_nothing_is_visible(session) -> None:
    """Fail-closed. A query that forgets to set context returns nothing,
    not everything."""
    await _seed_two_tenants(session)
    await clear_tenant(session)
    count = await session.scalar(text("SELECT count(*) FROM products"))
    assert count == 0


async def test_a_tenant_cannot_insert_a_row_for_another_tenant(session) -> None:
    """WITH CHECK stops a forged tenant_id on write, not just on read."""
    a, b = await _seed_two_tenants(session)

    await set_tenant(session, a)
    with pytest.raises(Exception) as caught:
        await session.execute(
            text(
                "INSERT INTO products (id, tenant_id, product_code, commercial_name, category) "
                "VALUES (:id, :tenant, 'FORGED', 'forged', 'medicine')"
            ),
            {"id": uuid4(), "tenant": b},
        )
        await session.flush()
    assert "policy" in str(caught.value).lower() or "row-level" in str(caught.value).lower()
    await session.rollback()


async def test_a_tenant_cannot_move_a_row_into_another_tenant(session) -> None:
    """Re-tenanting a row is refused outright, not silently ignored."""
    a, b = await _seed_two_tenants(session)

    await set_tenant(session, a)
    with pytest.raises(Exception) as caught:
        await session.execute(
            text("UPDATE products SET tenant_id = :other WHERE product_code = 'A-PROD'"),
            {"other": b},
        )
    assert "row-level security" in str(caught.value).lower()
    await session.rollback()

    async with tenant_scope(session, b):
        codes = {row[0] for row in await session.execute(text("SELECT product_code FROM products"))}
    assert "A-PROD" not in codes, "a row escaped into another tenant"


async def test_the_connected_role_cannot_bypass_policies(session) -> None:
    """A superuser or BYPASSRLS role ignores every policy on every table.

    Deploy the application as one and all of this is decoration. Fail loudly
    here rather than quietly serving every tenant's data to everyone.
    """
    row = (
        await session.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        )
    ).one()
    is_super, bypasses = row
    assert not is_super, (
        "the application is connected as a superuser. Superusers bypass "
        "row-level security entirely, whatever the policies say. Use the "
        "role from scripts/bootstrap_app_role.sql."
    )
    assert not bypasses, "the connected role holds BYPASSRLS, which disables every policy"


async def test_platform_scope_is_the_only_way_across_tenants(session) -> None:
    a, b = await _seed_two_tenants(session)

    async with tenant_scope(session, a):
        scoped = await session.scalar(text("SELECT count(*) FROM products"))

    async with platform_scope(session):
        across = await session.scalar(text("SELECT count(*) FROM products"))

    assert scoped == 1
    assert across >= 2, "platform scope should see every tenant"


async def test_tenant_scope_restores_the_previous_context(session) -> None:
    a, b = await _seed_two_tenants(session)

    await set_tenant(session, a)
    async with tenant_scope(session, b):
        pass
    codes = {row[0] for row in await session.execute(text("SELECT product_code FROM products"))}
    assert codes == {"A-PROD"}, "tenant context leaked out of the scope block"
    await session.rollback()


# ------------------------------------------------- request-scoped binding


async def test_a_session_binds_itself_from_the_request_context(session) -> None:
    """The end-to-end path: nothing calls set_tenant, and isolation holds.

    Authentication publishes the tenant to a context variable; the
    after_begin hook applies it as each transaction opens. A query therefore
    cannot run before the tenant is bound, and no service has to remember.
    """
    from app.db.session import create_db_engine, create_session_factory
    from app.db.tenancy import bind_request_tenant, release_request_tenant

    a, b = await _seed_two_tenants(session)

    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    try:
        release_request_tenant()
        async with factory() as fresh:
            assert await fresh.scalar(text("SELECT count(*) FROM products")) == 0, (
                "an unbound request must see nothing, not everything"
            )

        bind_request_tenant(a)
        async with factory() as fresh:
            codes = {r[0] for r in await fresh.execute(text("SELECT product_code FROM products"))}
        assert codes == {"A-PROD"}

        bind_request_tenant(b)
        async with factory() as fresh:
            codes = {r[0] for r in await fresh.execute(text("SELECT product_code FROM products"))}
        assert codes == {"B-PROD"}
    finally:
        release_request_tenant()
        await engine.dispose()
