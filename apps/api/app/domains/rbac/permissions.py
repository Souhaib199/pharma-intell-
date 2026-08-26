from enum import StrEnum


class PermissionCode(StrEnum):
    TENANT_READ = "tenant.read"
    TENANT_MANAGE = "tenant.manage"
    USERS_READ = "users.read"
    USERS_MANAGE = "users.manage"
    ROLES_READ = "roles.read"
    ROLES_MANAGE = "roles.manage"


FOUNDATIONAL_PERMISSION_CODES = frozenset(permission.value for permission in PermissionCode)
