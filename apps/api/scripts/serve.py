"""Bring the API up from nothing on any host: migrate, lock down, serve.

    python -m scripts.serve

The same steps the Docker entrypoint always took, in Python, so they run
the same way in the image, on Render's native Python runtime, or on a
laptop, and need no psql on the machine.

Environment:

    ADMIN_DATABASE_URL  required. The owner connection, used for migrations
                        and to create the application role. Any spelling
                        works: postgres://, postgresql:// or with a driver.
    APP_DB_PASSWORD     required. The password for medixos_app.
    DATABASE_URL        optional. The application connection. Left unset, it
                        is the owner's address with medixos_app in place of
                        the owner, which is what a managed database needs.
    PORT                optional, default 8000. Render sets it.
    SEED_DEMO=1         optional. Loads the demo depot (obviously fake data).

    BOOTSTRAP_TENANT_SLUG, BOOTSTRAP_LEGAL_NAME, BOOTSTRAP_DISPLAY_NAME,
    BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_FIRST_NAME,
    BOOTSTRAP_ADMIN_LAST_NAME, BOOTSTRAP_ADMIN_PASSWORD
                        optional, all or none. Creates the first company and
                        its administrator when that company does not exist
                        yet, for a host with no shell to run app.cli in.
                        Nothing is invented: every value is typed by whoever
                        deploys. Remove the password once signed in.

Serving as the owner would switch tenant isolation off without a single
visible symptom, so the last check before serving is that the application
connection is medixos_app and holds neither SUPERUSER nor BYPASSRLS.
"""

import argparse
import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import psycopg
from psycopg import sql

APP_ROLE = "medixos_app"
ROOT = Path(__file__).resolve().parent.parent
BOOTSTRAP_SQL = ROOT / "scripts" / "bootstrap_app_role.sql"
BOOTSTRAP_FIELDS = (
    "BOOTSTRAP_TENANT_SLUG",
    "BOOTSTRAP_LEGAL_NAME",
    "BOOTSTRAP_DISPLAY_NAME",
    "BOOTSTRAP_ADMIN_EMAIL",
    "BOOTSTRAP_ADMIN_FIRST_NAME",
    "BOOTSTRAP_ADMIN_LAST_NAME",
    "BOOTSTRAP_ADMIN_PASSWORD",
)


class StartupError(Exception):
    """A setting is missing or wrong. The message says which and what to do."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise StartupError(f"{name} is required. See docs/operations/render.md.")
    return value


def plain_url(url: str) -> str:
    """The address as psycopg reads it: postgresql://, no driver."""
    parts = urlsplit(url)
    scheme = parts.scheme.split("+", 1)[0]
    if scheme == "postgres":
        scheme = "postgresql"
    if scheme != "postgresql":
        raise StartupError(f"Not a PostgreSQL address: {parts.scheme}://…")
    return urlunsplit(parts._replace(scheme=scheme))


def async_url(url: str) -> str:
    """The address as SQLAlchemy's async engine reads it."""
    return urlunsplit(urlsplit(plain_url(url))._replace(scheme="postgresql+asyncpg"))


def app_url_from_owner(owner_url: str, password: str) -> str:
    """The owner's address with the application role in place of the owner."""
    parts = urlsplit(plain_url(owner_url))
    host = parts.hostname or ""
    if ":" in host:  # an IPv6 literal keeps its brackets
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port else ""
    netloc = f"{APP_ROLE}:{quote(password, safe='')}@{host}{port}"
    return async_url(urlunsplit(parts._replace(netloc=netloc)))


def user_of(url: str) -> str:
    return unquote(urlsplit(url).username or "")


def wait_for_database(owner_url: str, timeout_seconds: float = 120) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            with psycopg.connect(plain_url(owner_url), connect_timeout=5) as connection:
                connection.execute("select 1")
            return
        except psycopg.OperationalError as exc:
            if time.monotonic() > deadline:
                raise StartupError(f"PostgreSQL did not answer: {exc}") from exc
            time.sleep(2)


def migrate(owner_url: str) -> None:
    environment = {
        **os.environ,
        "DATABASE_URL": async_url(owner_url),
        "ALEMBIC_DATABASE_URL": async_url(owner_url),
    }
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=environment,
        check=True,
    )


def bootstrap_app_role(owner_url: str, password: str) -> None:
    """Run bootstrap_app_role.sql as psql would, with the password quoted safely."""
    script = BOOTSTRAP_SQL.read_text(encoding="utf-8")
    with psycopg.connect(plain_url(owner_url), autocommit=True) as connection:
        literal = sql.Literal(password).as_string(connection)
        connection.execute(script.replace(":app_password", literal))


def check_app_connection(app_url: str) -> None:
    if user_of(app_url) != APP_ROLE:
        raise StartupError(
            f"DATABASE_URL connects as {user_of(app_url) or 'nobody'}, not {APP_ROLE}. "
            "Delete DATABASE_URL and let it be derived, or point it at medixos_app."
        )
    with psycopg.connect(plain_url(app_url), connect_timeout=10) as connection:
        row = connection.execute(
            "select rolsuper, rolbypassrls from pg_roles where rolname = current_user"
        ).fetchone()
    if row is None or row[0] or row[1]:
        raise StartupError(f"{APP_ROLE} must hold neither SUPERUSER nor BYPASSRLS.")


def bootstrap_values() -> dict[str, str] | None:
    values = {name: os.environ.get(name, "").strip() for name in BOOTSTRAP_FIELDS}
    given = [name for name, value in values.items() if value]
    if not given:
        return None
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise StartupError(
            "Set all of the BOOTSTRAP_ values or none. Missing: " + ", ".join(missing)
        )
    return values


async def _create_first_admin(values: dict[str, str]) -> None:
    from sqlalchemy import select

    from app.cli import _create_tenant_admin
    from app.core.config import get_settings
    from app.db.session import create_db_engine, create_session_factory
    from app.db.tenancy import platform_scope
    from app.domains.tenants.models import Tenant

    engine = create_db_engine(get_settings().database_url)
    try:
        async with create_session_factory(engine)() as session:
            async with platform_scope(session):
                exists = await session.scalar(
                    select(Tenant.id).where(Tenant.slug == values["BOOTSTRAP_TENANT_SLUG"])
                )
    finally:
        await engine.dispose()
    if exists is not None:
        print("  first company already there; nothing created")
        return
    args = argparse.Namespace(
        tenant_slug=values["BOOTSTRAP_TENANT_SLUG"],
        legal_name=values["BOOTSTRAP_LEGAL_NAME"],
        display_name=values["BOOTSTRAP_DISPLAY_NAME"],
        email=values["BOOTSTRAP_ADMIN_EMAIL"],
        first_name=values["BOOTSTRAP_ADMIN_FIRST_NAME"],
        last_name=values["BOOTSTRAP_ADMIN_LAST_NAME"],
    )
    await _create_tenant_admin(args, values["BOOTSTRAP_ADMIN_PASSWORD"])


def prepare() -> str:
    """Every step before serving. Returns the application connection."""
    owner_url = _require("ADMIN_DATABASE_URL")
    password = _require("APP_DB_PASSWORD")
    given_app_url = os.environ.get("DATABASE_URL", "").strip()
    app_url = async_url(given_app_url) if given_app_url else app_url_from_owner(owner_url, password)
    first_admin = bootstrap_values()

    print("→ waiting for PostgreSQL", flush=True)
    wait_for_database(owner_url)
    print("→ applying migrations (as the owner)", flush=True)
    migrate(owner_url)
    print(f"→ creating the application role {APP_ROLE} (NOSUPERUSER NOBYPASSRLS)", flush=True)
    bootstrap_app_role(owner_url, password)
    check_app_connection(app_url)
    print(f"  serving as {APP_ROLE}", flush=True)

    os.environ["DATABASE_URL"] = app_url
    if first_admin is not None:
        print("→ creating the first company and its administrator", flush=True)
        asyncio.run(_create_first_admin(first_admin))
    if os.environ.get("SEED_DEMO", "0") == "1":
        print("→ seeding demo data", flush=True)
        slug = os.environ.get("DEMO_TENANT_SLUG", "at-pharm")
        result = subprocess.run(
            [sys.executable, "-I", "scripts/seed_demo.py", "--tenant-slug", slug]
            + ["--ensure-tenant"],
            cwd=ROOT,
        )
        if result.returncode != 0:
            print("  seeding failed; the application will still start", file=sys.stderr)
    return app_url


def main() -> None:
    try:
        prepare()
    except StartupError as exc:
        print(f"✗ {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    port = os.environ.get("PORT", "8000")
    print(f"→ serving on :{port}", flush=True)
    os.chdir(ROOT)
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
            "--no-access-log",
        ],
    )


if __name__ == "__main__":
    main()
