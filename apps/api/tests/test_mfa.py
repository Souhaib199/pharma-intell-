"""Second factor: enrolment, verification, replay and recovery."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pyotp
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.metadata  # noqa: F401
from app.db.base import Base
from app.domains.auth.mfa_models import UserMfaSecret
from app.domains.rbac.role_templates import permissions_for
from app.services.mfa import (
    MFA_REQUIRED_PERMISSIONS,
    MfaAlreadyConfirmed,
    MfaInvalidCode,
    MfaNotEnrolled,
    MfaService,
    mfa_is_required,
)

pytestmark = pytest.mark.anyio

KEY = "a-test-encryption-key-not-used-anywhere-real"


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            Base.metadata.create_all,
            tables=[
                Base.metadata.tables["user_mfa_secrets"],
                Base.metadata.tables["user_mfa_recovery_codes"],
            ],
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


class Clock:
    """A controllable now(), so the replay guard and the drift window can be
    tested without sleeping."""

    def __init__(self, start: datetime | None = None) -> None:
        self._at = start or datetime.now(UTC)

    def __call__(self) -> datetime:
        return self._at

    def advance(self, **delta: float) -> None:
        self._at += timedelta(**delta)


def code_for(secret: str, at: datetime | None = None) -> str:
    totp = pyotp.TOTP(secret, digits=6, interval=30)
    return totp.at(at or datetime.now(UTC))


# --------------------------------------------------------------- policy


def test_roles_that_move_money_or_release_stock_require_a_second_factor() -> None:
    for role in ("owner", "comptable", "quality_pharmacist"):
        assert mfa_is_required(set(permissions_for(role))), f"{role} should require MFA"


def test_roles_that_cannot_do_damage_alone_do_not_require_one() -> None:
    # A warehouse operator scans and stores. Worth protecting, not worth
    # making them carry an authenticator to do their job.
    assert not mfa_is_required(set(permissions_for("warehouse")))
    assert not mfa_is_required(set(permissions_for("auditor")))


def test_the_required_set_is_about_capability_not_seniority() -> None:
    assert "payments.manage" in MFA_REQUIRED_PERMISSIONS
    assert "quality.release" in MFA_REQUIRED_PERMISSIONS
    assert "purchasing.approve" in MFA_REQUIRED_PERMISSIONS
    assert "inventory.read" not in MFA_REQUIRED_PERMISSIONS


# ------------------------------------------------------------ enrolment


async def test_enrolment_is_not_active_until_confirmed(session) -> None:
    """An abandoned enrolment must not lock anyone out of their account."""
    service = MfaService(session, KEY)
    user = uuid4()

    await service.begin_enrolment(user, "sohaib@atpharm.dz")
    assert await service.is_enrolled(user) is False


async def test_confirming_with_a_valid_code_activates_the_factor(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()

    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    assert await service.is_enrolled(user) is True


async def test_confirming_with_a_wrong_code_does_not_activate(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    await service.begin_enrolment(user, "sohaib@atpharm.dz")

    with pytest.raises(MfaInvalidCode):
        await service.confirm_enrolment(user, "000000")
    assert await service.is_enrolled(user) is False


async def test_enrolment_cannot_be_restarted_once_confirmed(session) -> None:
    """Otherwise anyone with a live session could quietly swap the factor."""
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    with pytest.raises(MfaAlreadyConfirmed):
        await service.begin_enrolment(user, "sohaib@atpharm.dz")


async def test_the_secret_is_encrypted_at_rest(session) -> None:
    """A leaked backup must not hand over everyone's second factor."""
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await session.flush()

    stored = await session.get(UserMfaSecret, user)
    assert stored is not None
    assert enrolment.secret not in stored.secret_encrypted
    assert stored.secret_encrypted.startswith("gAAAAA")  # Fernet


async def test_a_different_key_cannot_read_the_secret(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    from app.services.mfa import MfaError

    other = MfaService(session, "a-completely-different-key")
    with pytest.raises(MfaError):
        await other.verify(user, code_for(enrolment.secret))


# -------------------------------------------------------------- sign-in


async def test_verify_accepts_a_current_code(session) -> None:
    clock = Clock()
    service = MfaService(session, KEY, now=clock)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret, clock()))

    # The confirming code is spent, so move past its window.
    clock.advance(seconds=90)
    await service.verify(user, code_for(enrolment.secret, clock()))


async def test_a_code_cannot_be_replayed(session) -> None:
    """A TOTP code is valid for 30 seconds. Without a replay guard, anyone
    who observes it can reuse it inside that window."""
    clock = Clock()
    service = MfaService(session, KEY, now=clock)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret, clock()))

    clock.advance(seconds=90)
    code = code_for(enrolment.secret, clock())
    await service.verify(user, code)

    with pytest.raises(MfaInvalidCode, match="already been used"):
        await service.verify(user, code)


async def test_a_code_from_the_next_window_is_accepted_for_clock_drift(session) -> None:
    """A phone 30 seconds fast still works; two minutes out does not."""
    clock = Clock()
    service = MfaService(session, KEY, now=clock)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret, clock()))

    clock.advance(seconds=90)
    drifted = code_for(enrolment.secret, clock() + timedelta(seconds=30))
    await service.verify(user, drifted)

    clock.advance(seconds=90)
    far_out = code_for(enrolment.secret, clock() + timedelta(seconds=300))
    with pytest.raises(MfaInvalidCode):
        await service.verify(user, far_out)


async def test_verify_rejects_a_user_with_no_second_factor(session) -> None:
    service = MfaService(session, KEY)
    with pytest.raises(MfaNotEnrolled):
        await service.verify(uuid4(), "123456")


async def test_verify_rejects_nonsense(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    for rubbish in ("", "abcdef", "12345", "99999999"):
        with pytest.raises(MfaInvalidCode):
            await service.verify(user, rubbish)


# ------------------------------------------------------------- recovery


async def test_a_recovery_code_works_exactly_once(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    assert await service.remaining_recovery_codes(user) == 10

    code = enrolment.recovery_codes[0]
    await service.verify(user, code)
    assert await service.remaining_recovery_codes(user) == 9

    with pytest.raises(MfaInvalidCode):
        await service.verify(user, code)


async def test_recovery_codes_are_hashed_not_stored(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await session.flush()

    from sqlalchemy import select

    from app.domains.auth.mfa_models import UserMfaRecoveryCode

    stored = list(await session.scalars(select(UserMfaRecoveryCode)))
    hashes = {record.code_hash for record in stored}
    for plaintext in enrolment.recovery_codes:
        assert plaintext not in hashes


async def test_recovery_codes_avoid_look_alike_characters(session) -> None:
    """A code read off paper and typed by a pharmacist at 8am."""
    service = MfaService(session, KEY)
    enrolment = await service.begin_enrolment(uuid4(), "sohaib@atpharm.dz")
    for code in enrolment.recovery_codes:
        assert not set(code) & set("OIL01"), f"ambiguous characters in {code}"


async def test_disabling_removes_the_secret_and_the_codes(session) -> None:
    service = MfaService(session, KEY)
    user = uuid4()
    enrolment = await service.begin_enrolment(user, "sohaib@atpharm.dz")
    await service.confirm_enrolment(user, code_for(enrolment.secret))

    await service.disable(user)
    assert await service.is_enrolled(user) is False
    assert await service.remaining_recovery_codes(user) == 0
