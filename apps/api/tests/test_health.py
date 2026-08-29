import asyncio

import httpx

from app.main import app


def test_application_imports() -> None:
    assert app.title == "Pharma Intelligence API"


def test_health_endpoint() -> None:
    async def request_health() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.get("/api/v1/health")

    response = asyncio.run(request_health())

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "pharma-intelligence-api",
    }


def test_health_version_endpoint() -> None:
    async def request_version() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.get("/api/v1/health/version")

    response = asyncio.run(request_version())

    assert response.status_code == 200
    assert response.json() == {
        "service": "pharma-intelligence-api",
        "app_version": "0.1.0",
        "build_version": "development",
    }
