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
    WAREHOUSES_READ = "warehouses.read"
    WAREHOUSES_MANAGE = "warehouses.manage"
    INVENTORY_READ = "inventory.read"
    INVENTORY_MANAGE = "inventory.manage"
    INVENTORY_ADJUST = "inventory.adjust"
    PRICING_READ = "pricing.read"
    PRICING_MANAGE = "pricing.manage"
    ORDERS_READ = "orders.read"
    ORDERS_MANAGE = "orders.manage"
    FULFILLMENT_READ = "fulfillment.read"
    FULFILLMENT_MANAGE = "fulfillment.manage"
    DELIVERIES_READ = "deliveries.read"
    DELIVERIES_MANAGE = "deliveries.manage"
    VEHICLES_READ = "vehicles.read"
    VEHICLES_MANAGE = "vehicles.manage"
    INVOICES_READ = "invoices.read"
    INVOICES_MANAGE = "invoices.manage"
    PAYMENTS_READ = "payments.read"
    PAYMENTS_MANAGE = "payments.manage"
    RECEIVABLES_READ = "receivables.read"
    PURCHASING_READ = "purchasing.read"
    PURCHASING_MANAGE = "purchasing.manage"
    PURCHASING_APPROVE = "purchasing.approve"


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
    PermissionCode.WAREHOUSES_READ.value: (
        "Read warehouses and storage locations in the current tenant."
    ),
    PermissionCode.WAREHOUSES_MANAGE.value: (
        "Create and manage warehouses and storage locations in the current tenant."
    ),
    PermissionCode.INVENTORY_READ.value: (
        "Read stock balances, batches, and movements in the current tenant."
    ),
    PermissionCode.INVENTORY_MANAGE.value: "Receive and transfer stock in the current tenant.",
    PermissionCode.INVENTORY_ADJUST.value: "Adjust stock quantities in the current tenant.",
    PermissionCode.PRICING_READ.value: "Read tenant product prices.",
    PermissionCode.PRICING_MANAGE.value: "Create and manage tenant product prices.",
    PermissionCode.ORDERS_READ.value: "Read pharmacy orders and reservations.",
    PermissionCode.ORDERS_MANAGE.value: "Create, manage, and allocate pharmacy orders.",
    PermissionCode.FULFILLMENT_READ.value: "Read order fulfillment and stock preparation.",
    PermissionCode.FULFILLMENT_MANAGE.value: "Prepare and complete allocated order fulfillment.",
    PermissionCode.DELIVERIES_READ.value: "Read tenant delivery plans and status.",
    PermissionCode.DELIVERIES_MANAGE.value: "Create and manage tenant deliveries.",
    PermissionCode.VEHICLES_READ.value: "Read tenant fleet vehicles.",
    PermissionCode.VEHICLES_MANAGE.value: "Create and manage tenant fleet vehicles.",
    PermissionCode.INVOICES_READ.value: "Read tenant invoices and invoice balances.",
    PermissionCode.INVOICES_MANAGE.value: "Create, issue, and void tenant invoices.",
    PermissionCode.PAYMENTS_READ.value: "Read tenant payments and allocations.",
    PermissionCode.PAYMENTS_MANAGE.value: "Record payments and allocate them to invoices.",
    PermissionCode.RECEIVABLES_READ.value: "Read tenant receivables summaries and balances.",
    PermissionCode.PURCHASING_READ.value: "Read tenant purchase orders and inbound receipts.",
    PermissionCode.PURCHASING_MANAGE.value: "Create purchase orders and receive stock.",
    PermissionCode.PURCHASING_APPROVE.value: "Approve submitted purchase orders.",
}

TENANT_ADMIN_REQUIRED_PERMISSION_CODES = frozenset(
    {
        PermissionCode.USERS_MANAGE.value,
        PermissionCode.ROLES_MANAGE.value,
    }
)
