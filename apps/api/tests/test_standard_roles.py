"""Every company gets the standard distributor roles, and keeps its own.

Runs against real PostgreSQL with row-level security on, because the
existing-company step is a migration that works across companies.
"""

import importlib.util
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import clear_tenant, platform_scope, tenant_scope
from app.domains.rbac.models import Permission, Role, RolePermission
from app.domains.rbac.role_templates import ROLE_TEMPLATES, permissions_for
from app.services.standard_roles import StandardRolesService

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))
needs_postgres = pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL")

MIGRATION = Path(__file__).parents[1] / "alembic" / "versions" / "0018_standard_roles.py"


def _migration():
    spec = importlib.util.spec_from_file_location("standard_roles_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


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
        {
            "id": tenant_id,
            "name": f"Roles {tenant_id.hex[:6]}",
            "slug": f"roles-{tenant_id.hex[:8]}",
        },
    )
    await session.flush()
    async with tenant_scope(session, tenant_id):
        yield tenant_id


async def _roles(session: AsyncSession, tenant_id) -> dict[str, set[str]]:
    rows = await session.execute(
        select(Role.key, Permission.code)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, Permission.id == RolePermission.permission_id)
        .where(Role.tenant_id == tenant_id)
    )
    result: dict[str, set[str]] = {}
    for key, code in rows:
        result.setdefault(key, set())
        if code:
            result[key].add(code)
    return result


async def _hand_made(session: AsyncSession, tenant_id, key: str, name: str, code: str) -> None:
    role = Role(tenant_id=tenant_id, key=key, name=name, description="Made by hand.")
    session.add(role)
    await session.flush()
    permission = await session.scalar(select(Permission).where(Permission.code == code))
    if permission is None:
        permission = Permission(code=code, description=code)
        session.add(permission)
        await session.flush()
    session.add(RolePermission(role_id=role.id, permission_id=permission.id))
    await session.flush()


@pytest.mark.anyio
@needs_postgres
async def test_a_new_company_starts_with_every_standard_role(session: AsyncSession) -> None:
    from app.domains.tenants.schemas import TenantCreate
    from app.domains.users.schemas import UserCreate
    from app.services.provisioning import TenantAdminProvisioningService

    await clear_tenant(session)
    await session.rollback()
    result = await TenantAdminProvisioningService(session, get_settings()).provision(
        tenant=TenantCreate(
            legal_name="TEST Roles SARL",
            display_name="TEST Roles",
            slug=f"test-roles-{uuid4().hex[:8]}",
        ),
        user=UserCreate(
            email=f"roles-{uuid4().hex[:10]}@atpharm.dz", first_name="Test", last_name="Owner"
        ),
        password="Str0ng!Test-Passphrase",
    )
    async with session.begin():
        async with tenant_scope(session, result.tenant_id):
            roles = await _roles(session, result.tenant_id)
    assert set(roles) == {"tenant_admin", *ROLE_TEMPLATES}
    for key in ROLE_TEMPLATES:
        assert roles[key] == set(permissions_for(key))
    # The maker-checker split arrives intact.
    assert "purchasing.manage" in roles["comptable"]
    assert "purchasing.approve" not in roles["comptable"]
    assert "quality.release" not in roles["owner"]


@pytest.mark.anyio
@needs_postgres
async def test_a_role_the_company_already_has_is_left_as_it_is(
    session: AsyncSession, tenant
) -> None:
    # A comptable trimmed by hand, and the owner role built under another key.
    await _hand_made(session, tenant, "comptable", "Comptable", "payments.read")
    await _hand_made(session, tenant, "patron", "Propriétaire / Direction", "audit.read")

    added = await StandardRolesService(session).ensure(tenant)

    assert set(added) == set(ROLE_TEMPLATES) - {"comptable", "owner"}
    roles = await _roles(session, tenant)
    assert roles["comptable"] == {"payments.read"}
    assert roles["patron"] == {"audit.read"}
    assert "owner" not in roles
    assert await StandardRolesService(session).ensure(tenant) == []


@pytest.mark.anyio
@needs_postgres
async def test_existing_companies_get_the_missing_roles_once(session: AsyncSession, tenant) -> None:
    migration = _migration()
    await _hand_made(session, tenant, "magasin", "magasinier", "inventory.read")

    for _ in range(2):  # a second run adds nothing
        await session.run_sync(lambda sync: migration.seed(sync.connection()))
    async with platform_scope(session):
        roles = await _roles(session, tenant)
        count = await session.scalar(
            select(text("count(*)")).select_from(Role).where(Role.tenant_id == tenant)
        )

    copied = {key: set(codes) for key, _, _, codes in migration.ROLES}
    # "magasinier" is the warehouse role's name in another case: kept, not doubled.
    assert set(roles) == (set(copied) - {"warehouse"}) | {"magasin"}
    assert roles["magasin"] == {"inventory.read"}
    assert count == len(roles)
    for key in set(copied) - {"warehouse"}:
        assert roles[key] == copied[key]


def test_the_migration_copy_matches_the_templates_it_was_written_from() -> None:
    """The copy is frozen on purpose. This checks it was copied faithfully;
    if the templates change later, existing companies need a new migration
    and this comparison moves to it."""
    migration = _migration()
    assert {key: set(codes) for key, _, _, codes in migration.ROLES} == {
        key: set(permissions_for(key)) for key in ROLE_TEMPLATES
    }
    assert {key: name for key, name, _, _ in migration.ROLES} == {
        key: template["name"] for key, template in ROLE_TEMPLATES.items()
    }
