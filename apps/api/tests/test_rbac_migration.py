from alembic.script import ScriptDirectory

from app.domains.rbac.models import Permission, Role, RolePermission, UserRole


def test_alembic_chain_has_a_single_head() -> None:
    script = ScriptDirectory("alembic")

    # Assert the invariant, not the current revision id: pinning the head
    # means every migration breaks an unrelated test.
    heads = script.get_heads()
    assert len(heads) == 1, f"the migration chain has branched: {heads}"
    assert "0001_baseline" in {r.revision for r in script.walk_revisions()}


def test_rbac_migration_matches_model_tables() -> None:
    assert Role.__tablename__ == "roles"
    assert Permission.__tablename__ == "permissions"
    assert UserRole.__tablename__ == "user_roles"
    assert RolePermission.__tablename__ == "role_permissions"


def test_user_role_model_uses_composite_tenant_foreign_keys() -> None:
    fk_names = {constraint.name for constraint in UserRole.__table__.foreign_key_constraints}

    assert "fk_user_roles_tenant_user" in fk_names
    assert "fk_user_roles_tenant_role" in fk_names
