from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.core.errors import ApplicationError
from app.core.config import get_settings
from app.core.logging import configure_logging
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
        raise RuntimeError("unexpected failure marker")

    @app.post("/accept-body")
    def accept_body() -> dict[str, bool]:
        return {"ok": True}

    return app


async def _get(app, path: str, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.get(path, headers=headers)


async def _post(
    app,
    path: str,
    headers: dict[str, str] | None = None,
    content: str | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.post(path, headers=headers, content=content)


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
    assert "unexpected failure marker" not in response.text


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
                "Origin": "http://localhost:5174",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == HTTPStatus.OK
    assert response.headers["access-control-allow-origin"] == "http://localhost:5174"


@pytest.mark.anyio
async def test_cors_does_not_use_wildcard_origin(test_app) -> None:
    response = await _get(
        test_app,
        "/api/v1/health",
        headers={"Origin": "http://localhost:5174"},
    )

    assert response.headers["access-control-allow-origin"] != "*"


def test_logging_configuration_initializes() -> None:
    configure_logging("INFO", "text")
    configure_logging("INFO", "json")


@pytest.mark.anyio
async def test_request_log_contains_safe_http_fields(test_app, monkeypatch) -> None:
    logs = []

    def capture_log(message, extra):
        logs.append({"message": message, **extra})

    monkeypatch.setattr("app.core.middleware.logger.info", capture_log)

    request_id = str(uuid4())
    response = await _get(
        test_app,
        "/api/v1/health",
        headers={REQUEST_ID_HEADER: request_id},
    )

    assert response.status_code == HTTPStatus.OK
    assert logs[-1]["message"] == "http_request"
    assert logs[-1]["request_id"] == request_id
    assert logs[-1]["method"] == "GET"
    assert logs[-1]["path"] == "/api/v1/health"
    assert logs[-1]["status_code"] == HTTPStatus.OK
    assert isinstance(logs[-1]["duration_ms"], float)
    assert logs[-1]["service"] == "Pharma Intelligence API"


@pytest.mark.anyio
async def test_request_log_does_not_capture_sensitive_headers_or_body(
    test_app,
    monkeypatch,
) -> None:
    logs = []

    def capture_log(message, extra):
        logs.append({"message": message, **extra})

    monkeypatch.setattr("app.core.middleware.logger.info", capture_log)

    response = await _post(
        test_app,
        "/accept-body",
        headers={
            "Authorization": "Sensitive test auth value",
            "Cookie": "session=sensitive-cookie-value",
        },
        content="sensitive-body-value",
    )

    assert response.status_code == HTTPStatus.OK
    logged_values = " ".join(str(value) for value in logs[-1].values())
    assert "Sensitive test auth value" not in logged_values
    assert "sensitive-cookie-value" not in logged_values
    assert "sensitive-body-value" not in logged_values


@pytest.mark.anyio
async def test_security_headers_are_applied_to_health_response(test_app) -> None:
    response = await _get(test_app, "/api/v1/health")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in response.headers["permissions-policy"]


@pytest.mark.anyio
async def test_security_headers_are_applied_to_error_responses(test_app) -> None:
    response = await _get(test_app, "/missing")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_docs_remain_available_by_default(test_app) -> None:
    response = await _get(test_app, "/docs")

    assert response.status_code == HTTPStatus.OK
    assert "Swagger UI" in response.text


@pytest.mark.anyio
async def test_docs_can_be_disabled_by_configuration(monkeypatch) -> None:
    monkeypatch.setenv("API_DOCS_ENABLED", "false")
    get_settings.cache_clear()
    app = create_app()

    docs_response = await _get(app, "/docs")
    redoc_response = await _get(app, "/redoc")
    openapi_response = await _get(app, "/openapi.json")

    assert docs_response.status_code == HTTPStatus.NOT_FOUND
    assert redoc_response.status_code == HTTPStatus.NOT_FOUND
    assert openapi_response.status_code == HTTPStatus.NOT_FOUND

    get_settings.cache_clear()


@pytest.mark.anyio
async def test_hsts_is_absent_by_default(test_app) -> None:
    response = await _get(test_app, "/api/v1/health")

    assert "strict-transport-security" not in response.headers


@pytest.mark.anyio
async def test_hsts_is_enabled_only_when_configured(monkeypatch) -> None:
    monkeypatch.setenv("HSTS_ENABLED", "true")
    monkeypatch.setenv("HSTS_MAX_AGE", "60")
    get_settings.cache_clear()
    app = create_app()

    response = await _get(app, "/api/v1/health")

    assert response.headers["strict-transport-security"] == (
        "max-age=60; includeSubDomains"
    )

    get_settings.cache_clear()


@pytest.mark.anyio
async def test_csp_is_not_set_by_default_for_development_docs(test_app) -> None:
    response = await _get(test_app, "/docs")

    assert response.status_code == HTTPStatus.OK
    assert "content-security-policy" not in response.headers
