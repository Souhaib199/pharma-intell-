from alembic.script import ScriptDirectory

from app.domains.auth.models import AuthSession, UserCredential


def test_alembic_head_is_authentication_migration() -> None:
    script = ScriptDirectory("alembic")

    assert script.get_heads() == ["0028_institutional_commercial_permissions"]


def test_authentication_migration_matches_model_tables() -> None:
    assert UserCredential.__tablename__ == "user_credentials"
    assert AuthSession.__tablename__ == "auth_sessions"
    assert "ix_auth_sessions_token_hash" in {index.name for index in AuthSession.__table__.indexes}
