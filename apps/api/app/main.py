from fastapi import FastAPI

from app.api.v1.health import router as health_router
from app.core.config import get_settings

API_V1_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
    )
    app.include_router(health_router, prefix=API_V1_PREFIX)

    return app


app = create_app()
