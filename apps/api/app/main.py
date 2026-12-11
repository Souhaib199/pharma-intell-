from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.actions import router as actions_router
from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.credit_control import router as credit_control_router
from app.api.v1.customer_segments import router as customer_segments_router
from app.api.v1.destructions import router as destructions_router
from app.api.v1.documents import router as documents_router
from app.api.v1.fulfillment import router as fulfillment_router
from app.api.v1.health import router as health_router
from app.api.v1.imports import router as imports_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.logistics import router as logistics_router
from app.api.v1.near_expiry import router as near_expiry_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.orders import orders_router, pricing_router
from app.api.v1.pharmacies import router as pharmacies_router
from app.api.v1.pharmacy_management import router as pharmacy_management_router
from app.api.v1.pharmacy_pos import router as pharmacy_pos_router
from app.api.v1.pharmacy_retail_operations import router as pharmacy_retail_operations_router
from app.api.v1.portal import router as portal_router
from app.api.v1.portal_access import router as portal_access_router
from app.api.v1.pricing_policy import router as pricing_policy_router
from app.api.v1.pricing_quotes import router as pricing_quotes_router
from app.api.v1.purchasing import router as purchasing_router
from app.api.v1.purchasing_intake import router as purchasing_intake_router
from app.api.v1.quality import router as quality_router
from app.api.v1.recalls import router as recalls_router
from app.api.v1.receivables import router as receivables_router
from app.api.v1.regulatory_documents import router as regulatory_documents_router
from app.api.v1.reorder_points import router as reorder_points_router
from app.api.v1.returns import router as returns_router
from app.api.v1.supplier_quality import router as supplier_quality_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    REQUEST_ID_HEADER,
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.redis import dispose_redis_client
from app.db.session import dispose_db_engine

API_V1_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await dispose_redis_client()
    await dispose_db_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url="/redoc" if settings.api_docs_enabled else None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins(),
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Authorization",
            "Content-Type",
            REQUEST_ID_HEADER,
            settings.csrf_header_name,
            "X-Institution-Workspace-ID",
        ],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestIDMiddleware, app_name=settings.app_name)
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=settings.security_headers_enabled,
        hsts_enabled=settings.hsts_enabled,
        hsts_max_age=settings.hsts_max_age,
        content_security_policy=settings.content_security_policy,
    )
    register_exception_handlers(app)
    app.include_router(health_router, prefix=API_V1_PREFIX)
    app.include_router(auth_router, prefix=API_V1_PREFIX)
    app.include_router(admin_router, prefix=API_V1_PREFIX)
    app.include_router(pharmacies_router, prefix=API_V1_PREFIX)
    app.include_router(catalog_router, prefix=API_V1_PREFIX)
    app.include_router(credit_control_router, prefix=API_V1_PREFIX)
    app.include_router(near_expiry_router, prefix=API_V1_PREFIX)
    app.include_router(reorder_points_router, prefix=API_V1_PREFIX)
    app.include_router(destructions_router, prefix=API_V1_PREFIX)
    app.include_router(regulatory_documents_router, prefix=API_V1_PREFIX)
    app.include_router(imports_router, prefix=API_V1_PREFIX)
    app.include_router(inventory_router, prefix=API_V1_PREFIX)
    app.include_router(pricing_router, prefix=API_V1_PREFIX)
    app.include_router(orders_router, prefix=API_V1_PREFIX)
    app.include_router(fulfillment_router, prefix=API_V1_PREFIX)
    app.include_router(logistics_router, prefix=API_V1_PREFIX)
    app.include_router(receivables_router, prefix=API_V1_PREFIX)
    app.include_router(customer_segments_router, prefix=API_V1_PREFIX)
    app.include_router(returns_router, prefix=API_V1_PREFIX)
    app.include_router(purchasing_router, prefix=API_V1_PREFIX)
    app.include_router(purchasing_intake_router, prefix=API_V1_PREFIX)
    app.include_router(documents_router, prefix=API_V1_PREFIX)
    app.include_router(quality_router, prefix=API_V1_PREFIX)
    app.include_router(recalls_router, prefix=API_V1_PREFIX)
    app.include_router(supplier_quality_router, prefix=API_V1_PREFIX)
    app.include_router(intelligence_router, prefix=API_V1_PREFIX)
    app.include_router(actions_router, prefix=API_V1_PREFIX)
    app.include_router(pricing_quotes_router, prefix=API_V1_PREFIX)
    app.include_router(pricing_policy_router, prefix=API_V1_PREFIX)
    app.include_router(notifications_router, prefix=API_V1_PREFIX)
    app.include_router(portal_router, prefix=API_V1_PREFIX)
    app.include_router(pharmacy_management_router, prefix=API_V1_PREFIX)
    app.include_router(pharmacy_pos_router, prefix=API_V1_PREFIX)
    app.include_router(pharmacy_retail_operations_router, prefix=API_V1_PREFIX)
    app.include_router(portal_access_router, prefix=API_V1_PREFIX)

    return app


app = create_app()
