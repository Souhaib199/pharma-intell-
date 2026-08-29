import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.redis import get_redis_client
from app.db.session import get_db_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "pharma-intelligence-api",
    }


@router.get("/health/version")
def health_version(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return {
        "service": "pharma-intelligence-api",
        "app_version": settings.app_version,
        "build_version": settings.build_version,
    }


@router.get("/health/ready")
async def readiness(settings: Annotated[Settings, Depends(get_settings)]) -> JSONResponse:
    checks = {"database": "unavailable", "redis": "unavailable"}

    async def check_database() -> None:
        async with get_db_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
        checks["database"] = "ok"

    async def check_redis() -> None:
        client = get_redis_client(settings)
        if client is None:
            if settings.readiness_redis_required:
                raise RuntimeError("Redis is required for readiness.")
            checks["redis"] = "not_configured"
            return
        await client.ping()
        checks["redis"] = "ok"

    results = await asyncio.gather(
        asyncio.wait_for(check_database(), timeout=2),
        asyncio.wait_for(check_redis(), timeout=2),
        return_exceptions=True,
    )
    if any(isinstance(result, Exception) for result in results):
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": "pharma-intelligence-api",
                "checks": checks,
            },
        )
    return JSONResponse(
        content={"status": "ready", "service": "pharma-intelligence-api", "checks": checks}
    )
