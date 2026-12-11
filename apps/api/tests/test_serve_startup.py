"""The start-up script's address handling, which a managed database depends on.

Render, like most hosts, hands out one owner address. The application must
not serve on it, so the script derives the medixos_app address from it; a
mistake here would either break start-up or, worse, serve as the owner.
"""

import pytest

from scripts.serve import (
    StartupError,
    app_url_from_owner,
    async_url,
    bootstrap_values,
    plain_url,
    user_of,
)


def test_every_spelling_of_the_address_is_read() -> None:
    for url in (
        "postgres://o:p@db-host/medixos",
        "postgresql://o:p@db-host/medixos",
        "postgresql+asyncpg://o:p@db-host/medixos",
        "postgresql+psycopg://o:p@db-host/medixos",
    ):
        assert plain_url(url) == "postgresql://o:p@db-host/medixos"
        assert async_url(url) == "postgresql+asyncpg://o:p@db-host/medixos"


def test_anything_else_is_refused() -> None:
    with pytest.raises(StartupError):
        plain_url("mysql://o:p@db-host/medixos")


def test_the_app_address_swaps_the_owner_for_medixos_app() -> None:
    url = app_url_from_owner(
        "postgres://owner:ownerpw@dpg-abc-a:5432/medixos?sslmode=require", "pw"
    )
    assert url == "postgresql+asyncpg://medixos_app:pw@dpg-abc-a:5432/medixos?sslmode=require"
    assert user_of(url) == "medixos_app"


def test_a_password_with_odd_characters_survives() -> None:
    url = app_url_from_owner("postgresql://owner:x@host/db", "a/b:c@d e%")
    assert url == "postgresql+asyncpg://medixos_app:a%2Fb%3Ac%40d%20e%25@host/db"


def test_the_first_administrator_is_all_or_nothing(monkeypatch) -> None:
    for name in (
        "BOOTSTRAP_TENANT_SLUG",
        "BOOTSTRAP_LEGAL_NAME",
        "BOOTSTRAP_DISPLAY_NAME",
        "BOOTSTRAP_ADMIN_EMAIL",
        "BOOTSTRAP_ADMIN_FIRST_NAME",
        "BOOTSTRAP_ADMIN_LAST_NAME",
        "BOOTSTRAP_ADMIN_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)
    assert bootstrap_values() is None
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "admin@example.com")
    with pytest.raises(StartupError, match="BOOTSTRAP_ADMIN_PASSWORD"):
        bootstrap_values()
