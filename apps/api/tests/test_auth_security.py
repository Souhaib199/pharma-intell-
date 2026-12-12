from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import Settings
from app.domains.rbac.permissions import FOUNDATIONAL_PERMISSION_CODES
from app.domains.tenants.schemas import TenantCreate
from app.domains.users.schemas import UserCreate
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService
from app.services.provisioning import TenantAdminProvisioningService
from app.services.throttling import LoginThrottleService


class FakePipeline:
    def __init__(self, redis) -> None:
        self.redis = redis
        self.operations = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    def eval(self, script, numkeys, key, window):
        self.operations.append(("eval", script, numkeys, key, window))
        return self

    async def execute(self):
        results = []
        for operation in self.operations:
            if operation[0] == "eval":
                key, window = operation[3:]
                self.redis.values[key] = self.redis.values.get(key, 0) + 1
                if key not in self.redis.ttls:
                    self.redis.ttls[key] = window
                results.append((self.redis.values[key], self.redis.ttls[key]))
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.values = {}
        self.ttls = {}
        self.deleted = []

    def pipeline(self, transaction=True):
        assert transaction is True
        return FakePipeline(self)

    async def delete(self, *keys):
        self.deleted.extend(keys)
        for key in keys:
            self.values.pop(key, None)
            self.ttls.pop(key, None)


class FailingRedis(FakeRedis):
    def pipeline(self, transaction=True):
        class FailingPipeline(FakePipeline):
            async def execute(self):
                raise RedisConnectionError("test outage")

        return FailingPipeline(self)


@pytest.mark.anyio
async def test_login_throttle_enforces_combined_limit_and_ttl_without_raw_email() -> None:
    redis = FakeRedis()
    settings = Settings(
        auth_throttle_key_secret="test-secret",
        auth_throttle_account_limit=20,
        auth_throttle_source_limit=20,
        auth_throttle_combined_limit=2,
        auth_throttle_combined_window_seconds=123,
    )
    service = LoginThrottleService(redis, settings)

    first = await service.record_attempt("person@example.com", "192.0.2.10")
    second = await service.record_attempt("person@example.com", "192.0.2.10")
    blocked = await service.record_attempt("person@example.com", "192.0.2.10")

    assert first.allowed is True
    assert second.allowed is True
    assert blocked.allowed is False
    assert blocked.retry_after == 123
    assert all("person@example.com" not in key for key in redis.values)
    assert all("192.0.2.10" not in key for key in redis.values)

    await service.record_success("person@example.com", "192.0.2.10")
    keys = service._keys("person@example.com", "192.0.2.10")
    assert keys[0] in redis.deleted and keys[2] in redis.deleted
    assert keys[1] not in redis.deleted


@pytest.mark.anyio
async def test_login_throttle_is_fail_open_but_marks_redis_degradation() -> None:
    service = LoginThrottleService(
        FailingRedis(),
        Settings(auth_throttle_key_secret="test-secret"),
    )

    decision = await service.record_attempt("person@example.com", "127.0.0.1")

    assert decision.allowed is True
    assert decision.degraded is True


def test_new_password_policy_allows_passphrases_and_rejects_short_or_long_values() -> None:
    settings = Settings(password_min_length=12, password_max_length=20)
    validate_new_password("correct horse", settings)

    with pytest.raises(ValueError):
        validate_new_password("too-short", settings)
    with pytest.raises(ValueError):
        validate_new_password("x" * 21, settings)


def test_production_throttling_requires_shared_redis_and_hmac_configuration() -> None:
    with pytest.raises(ValueError):
        Settings(app_env="production")

    settings = Settings(
        app_env="production",
        redis_url="redis://localhost:6380/0",
        auth_throttle_key_secret="configured-secret",
    )
    assert settings.auth_throttle_key_secret == "configured-secret"


class FakeSession:
    def __init__(self) -> None:
        self.added = []
        self.flush = AsyncMock()
        self.committed = False
        self.rolled_back = False
        self.rbac = None

    def add(self, item) -> None:
        self.added.append(item)

    async def execute(self, statement, *args, **kwargs):
        """Swallow the scope statements and nothing else.

        Provisioning declares itself cross-tenant, which issues a
        `set_config` on the way in and out. This test is about what gets
        written and what happens when a step fails, not about how the
        scope is applied — that is proved against a real database in
        test_auth_under_rls.py. Anything other than a scope statement is a
        query this fake was never meant to answer, so it says so.
        """
        text = str(statement)
        if "set_config" in text:
            return Mock()
        raise AssertionError(f"FakeSession was asked to run a real query: {text[:80]}")

    class _Transaction:
        def __init__(self, session) -> None:
            self.session = session

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, exc_type, *_):
            if exc_type is None:
                self.session.committed = True
            else:
                self.session.rolled_back = True
            return False

    def begin(self):
        return self._Transaction(self)


class FakeTenantService:
    def __init__(self, session) -> None:
        self.tenant = SimpleNamespace(id=uuid4())
        self.existing = None

    async def get_tenant_by_slug(self, slug):
        return self.existing

    async def create_tenant(self, data):
        return self.tenant


class FakeUserService:
    def __init__(self, session) -> None:
        self.user = SimpleNamespace(id=uuid4(), email="admin@example.com")
        self.existing = None

    async def get_user_by_email(self, email):
        return self.existing

    async def create_user_for_tenant(self, tenant_id, data):
        self.user.email = data.email
        return self.user


class FakeRBACService:
    fail_on_assignment = False

    def __init__(self, session) -> None:
        session.rbac = self
        self.role = SimpleNamespace(id=uuid4(), key="tenant_admin")
        self.permissions = []
        self.assignments = []

    async def create_role_for_tenant(self, tenant_id, data):
        return self.role

    async def get_permission_by_code(self, code):
        return None

    async def create_permission(self, data):
        permission = SimpleNamespace(id=uuid4(), code=data.code)
        self.permissions.append(permission)
        return permission

    async def assign_permission_to_role(self, tenant_id, role, permission):
        if self.fail_on_assignment:
            raise RuntimeError("simulated provisioning failure")
        self.assignments.append(permission.code)

    async def assign_role_to_tenant_user(self, tenant_id, user, role):
        self.assignments.append((user.id, role.key))


class FakeStandardRoles:
    """Records that the new company was given its standard roles; the roles
    themselves are proved against a real database in test_standard_roles.py."""

    given: list = []

    def __init__(self, session) -> None:
        self.session = session

    async def ensure(self, tenant_id):
        FakeStandardRoles.given.append(tenant_id)
        return []


@pytest.mark.anyio
async def test_provisioning_builds_tenant_admin_with_hashed_password(monkeypatch) -> None:
    session = FakeSession()
    monkeypatch.setattr("app.services.provisioning.TenantService", FakeTenantService)
    monkeypatch.setattr("app.services.provisioning.UserService", FakeUserService)
    monkeypatch.setattr("app.services.provisioning.RBACService", FakeRBACService)
    monkeypatch.setattr("app.services.provisioning.StandardRolesService", FakeStandardRoles)
    service = TenantAdminProvisioningService(
        session,
        Settings(
            password_hash_time_cost=1, password_hash_memory_cost=8192, password_hash_parallelism=1
        ),
    )

    result = await service.provision(
        tenant=TenantCreate(
            legal_name="Legal Company",
            display_name="Display Company",
            slug="display-company",
        ),
        user=UserCreate(
            email="admin@example.com",
            first_name="First",
            last_name="Last",
        ),
        password="correct horse battery staple",
    )

    credential = session.added[0]
    assert result.role_key == "tenant_admin"
    assert credential.password_hash.startswith("$argon2id$")
    assert PasswordHasherService(time_cost=1, memory_cost=8192, parallelism=1).verify_password(
        "correct horse battery staple", credential.password_hash
    )
    assert set(session.rbac.assignments) == FOUNDATIONAL_PERMISSION_CODES | {
        (result.user_id, "tenant_admin")
    }
    assert FakeStandardRoles.given[-1] == result.tenant_id
    assert session.committed is True
    assert session.rolled_back is False


@pytest.mark.anyio
async def test_provisioning_rolls_back_when_a_security_assignment_fails(monkeypatch) -> None:
    session = FakeSession()
    monkeypatch.setattr("app.services.provisioning.TenantService", FakeTenantService)
    monkeypatch.setattr("app.services.provisioning.UserService", FakeUserService)
    monkeypatch.setattr("app.services.provisioning.RBACService", FakeRBACService)
    monkeypatch.setattr("app.services.provisioning.StandardRolesService", FakeStandardRoles)
    FakeRBACService.fail_on_assignment = True
    service = TenantAdminProvisioningService(
        session,
        Settings(
            password_hash_time_cost=1, password_hash_memory_cost=8192, password_hash_parallelism=1
        ),
    )

    with pytest.raises(RuntimeError):
        await service.provision(
            tenant=TenantCreate(
                legal_name="Legal Company",
                display_name="Display Company",
                slug="display-company",
            ),
            user=UserCreate(
                email="admin@example.com",
                first_name="First",
                last_name="Last",
            ),
            password="correct horse battery staple",
        )

    FakeRBACService.fail_on_assignment = False
    assert session.committed is False
    assert session.rolled_back is True


def test_foundational_permissions_are_bounded() -> None:
    assert FOUNDATIONAL_PERMISSION_CODES == {
        "tenant.read",
        "tenant.manage",
        "users.read",
        "users.manage",
        "roles.read",
        "roles.manage",
        "audit.read",
        "pharmacies.read",
        "pharmacies.manage",
        "pharmacies.delete",
        "products.read",
        "products.manage",
        "products.delete",
        "suppliers.read",
        "suppliers.manage",
        "suppliers.delete",
        "warehouses.read",
        "warehouses.manage",
        "warehouses.delete",
        "inventory.read",
        "inventory.manage",
        "inventory.adjust",
        "pricing.read",
        "pricing.manage",
        "pricing.delete",
        "orders.read",
        "orders.manage",
        "orders.delete",
        "fulfillment.read",
        "fulfillment.manage",
        "deliveries.read",
        "deliveries.manage",
        "vehicles.read",
        "vehicles.manage",
        "vehicles.delete",
        "invoices.read",
        "invoices.manage",
        "payments.read",
        "payments.manage",
        "receivables.read",
        "purchasing.read",
        "purchasing.manage",
        "purchasing.approve",
        "purchasing.delete",
        "quality.read",
        "quality.manage",
        "quality.release",
        "quality.recall.read",
        "quality.recall.create",
        "quality.recall.review",
        "quality.recall.activate",
        "quality.recall.contact",
        "quality.recall.receive_return",
        "quality.recall.finance",
        "quality.recall.close",
        "intelligence.read",
        "notifications.read",
        "notifications.manage",
        "actions.read",
        "actions.create",
        "actions.work",
        "actions.review",
        "portal.access.manage",
        "entitlements.read",
        "entitlements.manage",
        "returns.read",
        "returns.manage",
        "commercial.accounts.read",
        "commercial.accounts.manage",
        "commercial.pricing.read",
        "commercial.pricing.manage",
        "commercial.credit.read",
        "commercial.credit.manage",
        "commercial.orders.manage",
        "commercial.returns.read",
        "commercial.returns.manage",
        "commercial.credit_notes.read",
        "commercial.credit_notes.manage",
        "quality.supplier_return.read",
        "quality.supplier_return.create",
        "quality.supplier_return.review",
        "quality.supplier_return.approve",
        "quality.supplier_return.dispatch",
        "quality.supplier_claim.read",
        "quality.supplier_claim.create",
        "quality.supplier_claim.manage",
        "quality.supplier_claim.resolve",
        "finance.receivables.read",
        "finance.credit_control.read",
        "finance.credit_control.contact",
        "finance.credit_control.grace",
        "finance.credit_control.grace_extend",
        "finance.credit_control.hold",
        "finance.credit_control.release",
        "finance.credit_control.override",
        "finance.credit_control.terms",
    }


def test_every_permission_has_a_description() -> None:
    """The admin API renders PERMISSION_DESCRIPTIONS[code] for every code, so
    a permission added without one is a KeyError in production, not a gap in
    the documentation."""
    from app.domains.rbac.permissions import PERMISSION_DESCRIPTIONS, PermissionCode

    missing = sorted(c.value for c in PermissionCode if c.value not in PERMISSION_DESCRIPTIONS)
    assert missing == []
    orphaned = sorted(set(PERMISSION_DESCRIPTIONS) - {c.value for c in PermissionCode})
    assert orphaned == []
