"""Tenant administrator API routes."""

from fastapi import APIRouter

from app.api.v1.admin import (
    audit,
    equipment,
    institutional_commercial,
    marketplace,
    professional,
    roles,
    system,
    tenant,
    users,
)

router = APIRouter(prefix="/admin")
router.include_router(tenant.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(audit.router)
router.include_router(professional.router)
router.include_router(equipment.router)
router.include_router(institutional_commercial.router)
router.include_router(marketplace.router)
router.include_router(system.router)
