from asyncio import Semaphore
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.core.security import PASSWORD_HASHER, now
from backend.db.models import AuthSession, User
from backend.users.schemas import UserCreate, UserPage, UserRead, UserStatus


async def list_users(
    db: AsyncSession, page: int, page_size: int,
) -> UserPage:
    total = await db.scalar(select(func.count()).select_from(User))
    rows = (await db.scalars(select(User).order_by(User.username)
                            .offset((page - 1) * page_size).limit(page_size))).all()
    return UserPage(items=[UserRead.model_validate(u) for u in rows],
                    total=total or 0, page=page, page_size=page_size)


async def create_user(body: UserCreate, db: AsyncSession, password_slots: Semaphore) -> User:
    async with password_slots:
        encoded = await run_in_threadpool(PASSWORD_HASHER.hash, body.password.get_secret_value())
    user = User(username=body.username, display_name=body.display_name,
                password_hash=encoded,
                role="user", is_active=True, created_at=now())
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Username already exists") from None
    return user


async def set_user_status(user_id: UUID, body: UserStatus, db: AsyncSession) -> User:
    user = await db.scalar(select(User).where(User.id == str(user_id)).with_for_update()
                           .execution_options(populate_existing=True))
    if user is None:
        raise HTTPException(404, "User not found")
    if user.role == "admin":
        raise HTTPException(403, "Administrator accounts cannot be changed here")
    user.is_active = body.is_active
    # Both disable and re-enable revoke old sessions; re-enabling never resurrects them.
    await db.execute(update(AuthSession).where(AuthSession.user_id == user.id).values(revoked_at=now()))
    await db.commit()
    return user
