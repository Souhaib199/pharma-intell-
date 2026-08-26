from alembic.script import ScriptDirectory

from app.domains.tenants.models import Tenant


def test_alembic_head_is_tenant_migration() -> None:
    script = ScriptDirectory("alembic")
    heads = script.get_heads()

    assert heads == ["0001_create_tenants"]


def test_tenant_migration_matches_model_table_name() -> None:
    assert Tenant.__tablename__ == "tenants"
    assert "ix_tenants_slug" in {index.name for index in Tenant.__table__.indexes}
