from http import HTTPStatus
from uuid import uuid4

import httpx
import pytest

from app.api.dependencies import (
    get_current_authentication,
    get_current_portal_context,
    get_portal_auth_service,
)
from app.core.errors import ApplicationError
from app.db.mixins import utc_now
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.portal.models import (
    PharmacyMembership,
    PortalMembershipRole,
    PortalMembershipStatus,
    PortalSession,
    PortalUser,
    PortalUserStatus,
)
from app.domains.portal.service import PortalContext
from app.main import create_app


def portal_context() -> PortalContext:
    tenant_id = uuid4()
    user = PortalUser(
        id=uuid4(),
        tenant_id=tenant_id,
        email="portal@example.com",
        normalized_email="portal@example.com",
        password_hash="not-returned",
        status=PortalUserStatus.ACTIVE.value,
    )
    membership = PharmacyMembership(
        id=uuid4(),
        tenant_id=tenant_id,
        pharmacy_id=uuid4(),
        portal_user_id=user.id,
        role=PortalMembershipRole.BUYER.value,
        status=PortalMembershipStatus.ACTIVE.value,
    )
    pharmacy = Pharmacy(
        id=membership.pharmacy_id,
        tenant_id=tenant_id,
        legal_name="Portal Pharmacy",
        trade_name="Portal Pharmacy",
        customer_code="PORTAL-01",
        status=PharmacyStatus.ACTIVE.value,
        country_code="DZ",
    )
    session = PortalSession(
        id=uuid4(),
        tenant_id=tenant_id,
        portal_user_id=user.id,
        token_hash="session-hash",
        expires_at=utc_now(),
    )
    return PortalContext(user, membership, pharmacy, session)


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    cookies = kwargs.pop("cookies", None)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if cookies:
            client.cookies.update(cookies)
        return await client.request(method, path, **kwargs)


@pytest.mark.anyio
async def test_portal_me_uses_separate_customer_safe_context() -> None:
    app = create_app()
    context = portal_context()
    app.dependency_overrides[get_current_portal_context] = lambda: context

    response = await request(app, "GET", "/api/v1/portal/me")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["pharmacy_id"] == str(context.membership.pharmacy_id)
    assert "password_hash" not in response.text
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_internal_routes_do_not_accept_portal_identity() -> None:
    app = create_app()

    async def deny_internal_identity():
        raise ApplicationError(
            code="unauthenticated", message="Authentication required", status_code=401
        )

    app.dependency_overrides[get_current_authentication] = deny_internal_identity
    response = await request(
        app,
        "GET",
        "/api/v1/admin/users",
        cookies={"pharma_portal_session": "portal-session"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthenticated"
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_portal_logout_does_not_use_internal_csrf_cookie() -> None:
    class StubPortalAuthService:
        class Session:
            async def commit(self):
                return None

        session = Session()

        async def revoke_session(self, raw_token):
            assert raw_token is None
            return False

    app = create_app()
    app.dependency_overrides[get_portal_auth_service] = lambda: StubPortalAuthService()
    response = await request(
        app,
        "POST",
        "/api/v1/portal/logout",
        cookies={"pharma_session": "internal-session", "pharma_csrf": "internal-csrf"},
        headers={"X-CSRF-Token": "internal-csrf"},
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_portal_changes_take_the_token_derived_from_the_portal_session() -> None:
    """The staff fix, on the pharmacy's side: a proxy that drops the second
    Set-Cookie must not leave a signed-in pharmacy unable to change anything,
    and a request with no token at all is still refused."""
    from app.services.authentication import csrf_token_for_session

    class StubPortalAuthService:
        class Session:
            async def commit(self):
                return None

        session = Session()

        async def revoke_session(self, raw_token):
            return True

    app = create_app()
    app.dependency_overrides[get_current_portal_context] = portal_context
    app.dependency_overrides[get_portal_auth_service] = lambda: StubPortalAuthService()
    cookies = {"pharma_portal_session": "portal-session"}

    me = await request(app, "GET", "/api/v1/portal/me", cookies=cookies)
    assert me.json()["csrf_token"] == csrf_token_for_session("portal-session")

    accepted = await request(
        app,
        "POST",
        "/api/v1/portal/logout",
        cookies=cookies,
        headers={"X-CSRF-Token": me.json()["csrf_token"]},
    )
    assert accepted.status_code == HTTPStatus.OK

    refused = await request(app, "POST", "/api/v1/portal/logout", cookies=cookies)
    assert refused.status_code == HTTPStatus.FORBIDDEN
    assert refused.json()["error"]["details"] == {"header": False, "cookie": False}
    app.dependency_overrides.clear()
