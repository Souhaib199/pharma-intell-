from http import HTTPStatus
from typing import Annotated
from uuid import uuid4

import httpx
import pytest
from fastapi import Depends

from app.api.dependencies import (
    get_authentication_service,
    get_current_authentication,
    require_permission,
)
from app.api.v1.auth import _set_auth_cookies
from app.core.config import Settings
from app.core.middleware import REQUEST_ID_HEADER
from app.db.mixins import utc_now
from app.domains.auth.models import AuthSession
from app.domains.rbac.permissions import PermissionCode
from app.domains.users.models import User, UserStatus
from app.main import create_app
from app.services.authentication import (
    AuthenticatedContext,
    csrf_token_for_session,
    hash_session_token,
)
from app.services.authorization import CurrentActor


class CommitSession:
    def __init__(self) -> None:
        self.commit_calls = 0

    async def commit(self) -> None:
        self.commit_calls += 1


class StubAuthenticationService:
    def __init__(self, user: User | None, raw_token: str = "raw-session-token") -> None:
        self.user = user
        self.raw_token = raw_token
        self.session = CommitSession()
        self.revoked_tokens: list[str | None] = []
        self.permissions = frozenset(
            {PermissionCode.USERS_READ.value, PermissionCode.ACTIONS_READ.value}
        )

    async def authenticate_password(self, email: str, password: str) -> User | None:
        return self.user

    async def resolve_permissions(self, user: User) -> frozenset[str]:
        return self.permissions

    async def second_factor_enabled(self, user_id) -> bool:
        return False

    async def create_session(self, user_id):
        return (
            AuthSession(
                id=uuid4(),
                user_id=user_id,
                token_hash=hash_session_token(self.raw_token),
                expires_at=utc_now(),
            ),
            self.raw_token,
        )

    async def revoke_session(self, raw_token: str | None) -> bool:
        self.revoked_tokens.append(raw_token)
        return raw_token is not None


def build_user() -> User:
    return User(
        id=uuid4(),
        tenant_id=uuid4(),
        email="person@example.com",
        normalized_email="person@example.com",
        first_name="First",
        last_name="Last",
        status=UserStatus.ACTIVE.value,
    )


async def _request(
    app,
    method: str,
    path: str,
    *,
    json: dict | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, json=json, headers=headers)


@pytest.fixture
def auth_app():
    app = create_app()
    user = build_user()
    service = StubAuthenticationService(user)
    authorized_dependency = require_permission(PermissionCode.USERS_READ)
    app.dependency_overrides[get_authentication_service] = lambda: service

    @app.get("/test/authorized")
    async def authorized(
        actor: Annotated[
            CurrentActor,
            Depends(authorized_dependency),
        ],
    ):
        return {"tenant_id": str(actor.tenant_id)}

    yield app, service, user
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_login_sets_opaque_httponly_session_cookie(auth_app) -> None:
    app, service, user = auth_app

    response = await _request(
        app,
        "POST",
        "/api/v1/auth/login",
        json={"email": "person@example.com", "password": "password"},
    )

    cookies = response.headers.get_list("set-cookie")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {
        "id": str(user.id),
        "tenant_id": str(user.tenant_id),
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": True,
        # The login response describes what this user can do, exactly as /me
        # does. A client that trusts it must not see an empty application.
        "permissions": sorted(service.permissions),
        # The page sends this back on every change, so a lost CSRF cookie
        # does not lock the person out of saving anything.
        "csrf_token": csrf_token_for_session("raw-session-token"),
    }
    assert any(
        "pharma_session=raw-session-token" in cookie and "HttpOnly" in cookie for cookie in cookies
    )
    assert any("pharma_csrf=" in cookie and "HttpOnly" not in cookie for cookie in cookies)
    assert "raw-session-token" not in response.text
    assert service.session.commit_calls == 1


@pytest.mark.anyio
async def test_invalid_login_is_generic_and_correlated(auth_app) -> None:
    app, service, _ = auth_app
    service.user = None
    request_id = str(uuid4())

    response = await _request(
        app,
        "POST",
        "/api/v1/auth/login",
        json={"email": "unknown@example.com", "password": "wrong"},
        headers={REQUEST_ID_HEADER: request_id},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {
        "error": {
            "code": "invalid_credentials",
            "message": "Invalid email or password",
            "request_id": request_id,
        }
    }
    assert "unknown@example.com" not in response.text


@pytest.mark.anyio
async def test_logout_requires_csrf_and_revokes_session(auth_app) -> None:
    app, service, _ = auth_app
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.cookies.set("pharma_session", service.raw_token)
        client.cookies.set("pharma_csrf", "csrf-token")

        blocked = await client.post("/api/v1/auth/logout")
        allowed = await client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": "csrf-token"},
        )

    assert blocked.status_code == HTTPStatus.FORBIDDEN
    assert allowed.status_code == HTTPStatus.OK
    assert service.revoked_tokens == [service.raw_token]
    assert allowed.json() == {"status": "ok"}
    assert any(
        "pharma_session=" in cookie and "Max-Age=0" in cookie
        for cookie in allowed.headers.get_list("set-cookie")
    )


@pytest.mark.anyio
async def test_session_token_passes_csrf_when_the_csrf_cookie_never_arrived(auth_app) -> None:
    """A proxy in front of the API may pass on only one of the two cookies the
    login sets. The browser then holds the session but no CSRF cookie, and
    every change failed as a stale page however often the person signed in
    again. The token derived from the session does not depend on that cookie.
    """

    app, service, _ = auth_app
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.cookies.set("pharma_session", service.raw_token)

        no_header = await client.post("/api/v1/auth/logout")
        forged = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "guess"})
        allowed = await client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf_token_for_session(service.raw_token)},
        )

    assert no_header.status_code == HTTPStatus.FORBIDDEN
    assert no_header.json()["error"]["details"] == {"header": False, "cookie": False}
    assert forged.status_code == HTTPStatus.FORBIDDEN
    assert forged.json()["error"]["details"] == {"header": True, "cookie": False}
    assert allowed.status_code == HTTPStatus.OK


@pytest.mark.anyio
async def test_me_and_authorized_dependency_use_current_authentication_context(auth_app) -> None:
    app, _, user = auth_app
    context = AuthenticatedContext(
        actor=CurrentActor(
            user_id=user.id,
            tenant_id=user.tenant_id,
            permissions=frozenset({PermissionCode.USERS_READ}),
        ),
        user=user,
        session=AuthSession(
            id=uuid4(),
            user_id=user.id,
            token_hash=hash_session_token("raw-session-token"),
            expires_at=utc_now(),
        ),
    )
    app.dependency_overrides[get_current_authentication] = lambda: context

    me_response = await _request(
        app, "GET", "/api/v1/auth/me", headers={"Cookie": "pharma_session=raw-session-token"}
    )
    protected_response = await _request(app, "GET", "/test/authorized")

    assert me_response.status_code == HTTPStatus.OK
    assert me_response.json()["id"] == str(user.id)
    assert me_response.json()["permissions"] == [PermissionCode.USERS_READ]
    # A reload must hand the page its token again, or the first save after
    # it would fail wherever the CSRF cookie was lost.
    assert me_response.json()["csrf_token"] == csrf_token_for_session("raw-session-token")
    assert protected_response.status_code == HTTPStatus.OK
    assert protected_response.json() == {"tenant_id": str(user.tenant_id)}


@pytest.mark.anyio
async def test_me_without_session_is_unauthenticated(auth_app) -> None:
    response = await _request(auth_app[0], "GET", "/api/v1/auth/me")

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthenticated"
    assert response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_cors_allows_credentials_only_for_configured_frontend(auth_app) -> None:
    transport = httpx.ASGITransport(app=auth_app[0], raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5174",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token",
            },
        )

    assert response.status_code == HTTPStatus.OK
    assert response.headers["access-control-allow-origin"] == "http://localhost:5174"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in response.headers["access-control-allow-headers"].lower()


def test_cookie_secure_setting_is_supported() -> None:
    from starlette.responses import Response

    response = Response()
    _set_auth_cookies(
        response,
        Settings(session_cookie_secure=True),
        "raw-session-token",
    )

    cookies = [
        value.decode("latin-1") for key, value in response.raw_headers if key == b"set-cookie"
    ]
    assert all("Secure" in cookie for cookie in cookies)
