from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.core.errors import ApplicationError
from app.core.middleware import REQUEST_ID_HEADER
from app.main import create_app


@pytest.fixture
def test_app():
    app = create_app()

    @app.get("/raise-application-error")
    def raise_application_error() -> None:
        raise ApplicationError(
            code="not_found",
            message="Resource not found",
            status_code=HTTPStatus.NOT_FOUND,
        )

    @app.get("/raise-unhandled-error")
    def raise_unhandled_error() -> None:
        raise RuntimeError("database password leaked in raw error")

    return app


async def _get(app, path: str, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.get(path, headers=headers)


@pytest.mark.anyio
async def test_generated_request_id_is_returned(test_app) -> None:
    response = await _get(test_app, "/api/v1/health")
    request_id = response.headers[REQUEST_ID_HEADER]

    assert response.status_code == HTTPStatus.OK
    assert UUID(request_id)


@pytest.mark.anyio
async def test_valid_incoming_request_id_is_propagated(test_app) -> None:
    incoming_request_id = str(uuid4())

    response = await _get(
        test_app,
        "/api/v1/health",
        headers={REQUEST_ID_HEADER: incoming_request_id},
    )

    assert response.headers[REQUEST_ID_HEADER] == incoming_request_id


@pytest.mark.anyio
async def test_invalid_incoming_request_id_is_replaced(test_app) -> None:
    response = await _get(
        test_app,
        "/api/v1/health",
        headers={REQUEST_ID_HEADER: "not-a-uuid"},
    )

    assert response.headers[REQUEST_ID_HEADER] != "not-a-uuid"
    assert UUID(response.headers[REQUEST_ID_HEADER])


@pytest.mark.anyio
async def test_application_exception_response_format(test_app) -> None:
    incoming_request_id = str(uuid4())

    response = await _get(
        test_app,
        "/raise-application-error",
        headers={REQUEST_ID_HEADER: incoming_request_id},
    )

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Resource not found",
            "request_id": incoming_request_id,
        }
    }


@pytest.mark.anyio
async def test_404_error_response_format(test_app) -> None:
    response = await _get(test_app, "/missing")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["code"] == "http_error"
    assert response.json()["error"]["message"] == "Not Found"
    assert response.json()["error"]["request_id"] == response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_unhandled_error_does_not_leak_internal_details(test_app) -> None:
    response = await _get(test_app, "/raise-unhandled-error")
    payload = response.json()

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert payload["error"]["code"] == "internal_server_error"
    assert payload["error"]["message"] == "Internal server error"
    assert payload["error"]["request_id"] == response.headers[REQUEST_ID_HEADER]
    assert "database password leaked" not in response.text


@pytest.mark.anyio
async def test_cors_allows_configured_local_frontend_origin(test_app) -> None:
    transport = httpx.ASGITransport(app=test_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == HTTPStatus.OK
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.anyio
async def test_cors_does_not_use_wildcard_origin(test_app) -> None:
    response = await _get(
        test_app,
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.headers["access-control-allow-origin"] != "*"
