"""Tenant administrator API routes."""

from fastapi import APIRouter

from app.api.v1.admin import (
    audit,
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
router.include_router(system.router)
