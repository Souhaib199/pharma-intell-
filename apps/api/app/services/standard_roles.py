"""Give a company the standard distributor roles.

The templates in `role_templates.py` are the roles a distributor actually
runs on (owner, pharmacist, comptable, order desk, warehouse, auditor). A
company that only has its first administrator role cannot hand anyone a
job without building each role by hand and knowing every permission it
needs, and would likely get the maker-checker splits wrong.

A company's roles are its own once they exist. This only adds a template
role the company does not have yet, judged by key and by name, so a role
it built or edited by hand is never touched and never duplicated.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.rbac.models import Permission, Role, RolePermission, RoleStatus
from app.domains.rbac.permissions import PERMISSION_DESCRIPTIONS
from app.domains.rbac.role_templates import ROLE_TEMPLATES, permissions_for


class StandardRolesService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure(self, tenant_id: UUID) -> list[str]:
        """Add the template roles this company lacks. Returns the keys added."""
        rows = await self.session.execute(
            select(Role.key, Role.name).where(Role.tenant_id == tenant_id)
        )
        keys: set[str] = set()
        names: set[str] = set()
        for key, name in rows:
            keys.add(key)
            names.add(name.casefold())

        added: list[str] = []
        for key, template in ROLE_TEMPLATES.items():
            name = str(template["name"])
            if key in keys or name.casefold() in names:
                continue
            role = Role(
                tenant_id=tenant_id,
                key=key,
                name=name,
                description=str(template["description"]),
                status=RoleStatus.ACTIVE.value,
            )
            self.session.add(role)
            await self.session.flush()
            for code in permissions_for(key):
                permission = await self._permission(code)
                self.session.add(RolePermission(role_id=role.id, permission_id=permission.id))
            added.append(key)
        await self.session.flush()
        return added

    async def _permission(self, code: str) -> Permission:
        permission = await self.session.scalar(select(Permission).where(Permission.code == code))
        if permission is None:
            permission = Permission(code=code, description=PERMISSION_DESCRIPTIONS[code])
            self.session.add(permission)
            await self.session.flush()
        return permission
