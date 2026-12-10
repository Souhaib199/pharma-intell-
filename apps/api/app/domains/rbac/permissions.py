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
    PHARMACIES_DELETE = "pharmacies.delete"
    PRODUCTS_READ = "products.read"
    PRODUCTS_MANAGE = "products.manage"
    PRODUCTS_DELETE = "products.delete"
    SUPPLIERS_READ = "suppliers.read"
    SUPPLIERS_MANAGE = "suppliers.manage"
    SUPPLIERS_DELETE = "suppliers.delete"
    WAREHOUSES_READ = "warehouses.read"
    WAREHOUSES_MANAGE = "warehouses.manage"
    WAREHOUSES_DELETE = "warehouses.delete"
    INVENTORY_READ = "inventory.read"
    INVENTORY_MANAGE = "inventory.manage"
    INVENTORY_ADJUST = "inventory.adjust"
    PRICING_READ = "pricing.read"
    PRICING_MANAGE = "pricing.manage"
    PRICING_DELETE = "pricing.delete"
    ORDERS_READ = "orders.read"
    ORDERS_MANAGE = "orders.manage"
    ORDERS_DELETE = "orders.delete"
    FULFILLMENT_READ = "fulfillment.read"
    FULFILLMENT_MANAGE = "fulfillment.manage"
    DELIVERIES_READ = "deliveries.read"
    DELIVERIES_MANAGE = "deliveries.manage"
    VEHICLES_READ = "vehicles.read"
    VEHICLES_MANAGE = "vehicles.manage"
    VEHICLES_DELETE = "vehicles.delete"
    INVOICES_READ = "invoices.read"
    INVOICES_MANAGE = "invoices.manage"
    PAYMENTS_READ = "payments.read"
    PAYMENTS_MANAGE = "payments.manage"
    RECEIVABLES_READ = "receivables.read"
    FINANCE_RECEIVABLES_READ = "finance.receivables.read"
    FINANCE_CREDIT_CONTROL_READ = "finance.credit_control.read"
    FINANCE_CREDIT_CONTROL_CONTACT = "finance.credit_control.contact"
    FINANCE_CREDIT_CONTROL_GRACE = "finance.credit_control.grace"
    FINANCE_CREDIT_CONTROL_GRACE_EXTEND = "finance.credit_control.grace_extend"
    FINANCE_CREDIT_CONTROL_HOLD = "finance.credit_control.hold"
    FINANCE_CREDIT_CONTROL_RELEASE = "finance.credit_control.release"
    FINANCE_CREDIT_CONTROL_OVERRIDE = "finance.credit_control.override"
    FINANCE_CREDIT_CONTROL_TERMS = "finance.credit_control.terms"
    PURCHASING_READ = "purchasing.read"
    PURCHASING_MANAGE = "purchasing.manage"
    PURCHASING_APPROVE = "purchasing.approve"
    PURCHASING_DELETE = "purchasing.delete"
    QUALITY_READ = "quality.read"
    QUALITY_MANAGE = "quality.manage"
    QUALITY_RELEASE = "quality.release"
    QUALITY_RECALL_READ = "quality.recall.read"
    QUALITY_RECALL_CREATE = "quality.recall.create"
    QUALITY_RECALL_REVIEW = "quality.recall.review"
    QUALITY_RECALL_ACTIVATE = "quality.recall.activate"
    QUALITY_RECALL_CONTACT = "quality.recall.contact"
    QUALITY_RECALL_RECEIVE_RETURN = "quality.recall.receive_return"
    QUALITY_RECALL_FINANCE = "quality.recall.finance"
    QUALITY_RECALL_CLOSE = "quality.recall.close"
    SUPPLIER_RETURN_READ = "quality.supplier_return.read"
    SUPPLIER_RETURN_CREATE = "quality.supplier_return.create"
    SUPPLIER_RETURN_REVIEW = "quality.supplier_return.review"
    SUPPLIER_RETURN_APPROVE = "quality.supplier_return.approve"
    SUPPLIER_RETURN_DISPATCH = "quality.supplier_return.dispatch"
    SUPPLIER_CLAIM_READ = "quality.supplier_claim.read"
    SUPPLIER_CLAIM_CREATE = "quality.supplier_claim.create"
    SUPPLIER_CLAIM_MANAGE = "quality.supplier_claim.manage"
    SUPPLIER_CLAIM_RESOLVE = "quality.supplier_claim.resolve"
    INTELLIGENCE_READ = "intelligence.read"
    NOTIFICATIONS_READ = "notifications.read"
    NOTIFICATIONS_MANAGE = "notifications.manage"
    ACTIONS_READ = "actions.read"
    ACTIONS_CREATE = "actions.create"
    ACTIONS_WORK = "actions.work"
    ACTIONS_REVIEW = "actions.review"
    PORTAL_ACCESS_MANAGE = "portal.access.manage"
    ENTITLEMENTS_READ = "entitlements.read"
    ENTITLEMENTS_MANAGE = "entitlements.manage"
    RETURNS_READ = "returns.read"
    RETURNS_MANAGE = "returns.manage"
    COMMERCIAL_ACCOUNTS_READ = "commercial.accounts.read"
    COMMERCIAL_ACCOUNTS_MANAGE = "commercial.accounts.manage"
    COMMERCIAL_PRICING_READ = "commercial.pricing.read"
    COMMERCIAL_PRICING_MANAGE = "commercial.pricing.manage"
    COMMERCIAL_CREDIT_READ = "commercial.credit.read"
    COMMERCIAL_CREDIT_MANAGE = "commercial.credit.manage"
    COMMERCIAL_ORDERS_MANAGE = "commercial.orders.manage"
    COMMERCIAL_RETURNS_READ = "commercial.returns.read"
    COMMERCIAL_RETURNS_MANAGE = "commercial.returns.manage"
    COMMERCIAL_CREDIT_NOTES_READ = "commercial.credit_notes.read"
    COMMERCIAL_CREDIT_NOTES_MANAGE = "commercial.credit_notes.manage"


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
    PermissionCode.PHARMACIES_DELETE.value: (
        "Permanently delete unreferenced pharmacies in the current tenant."
    ),
    PermissionCode.ENTITLEMENTS_READ.value: "Read workspace feature entitlements.",
    PermissionCode.ENTITLEMENTS_MANAGE.value: "Manage workspace feature rules and overrides.",
    PermissionCode.RETURNS_READ.value: "Read customer returns in the current tenant.",
    PermissionCode.RETURNS_MANAGE.value: "Authorize, receive, and resolve customer returns.",
    PermissionCode.PRODUCTS_READ.value: "Read products and manufacturers in the current tenant.",
    PermissionCode.PRODUCTS_MANAGE.value: (
        "Create and manage products and manufacturers in the current tenant."
    ),
    PermissionCode.PRODUCTS_DELETE.value: (
        "Permanently delete unreferenced products and manufacturers in the current tenant."
    ),
    PermissionCode.SUPPLIERS_READ.value: "Read suppliers in the current tenant.",
    PermissionCode.SUPPLIERS_MANAGE.value: "Create and manage suppliers in the current tenant.",
    PermissionCode.SUPPLIERS_DELETE.value: (
        "Permanently delete unreferenced suppliers in the current tenant."
    ),
    PermissionCode.WAREHOUSES_READ.value: (
        "Read warehouses and storage locations in the current tenant."
    ),
    PermissionCode.WAREHOUSES_MANAGE.value: (
        "Create and manage warehouses and storage locations in the current tenant."
    ),
    PermissionCode.WAREHOUSES_DELETE.value: (
        "Permanently delete unreferenced warehouses and locations in the current tenant."
    ),
    PermissionCode.INVENTORY_READ.value: (
        "Read stock balances, batches, and movements in the current tenant."
    ),
    PermissionCode.INVENTORY_MANAGE.value: "Receive and transfer stock in the current tenant.",
    PermissionCode.INVENTORY_ADJUST.value: "Adjust stock quantities in the current tenant.",
    PermissionCode.PRICING_READ.value: "Read tenant product prices.",
    PermissionCode.PRICING_MANAGE.value: "Create and manage tenant product prices.",
    PermissionCode.PRICING_DELETE.value: "Permanently delete unreferenced pricing records.",
    PermissionCode.ORDERS_READ.value: "Read pharmacy orders and reservations.",
    PermissionCode.ORDERS_MANAGE.value: "Create, manage, and allocate pharmacy orders.",
    PermissionCode.ORDERS_DELETE.value: (
        "Permanently delete draft orders without downstream history."
    ),
    PermissionCode.FULFILLMENT_READ.value: "Read order fulfillment and stock preparation.",
    PermissionCode.FULFILLMENT_MANAGE.value: "Prepare and complete allocated order fulfillment.",
    PermissionCode.DELIVERIES_READ.value: "Read tenant delivery plans and status.",
    PermissionCode.DELIVERIES_MANAGE.value: "Create and manage tenant deliveries.",
    PermissionCode.VEHICLES_READ.value: "Read tenant fleet vehicles.",
    PermissionCode.VEHICLES_MANAGE.value: "Create and manage tenant fleet vehicles.",
    PermissionCode.VEHICLES_DELETE.value: "Permanently delete unreferenced fleet vehicles.",
    PermissionCode.INVOICES_READ.value: "Read tenant invoices and invoice balances.",
    PermissionCode.INVOICES_MANAGE.value: "Create, issue, and void tenant invoices.",
    PermissionCode.PAYMENTS_READ.value: "Read tenant payments and allocations.",
    PermissionCode.PAYMENTS_MANAGE.value: "Record payments and allocate them to invoices.",
    PermissionCode.RECEIVABLES_READ.value: "Read tenant receivables summaries and balances.",
    PermissionCode.FINANCE_RECEIVABLES_READ.value: "Read finance receivables and aging.",
    PermissionCode.FINANCE_CREDIT_CONTROL_READ.value: "Read customer credit-control state.",
    PermissionCode.FINANCE_CREDIT_CONTROL_CONTACT.value: "Record customer payment contacts.",
    PermissionCode.FINANCE_CREDIT_CONTROL_GRACE.value: "Grant customer payment grace periods.",
    PermissionCode.FINANCE_CREDIT_CONTROL_GRACE_EXTEND.value: (
        "Extend an existing payment grace period."
    ),
    PermissionCode.FINANCE_CREDIT_CONTROL_HOLD.value: "Place manual customer credit holds.",
    PermissionCode.FINANCE_CREDIT_CONTROL_RELEASE.value: "Release manual customer credit holds.",
    PermissionCode.FINANCE_CREDIT_CONTROL_OVERRIDE.value: (
        "Authorize an order override during a credit hold."
    ),
    PermissionCode.FINANCE_CREDIT_CONTROL_TERMS.value: "Manage customer and tenant payment terms.",
    PermissionCode.PURCHASING_READ.value: "Read tenant purchase orders and inbound receipts.",
    PermissionCode.PURCHASING_MANAGE.value: "Create purchase orders and receive stock.",
    PermissionCode.PURCHASING_APPROVE.value: "Approve submitted purchase orders.",
    PermissionCode.PURCHASING_DELETE.value: (
        "Permanently delete draft purchase orders without receiving history."
    ),
    PermissionCode.QUALITY_READ.value: "Read batch quality states, inspections, and certificates.",
    PermissionCode.QUALITY_MANAGE.value: (
        "Create and complete quality inspections and manage certificate metadata."
    ),
    PermissionCode.QUALITY_RELEASE.value: "Release or reject batches after quality review.",
    PermissionCode.QUALITY_RECALL_READ.value: "Read medicine recall cases and batch traceability.",
    PermissionCode.QUALITY_RECALL_CREATE.value: "Create recall cases and scope affected batches.",
    PermissionCode.QUALITY_RECALL_REVIEW.value: "Review recall scope before activation.",
    PermissionCode.QUALITY_RECALL_ACTIVATE.value: "Activate recalls and block affected batches.",
    PermissionCode.QUALITY_RECALL_CONTACT.value: "Record recall contact and acknowledgement.",
    PermissionCode.QUALITY_RECALL_RECEIVE_RETURN.value: (
        "Receive recalled medicine into quarantine."
    ),
    PermissionCode.QUALITY_RECALL_FINANCE.value: "Link recall financial reconciliation records.",
    PermissionCode.QUALITY_RECALL_CLOSE.value: "Close recall cases with reconciliation evidence.",
    PermissionCode.SUPPLIER_RETURN_READ.value: "Read supplier quality returns.",
    PermissionCode.SUPPLIER_RETURN_CREATE.value: "Create bounded supplier quality returns.",
    PermissionCode.SUPPLIER_RETURN_REVIEW.value: "Review supplier quality return evidence.",
    PermissionCode.SUPPLIER_RETURN_APPROVE.value: (
        "Approve supplier quality returns before dispatch."
    ),
    PermissionCode.SUPPLIER_RETURN_DISPATCH.value: "Dispatch approved supplier quality returns.",
    PermissionCode.SUPPLIER_CLAIM_READ.value: "Read supplier quality claims.",
    PermissionCode.SUPPLIER_CLAIM_CREATE.value: "Open supplier quality claims.",
    PermissionCode.SUPPLIER_CLAIM_MANAGE.value: (
        "Manage supplier claim acknowledgement and evidence."
    ),
    PermissionCode.SUPPLIER_CLAIM_RESOLVE.value: "Resolve supplier claims and link replacements.",
    PermissionCode.INTELLIGENCE_READ.value: "Read tenant-scoped management intelligence.",
    PermissionCode.NOTIFICATIONS_READ.value: "Read tenant-scoped operational notifications.",
    PermissionCode.NOTIFICATIONS_MANAGE.value: "Manage tenant-scoped notification state.",
    # These eleven had no description, and AdministrationService indexes this
    # dict directly when it adds a permission to the catalogue — so granting
    # any of them to a role raised a bare KeyError instead of working.
    PermissionCode.COMMERCIAL_ACCOUNTS_READ.value: "Read commercial customer accounts.",
    PermissionCode.COMMERCIAL_ACCOUNTS_MANAGE.value: (
        "Create and manage commercial customer accounts."
    ),
    PermissionCode.COMMERCIAL_PRICING_READ.value: "Read negotiated commercial price lists.",
    PermissionCode.COMMERCIAL_PRICING_MANAGE.value: "Manage negotiated commercial price lists.",
    PermissionCode.COMMERCIAL_CREDIT_READ.value: "Read commercial customer credit standing.",
    PermissionCode.COMMERCIAL_CREDIT_MANAGE.value: "Manage commercial customer credit standing.",
    PermissionCode.COMMERCIAL_ORDERS_MANAGE.value: (
        "Place and amend orders for a commercial account."
    ),
    PermissionCode.COMMERCIAL_RETURNS_READ.value: "Read returns raised by commercial accounts.",
    PermissionCode.COMMERCIAL_RETURNS_MANAGE.value: "Authorize and resolve commercial returns.",
    PermissionCode.COMMERCIAL_CREDIT_NOTES_READ.value: "Read credit notes issued to customers.",
    PermissionCode.COMMERCIAL_CREDIT_NOTES_MANAGE.value: (
        "Issue and settle credit notes for customers."
    ),
    PermissionCode.ACTIONS_READ.value: "Read the action queue and its history.",
    PermissionCode.ACTIONS_CREATE.value: "Raise an action manually, such as a reported error.",
    PermissionCode.ACTIONS_WORK.value: (
        "Acknowledge, work, evidence, and submit an action for review."
    ),
    PermissionCode.ACTIONS_REVIEW.value: (
        "Close, reject, reopen, or excuse delay on an action raised to someone else."
    ),
    PermissionCode.PORTAL_ACCESS_MANAGE.value: "Manage pharmacy customer portal access.",
}

TENANT_ADMIN_REQUIRED_PERMISSION_CODES = frozenset(
    {
        PermissionCode.USERS_MANAGE.value,
        PermissionCode.ROLES_MANAGE.value,
    }
)
