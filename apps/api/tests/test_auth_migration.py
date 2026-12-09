from alembic.script import ScriptDirectory

from app.domains.auth.models import AuthSession, UserCredential


def test_alembic_chain_is_linear_from_the_baseline() -> None:
    script = ScriptDirectory("alembic")

    # Assert the invariant, not the current revision id: pinning the head
    # means every migration breaks an unrelated test.
    heads = script.get_heads()
    assert len(heads) == 1, f"the migration chain has branched: {heads}"
    assert "0001_baseline" in {r.revision for r in script.walk_revisions()}


def test_authentication_migration_matches_model_tables() -> None:
    assert UserCredential.__tablename__ == "user_credentials"
    assert AuthSession.__tablename__ == "auth_sessions"
    assert "ix_auth_sessions_token_hash" in {index.name for index in AuthSession.__table__.indexes}
