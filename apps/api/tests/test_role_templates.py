"""The role model carries legal constraints. These tests hold them in place."""

import pytest

from app.domains.rbac.permissions import PermissionCode
from app.domains.rbac.role_templates import ROLE_TEMPLATES, permissions_for, withheld_for

ALL_CODES = {code.value for code in PermissionCode}


def test_every_template_references_real_permissions() -> None:
    for key in ROLE_TEMPLATES:
        unknown = set(permissions_for(key)) - ALL_CODES
        assert not unknown, f"{key} references permissions that do not exist: {unknown}"


def test_only_the_pharmacist_can_release_a_batch() -> None:
    """The arrêté of 30 September 2025 makes release a pharmacist act.

    The owner sees everything and still cannot do this one.
    """
    release = PermissionCode.QUALITY_RELEASE.value
    holders = [key for key in ROLE_TEMPLATES if release in permissions_for(key)]
    assert holders == ["quality_pharmacist"], (
        f"quality.release must belong to the pharmacist alone, found: {holders}"
    )


def test_only_the_pharmacist_can_close_a_recall() -> None:
    close = PermissionCode.QUALITY_RECALL_CLOSE.value
    holders = [key for key in ROLE_TEMPLATES if close in permissions_for(key)]
    assert holders == ["quality_pharmacist"], holders


def test_the_comptable_raises_purchase_orders_but_cannot_approve_them() -> None:
    """Ordering from the supplier and paying the supplier is the whole cash
    cycle. Approval has to sit with someone else."""
    comptable = permissions_for("comptable")
    assert PermissionCode.PURCHASING_MANAGE.value in comptable
    assert PermissionCode.PAYMENTS_MANAGE.value in comptable
    assert PermissionCode.PURCHASING_APPROVE.value not in comptable
    assert PermissionCode.PURCHASING_APPROVE.value in permissions_for("owner")


def test_the_owner_is_not_a_pharmacist() -> None:
    owner = permissions_for("owner")
    withheld = withheld_for("owner")
    for code in (PermissionCode.QUALITY_RELEASE, PermissionCode.QUALITY_RECALL_CLOSE):
        assert code.value not in owner
        assert code.value in withheld, "a withheld permission must record why"


def test_the_warehouse_cannot_write_off_its_own_variance() -> None:
    warehouse = permissions_for("warehouse")
    assert PermissionCode.INVENTORY_MANAGE.value in warehouse
    assert PermissionCode.INVENTORY_ADJUST.value not in warehouse


def test_the_order_desk_can_quote_prices_but_not_change_them() -> None:
    desk = permissions_for("order_desk")
    assert PermissionCode.PRICING_READ.value in desk
    assert PermissionCode.PRICING_MANAGE.value not in desk


def test_the_auditor_changes_nothing() -> None:
    writes = [code for code in permissions_for("auditor") if not code.endswith(".read")]
    assert not writes, f"auditor holds write permissions: {writes}"


@pytest.mark.parametrize("key", sorted(ROLE_TEMPLATES))
def test_withheld_permissions_are_actually_withheld(key: str) -> None:
    granted = set(permissions_for(key))
    for code in withheld_for(key):
        assert code not in granted, f"{key} both grants and withholds {code}"


@pytest.mark.parametrize("key", sorted(ROLE_TEMPLATES))
def test_every_role_is_described_in_french_and_arabic(key: str) -> None:
    template = ROLE_TEMPLATES[key]
    assert template["name"] and template["name_ar"] and template["description"]


def test_the_comptable_can_put_a_delivery_on_a_shelf() -> None:
    """Receiving a supplier's delivery means picking the depot and location
    it goes to, so whoever receives must be able to see them."""
    comptable = permissions_for("comptable")
    assert PermissionCode.WAREHOUSES_READ.value in comptable
    assert PermissionCode.WAREHOUSES_MANAGE.value not in comptable
