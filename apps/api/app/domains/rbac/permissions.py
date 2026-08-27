from enum import StrEnum


class PermissionCode(StrEnum):
    TENANT_READ = "tenant.read"
    TENANT_MANAGE = "tenant.manage"
    USERS_READ = "users.read"
    USERS_MANAGE = "users.manage"
    ROLES_READ = "roles.read"
    ROLES_MANAGE = "roles.manage"
    AUDIT_READ = "audit.read"
    PHARMACIES_READ = "pharmacies.read"
    PHARMACIES_MANAGE = "pharmacies.manage"
    PRODUCTS_READ = "products.read"
    PRODUCTS_MANAGE = "products.manage"
    SUPPLIERS_READ = "suppliers.read"
    SUPPLIERS_MANAGE = "suppliers.manage"


FOUNDATIONAL_PERMISSION_CODES = frozenset(permission.value for permission in PermissionCode)

PERMISSION_DESCRIPTIONS = {
    PermissionCode.TENANT_READ.value: "Read the current tenant configuration.",
    PermissionCode.TENANT_MANAGE.value: "Update the current tenant configuration.",
    PermissionCode.USERS_READ.value: "Read users in the current tenant.",
    PermissionCode.USERS_MANAGE.value: "Create and manage users in the current tenant.",
    PermissionCode.ROLES_READ.value: "Read roles and permissions in the current tenant.",
    PermissionCode.ROLES_MANAGE.value: "Create and manage roles in the current tenant.",
    PermissionCode.AUDIT_READ.value: "Read security audit events in the current tenant.",
    PermissionCode.PHARMACIES_READ.value: "Read pharmacies in the current tenant.",
    PermissionCode.PHARMACIES_MANAGE.value: "Create and manage pharmacies in the current tenant.",
    PermissionCode.PRODUCTS_READ.value: "Read products and manufacturers in the current tenant.",
    PermissionCode.PRODUCTS_MANAGE.value: (
        "Create and manage products and manufacturers in the current tenant."
    ),
    PermissionCode.SUPPLIERS_READ.value: "Read suppliers in the current tenant.",
    PermissionCode.SUPPLIERS_MANAGE.value: "Create and manage suppliers in the current tenant.",
}

TENANT_ADMIN_REQUIRED_PERMISSION_CODES = frozenset(
    {
        PermissionCode.USERS_MANAGE.value,
        PermissionCode.ROLES_MANAGE.value,
    }
)
