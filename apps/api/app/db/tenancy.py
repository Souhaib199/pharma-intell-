"""Database-enforced tenant isolation.

Isolation used to rest on 821 hand-written `tenant_id == ...` predicates.
That works until one query is written without one, and nothing in CI would
have caught it. PostgreSQL row-level security makes the omission harmless:
the database filters rows whether or not the query remembered to.

How it works:

    request -> authenticate -> resolve tenant
            -> open transaction
            -> SET LOCAL app.current_tenant = '<uuid>'
            -> every statement is filtered by policy
            -> commit (the setting dies with the transaction)

`SET LOCAL` is load-bearing. A plain `SET` would outlive the transaction and
leak the tenant to whichever request borrowed the same pooled connection
next. The policies also FORCE row level security, so the table owner is
subject to them too — the application does not get to be an exception.

Fail-closed: with `app.current_tenant` unset, `current_setting(..., true)`
returns NULL, the comparison is NULL, and no rows are visible. A query that
forgets to establish tenant context returns nothing rather than everything.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from uuid import UUID

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

#: Tables that are deliberately global. Everything else must carry tenant_id
#: and must be covered by a policy; `test_rls.py` fails if that drifts.
GLOBAL_TABLES: frozenset[str] = frozenset(
    {
        "alembic_version",
        "tenants",  # the tenant registry itself
        "permissions",  # the platform permission catalogue
        "role_permissions",  # permissions attached to roles, scoped via roles
        "auth_sessions",  # keyed by user; the user carries the tenant
        "user_credentials",  # keyed by user
        "user_mfa_secrets",  # keyed by user; the user carries the tenant
        "user_mfa_recovery_codes",  # keyed by user
    }
)

SETTING = "app.current_tenant"


async def set_tenant(session: AsyncSession, tenant_id: UUID | str) -> None:
    """Bind the current transaction to one tenant.

    Must be called inside a transaction. set_config with is_local=true is the
    parameterised form of SET LOCAL — SET itself does not accept bind
    parameters, and interpolating a UUID into DDL-ish SQL is how injection
    bugs start.
    """
    await session.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": SETTING, "value": str(tenant_id)},
    )


async def clear_tenant(session: AsyncSession) -> None:
    """Drop tenant context, leaving the session able to see nothing."""
    await session.execute(
        text("SELECT set_config(:key, '', true)"),
        {"key": SETTING},
    )


async def current_tenant(session: AsyncSession) -> str | None:
    value = await session.scalar(text(f"SELECT current_setting('{SETTING}', true)"))
    return value or None


@asynccontextmanager
async def tenant_scope(session: AsyncSession, tenant_id: UUID | str) -> AsyncIterator[AsyncSession]:
    """Run a block with tenant context bound, then restore what was there.

    Used by background workers and tests, which have no request to hang the
    context on.
    """
    previous = await current_tenant(session)
    await set_tenant(session, tenant_id)
    try:
        yield session
    finally:
        if previous:
            await set_tenant(session, previous)
        else:
            await clear_tenant(session)


@asynccontextmanager
async def platform_scope(session: AsyncSession) -> AsyncIterator[AsyncSession]:
    """Cross-tenant access, for platform administration and analytics only.

    Some work genuinely spans tenants: provisioning a new one, support,
    aggregate reporting. This is the one sanctioned way to do it.

    Be clear about what this is worth. The policies admit a second condition,
    `app.platform_scope = 'on'`, and any code that can reach the database can
    set that GUC. So this is a code-review control — one grep finds every
    cross-tenant query — and not a defence against an attacker who can
    already execute arbitrary SQL. Against that, the controls are parameter
    binding and the ORM, not this.

    If an audit later requires that cross-tenant access be impossible rather
    than merely conspicuous, the change is a second connection pool on a role
    holding BYPASSRLS, and dropping this clause from the policies.
    """
    await session.execute(text("SELECT set_config('app.platform_scope', 'on', true)"))
    try:
        yield session
    finally:
        await session.execute(text("SELECT set_config('app.platform_scope', '', true)"))


# --------------------------------------------------------------------------
# Request-scoped binding.
#
# Authorization should not depend on the database, and the dependency order
# between "open a session" and "resolve the actor" is not guaranteed. So the
# tenant is published to a context variable when authentication resolves it,
# and every transaction binds itself on the way open.
#
# A ContextVar is per-task, and FastAPI runs each request in its own task, so
# one request cannot read another's tenant.

_request_tenant: ContextVar[str | None] = ContextVar("medixos_request_tenant", default=None)


def bind_request_tenant(tenant_id: UUID | str) -> None:
    """Publish the tenant for the current request."""
    _request_tenant.set(str(tenant_id))


def release_request_tenant() -> None:
    _request_tenant.set(None)


def requested_tenant() -> str | None:
    return _request_tenant.get()


@event.listens_for(Session, "after_begin")
def _bind_tenant_on_transaction(session, transaction, connection) -> None:  # noqa: ANN001
    """Apply the request's tenant as the transaction opens.

    after_begin fires once per transaction, which is exactly the scope
    SET LOCAL lives in. Binding here rather than in a dependency means a
    query cannot run before the tenant is applied.
    """
    tenant = _request_tenant.get()
    if not tenant:
        return
    if connection.dialect.name != "postgresql":
        return  # SQLite in unit tests has no row-level security
    connection.exec_driver_sql("SELECT set_config('app.current_tenant', $1, true)", (tenant,))
