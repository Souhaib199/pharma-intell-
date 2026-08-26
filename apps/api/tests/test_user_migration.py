from alembic.script import ScriptDirectory

from app.domains.users.models import User


def test_alembic_head_is_user_migration() -> None:
    script = ScriptDirectory("alembic")
    revisions = [revision.revision for revision in script.walk_revisions()]

    assert "0002_create_users" in revisions


def test_user_migration_matches_model_table_structure() -> None:
    table = User.__table__
    foreign_keys = list(table.c.tenant_id.foreign_keys)

    assert User.__tablename__ == "users"
    assert "ix_users_normalized_email" in {index.name for index in table.indexes}
    assert "ix_users_tenant_id" in {index.name for index in table.indexes}
    assert foreign_keys[0].ondelete == "RESTRICT"
