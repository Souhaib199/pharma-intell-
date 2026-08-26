from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User, UserStatus
from app.domains.users.schemas import UserCreate, UserUpdate, normalize_email


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_user_for_tenant(self, tenant_id: UUID, data: UserCreate) -> User:
        normalized_email = normalize_email(data.email)
        user = User(
            tenant_id=tenant_id,
            email=normalized_email,
            normalized_email=normalized_email,
            first_name=data.first_name,
            last_name=data.last_name,
            status=UserStatus.ACTIVE.value,
        )
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return user

    async def get_user_for_tenant(self, tenant_id: UUID, user_id: UUID) -> User | None:
        statement = select(User).where(User.tenant_id == tenant_id, User.id == user_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        statement = select(User).where(User.normalized_email == normalize_email(email))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update_user_for_tenant(
        self,
        tenant_id: UUID,
        user: User,
        data: UserUpdate,
    ) -> User:
        if user.tenant_id != tenant_id:
            raise ValueError("User does not belong to the provided tenant.")

        update_data = data.model_dump(exclude_unset=True, exclude_none=True)
        if "email" in update_data:
            update_data["email"] = normalize_email(update_data["email"])
            update_data["normalized_email"] = update_data["email"]

        if "status" in update_data and update_data["status"] is not None:
            update_data["status"] = update_data["status"].value

        for field, value in update_data.items():
            setattr(user, field, value)

        await self.session.flush()
        await self.session.refresh(user)
        return user

    async def activate_user_for_tenant(self, tenant_id: UUID, user: User) -> User:
        return await self.update_user_for_tenant(
            tenant_id,
            user,
            UserUpdate(status=UserStatus.ACTIVE),
        )

    async def deactivate_user_for_tenant(self, tenant_id: UUID, user: User) -> User:
        return await self.update_user_for_tenant(
            tenant_id,
            user,
            UserUpdate(status=UserStatus.INACTIVE),
        )
