"""Default role templates for a distributor tenant.

These are the roles AT PHARM and IMLAB actually run on. A tenant may define
its own roles on top; these are what a new tenant is provisioned with.

Two rules shape this file, and neither is a preference:

1. A non-pharmacist cannot release a batch. The arrêté of 30 September 2025
   requires a pharmacien directeur technique, and quality release is that
   person's act. The owner sees everything and releases nothing. Seniority
   does not substitute for a licence.

2. Whoever raises a purchase order does not approve it. The comptable orders
   from the supplier and pays the supplier, which is the whole cash cycle in
   one pair of hands. `purchasing.approve` is therefore held by the owner,
   not the comptable. The permission already existed separately from
   `purchasing.manage`, so the backend anticipated this.

Pharmacies are not in this file at all. A pharmacy user authenticates
through the portal and holds portal capabilities, never tenant permissions,
so a customer cannot hold a distributor role by construction.
"""

from app.domains.rbac.permissions import PermissionCode as P

# Everything readable, for a role that must see without touching.
_ALL_READ = tuple(code for code in P if code.value.endswith(".read"))


ROLE_TEMPLATES: dict[str, dict[str, object]] = {
    # ------------------------------------------------------------------
    "owner": {
        "name": "Propriétaire / Direction",
        "name_ar": "المالك / الإدارة",
        "description": (
            "Sees every record in the tenant and approves what others raise. "
            "Not a pharmacist: cannot release a batch or close a recall."
        ),
        "permissions": (
            *_ALL_READ,
            P.AUDIT_READ,
            P.INTELLIGENCE_READ,
            # master data and configuration
            P.TENANT_MANAGE,
            P.USERS_MANAGE,
            P.ROLES_MANAGE,
            P.PRODUCTS_MANAGE,
            P.SUPPLIERS_MANAGE,
            P.PHARMACIES_MANAGE,
            P.WAREHOUSES_MANAGE,
            P.VEHICLES_MANAGE,
            P.PRICING_MANAGE,
            P.COMMERCIAL_PRICING_MANAGE,
            P.PORTAL_ACCESS_MANAGE,
            P.ENTITLEMENTS_MANAGE,
            # the approval half of every maker-checker pair
            P.PURCHASING_APPROVE,
            P.FINANCE_CREDIT_CONTROL_OVERRIDE,
            P.FINANCE_CREDIT_CONTROL_TERMS,
            P.SUPPLIER_RETURN_APPROVE,
            P.QUALITY_RECALL_CREATE,
            P.QUALITY_RECALL_ACTIVATE,
            # the action queue: raises and reviews, does not work them
            P.ACTIONS_READ,
            P.ACTIONS_CREATE,
            P.ACTIONS_REVIEW,
        ),
        # Explicitly withheld, with the reason, so nobody "fixes" it later.
        "withheld": {
            P.QUALITY_RELEASE: "Pharmacist act. Requires the pharmacien directeur technique.",
            P.QUALITY_RECALL_CLOSE: "Pharmacist act. Closure is a regulated decision.",
            P.INVENTORY_ADJUST: "Raised by the warehouse, approved here, never both.",
            P.ACTIONS_WORK: (
                "Reviews what others fixed. Doing the work and signing it off "
                "is the same hand twice."
            ),
        },
    },
    # ------------------------------------------------------------------
    "quality_pharmacist": {
        "name": "Pharmacien directeur technique",
        "name_ar": "الصيدلي المدير التقني",
        "description": (
            "The licensed pharmacist. The only role that can release a batch "
            "into sellable stock, close a recall, or sign a quality decision."
        ),
        "permissions": (
            P.QUALITY_READ,
            P.QUALITY_MANAGE,
            P.QUALITY_RELEASE,
            P.QUALITY_RECALL_READ,
            P.QUALITY_RECALL_REVIEW,
            P.QUALITY_RECALL_CONTACT,
            P.QUALITY_RECALL_RECEIVE_RETURN,
            P.QUALITY_RECALL_CLOSE,
            P.SUPPLIER_CLAIM_READ,
            P.SUPPLIER_CLAIM_CREATE,
            P.SUPPLIER_CLAIM_RESOLVE,
            P.SUPPLIER_RETURN_READ,
            P.SUPPLIER_RETURN_REVIEW,
            P.PRODUCTS_READ,
            P.INVENTORY_READ,
            P.WAREHOUSES_READ,
            P.SUPPLIERS_READ,
            P.AUDIT_READ,
            P.ACTIONS_READ,
            P.ACTIONS_CREATE,
            P.ACTIONS_WORK,
            P.ACTIONS_REVIEW,
        ),
        "withheld": {
            P.PAYMENTS_MANAGE: "Quality and money stay apart.",
            P.PRICING_MANAGE: "Quality and commerce stay apart.",
        },
    },
    # ------------------------------------------------------------------
    "comptable": {
        "name": "Comptable",
        "name_ar": "المحاسب",
        "description": (
            "Orders from the supplier, records what the bank receives, and "
            "pays the supplier. Raises purchase orders but does not approve "
            "them: the owner does."
        ),
        "permissions": (
            # ordering from the source
            P.PURCHASING_READ,
            P.PURCHASING_MANAGE,
            P.SUPPLIERS_READ,
            P.SUPPLIERS_MANAGE,
            P.PRODUCTS_READ,
            P.PRICING_READ,
            # money in and money out
            P.INVOICES_READ,
            P.INVOICES_MANAGE,
            P.PAYMENTS_READ,
            P.PAYMENTS_MANAGE,
            P.RECEIVABLES_READ,
            P.FINANCE_RECEIVABLES_READ,
            P.FINANCE_CREDIT_CONTROL_READ,
            P.FINANCE_CREDIT_CONTROL_CONTACT,
            P.COMMERCIAL_CREDIT_NOTES_READ,
            P.COMMERCIAL_CREDIT_NOTES_MANAGE,
            P.COMMERCIAL_RETURNS_READ,
            # context needed to reconcile
            P.ORDERS_READ,
            P.PHARMACIES_READ,
            P.INVENTORY_READ,
            # which depot and shelf a supplier's delivery is put on
            P.WAREHOUSES_READ,
            P.DELIVERIES_READ,
            P.AUDIT_READ,
            P.ACTIONS_READ,
            P.ACTIONS_CREATE,
            P.ACTIONS_WORK,
            P.ACTIONS_REVIEW,
        ),
        "withheld": {
            P.PURCHASING_APPROVE: (
                "Raising a purchase order and approving it cannot be the same "
                "person. The owner approves."
            ),
            P.QUALITY_RELEASE: "Not a pharmacist.",
            P.FINANCE_CREDIT_CONTROL_OVERRIDE: "Credit limits are the owner's call.",
            P.PRICING_MANAGE: "Selling prices are set by the owner, within the regulated ceiling.",
        },
    },
    # ------------------------------------------------------------------
    "order_desk": {
        "name": "Service commercial / Téléphone",
        "name_ar": "خدمة الزبائن / الهاتف",
        "description": (
            "Takes telephone orders, helps pharmacies use the portal, checks "
            "that what was ordered matches what shipped, and raises Actions "
            "when it does not."
        ),
        "permissions": (
            P.ORDERS_READ,
            P.ORDERS_MANAGE,
            P.PHARMACIES_READ,
            P.PRODUCTS_READ,
            P.PRICING_READ,
            P.COMMERCIAL_PRICING_READ,
            P.INVENTORY_READ,
            P.FULFILLMENT_READ,
            P.DELIVERIES_READ,
            P.INVOICES_READ,
            P.RETURNS_READ,
            P.RETURNS_MANAGE,
            P.COMMERCIAL_RETURNS_READ,
            P.NOTIFICATIONS_READ,
            P.NOTIFICATIONS_MANAGE,
            P.FINANCE_CREDIT_CONTROL_READ,
            P.PORTAL_ACCESS_MANAGE,
            P.ACTIONS_READ,
            P.ACTIONS_CREATE,
            P.ACTIONS_WORK,
        ),
        "withheld": {
            P.PRICING_MANAGE: "Can quote the price list, cannot change it.",
            P.ACTIONS_REVIEW: "Reports the error; someone else confirms it was fixed.",
            P.FINANCE_CREDIT_CONTROL_RELEASE: "A credit hold is released by finance, not the desk.",
            P.ORDERS_DELETE: "Orders are cancelled with a reason, never deleted.",
            P.QUALITY_RELEASE: "Not a pharmacist.",
        },
    },
    # ------------------------------------------------------------------
    "warehouse": {
        "name": "Magasinier",
        "name_ar": "عامل المخزن",
        "description": (
            "Receives, scans, puts away, picks and loads. Records storage "
            "conditions, which is what drives the margin increments."
        ),
        "permissions": (
            P.INVENTORY_READ,
            P.INVENTORY_MANAGE,
            P.WAREHOUSES_READ,
            P.PRODUCTS_READ,
            P.FULFILLMENT_READ,
            P.FULFILLMENT_MANAGE,
            P.DELIVERIES_READ,
            P.PURCHASING_READ,
            P.QUALITY_READ,
            P.ACTIONS_READ,
            P.ACTIONS_CREATE,
            P.ACTIONS_WORK,
        ),
        "withheld": {
            P.QUALITY_RELEASE: "Receiving stock is not releasing it.",
            P.ACTIONS_REVIEW: "Fixes the variance; the owner or the comptable confirms it.",
            P.INVENTORY_ADJUST: (
                "A count variance is raised for approval, never silently written off."
            ),
            P.PRICING_READ: "The warehouse does not need to see margins.",
        },
    },
    # ------------------------------------------------------------------
    "auditor": {
        "name": "Auditeur",
        "name_ar": "المدقّق",
        "description": "Reads everything, including the audit trail. Changes nothing.",
        "permissions": (*_ALL_READ, P.AUDIT_READ),
        "withheld": {},
    },
}


def permissions_for(role_key: str) -> tuple[str, ...]:
    """Permission codes for a template role, de-duplicated and sorted."""
    template = ROLE_TEMPLATES[role_key]
    codes = {code.value for code in template["permissions"]}  # type: ignore[union-attr]
    return tuple(sorted(codes))


def withheld_for(role_key: str) -> dict[str, str]:
    """Permissions deliberately kept off a role, and why."""
    template = ROLE_TEMPLATES[role_key]
    return {code.value: reason for code, reason in template["withheld"].items()}  # type: ignore[union-attr]
