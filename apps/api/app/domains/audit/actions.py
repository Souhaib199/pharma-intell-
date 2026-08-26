from enum import StrEnum


class AuditActionCode(StrEnum):
    TENANT_UPDATED = "tenant.updated"
    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_ACTIVATED = "user.activated"
    USER_DEACTIVATED = "user.deactivated"
    ROLE_CREATED = "role.created"
    ROLE_UPDATED = "role.updated"
    ROLE_ACTIVATED = "role.activated"
    ROLE_DEACTIVATED = "role.deactivated"
    ROLE_PERMISSION_ADDED = "role.permission_added"
    ROLE_PERMISSION_REMOVED = "role.permission_removed"
    USER_ROLE_ASSIGNED = "user.role_assigned"
    USER_ROLE_REMOVED = "user.role_removed"
    PHARMACY_CREATED = "pharmacy.created"
    PHARMACY_UPDATED = "pharmacy.updated"
    PHARMACY_ACTIVATED = "pharmacy.activated"
    PHARMACY_DEACTIVATED = "pharmacy.deactivated"
    PHARMACY_SUSPENDED = "pharmacy.suspended"
