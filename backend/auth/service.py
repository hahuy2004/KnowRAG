from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy import case, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.auth.schemas import AuthRead, LoginInput
from backend.core.dependencies import Identity
from backend.core.security import (
    CSRF_COOKIE,
    PASSWORD_HASHER,
    REFRESH_COOKIE,
    digest,
    dummy_hash,
    now,
    require_csrf,
    token,
    verify_password,
)
from backend.db.models import AuthSession, LoginBucket, RefreshToken, User
from backend.users.schemas import UserRead


async def count_attempt(db: AsyncSession, key: str, limit: int) -> None:
    timestamp = now()
    dialect = db.get_bind().dialect.name
    if dialect not in {"postgresql", "sqlite"}:
        raise HTTPException(503, "Unsupported database")
    expired = LoginBucket.expires_at <= timestamp
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    result = await db.execute(
        insert(LoginBucket).values(key=key, attempts=1, expires_at=timestamp + 300)
        .on_conflict_do_update(
            index_elements=[LoginBucket.key],
            set_={
                "attempts": case((expired, 1), else_=LoginBucket.attempts + 1),
                "expires_at": case((expired, timestamp + 300), else_=LoginBucket.expires_at),
            },
            where=or_(expired, LoginBucket.attempts < limit),
        ).returning(LoginBucket.key)
    )
    if result.scalar_one_or_none() is None:
        await db.rollback()
        raise HTTPException(429, "Too many login attempts")
    await db.commit()


def auth_read(user: User, session: AuthSession, csrf: str) -> AuthRead:
    return AuthRead(
        user=UserRead.model_validate(user), csrf_token=csrf,
        access_expires_at=session.access_expires_at, session_expires_at=session.expires_at,
    )


async def login_session(
    body: LoginInput, request: Request, db: AsyncSession,
) -> tuple[User, AuthSession, str, str, str]:
    ip = request.client.host if request.client else "unknown"
    await count_attempt(db, digest("ip:" + ip), 50)
    await count_attempt(db, digest("username:" + body.username), 10)
    user = await db.scalar(select(User).where(User.username == body.username))
    async with request.app.state.password_slots:
        encoded = user.password_hash if user is not None else await run_in_threadpool(dummy_hash)
        valid = await run_in_threadpool(verify_password, encoded, body.password.get_secret_value())
    if user is None or not valid or not user.is_active:
        raise HTTPException(401, "Invalid username or password")
    user = await db.scalar(select(User).where(User.id == user.id).with_for_update()
                           .execution_options(populate_existing=True))
    if user is None or not user.is_active:
        raise HTTPException(401, "Invalid username or password")
    if PASSWORD_HASHER.check_needs_rehash(user.password_hash):
        async with request.app.state.password_slots:
            user.password_hash = await run_in_threadpool(PASSWORD_HASHER.hash, body.password.get_secret_value())
    # Replacing this browser's login must not leave its prior session alive.
    previous = request.cookies.get(REFRESH_COOKIE, "")
    if previous:
        session_id = await db.scalar(select(RefreshToken.session_id).where(RefreshToken.digest == digest(previous)))
        if session_id is not None:
            await db.execute(update(AuthSession).where(AuthSession.id == session_id).values(revoked_at=now()))
    access, refresh, csrf = token(), token(), token()
    settings = request.app.state.settings
    timestamp = now()
    session = AuthSession(
        user_id=user.id, access_digest=digest(access), csrf_digest=digest(csrf),
        created_at=timestamp, access_expires_at=timestamp + settings.access_ttl_seconds,
        expires_at=timestamp + settings.session_ttl_seconds,
    )
    db.add(session)
    await db.flush()
    db.add(RefreshToken(digest=digest(refresh), session_id=session.id))
    await db.commit()
    return user, session, access, refresh, csrf


async def refresh_identity(request: Request, db: AsyncSession) -> tuple[RefreshToken, AuthSession, User]:
    raw = request.cookies.get(REFRESH_COOKIE, "")
    if not raw or len(raw) > 128:
        raise HTTPException(401, "Session expired")
    row = (await db.execute(
        select(RefreshToken.session_id, AuthSession.user_id)
        .join(AuthSession, RefreshToken.session_id == AuthSession.id)
        .where(RefreshToken.digest == digest(raw))
    )).first()
    if row is None:
        raise HTTPException(401, "Session expired")
    # A consistent user -> session -> refresh-token lock order avoids deadlocks with disable/login.
    user = await db.scalar(select(User).where(User.id == row[1]).with_for_update()
                           .execution_options(populate_existing=True))
    session = await db.scalar(select(AuthSession).where(AuthSession.id == row[0]).with_for_update()
                              .execution_options(populate_existing=True))
    if user is None or session is None:
        raise HTTPException(401, "Session expired")
    require_csrf(request, session.csrf_digest)
    if session.revoked_at is not None or session.expires_at <= now() or not user.is_active:
        raise HTTPException(401, "Session expired")
    old = await db.scalar(select(RefreshToken).where(RefreshToken.digest == digest(raw)).with_for_update()
                          .execution_options(populate_existing=True))
    if old is None:
        raise HTTPException(401, "Session expired")
    return old, session, user


async def rotate_session(request: Request, db: AsyncSession) -> tuple[User, AuthSession, str, str, str]:
    old, session, user = await refresh_identity(request, db)
    consumed = await db.execute(
        update(RefreshToken).where(RefreshToken.digest == old.digest, RefreshToken.consumed_at.is_(None))
        .values(consumed_at=now()).returning(RefreshToken.digest)
    )
    if consumed.scalar_one_or_none() is None:
        # Retain consumed digests until session expiry to detect replay durably.
        session.revoked_at = now()
        await db.commit()
        raise HTTPException(401, "Session expired")
    access, next_refresh = token(), token()
    session.access_digest = digest(access)
    session.access_expires_at = min(now() + request.app.state.settings.access_ttl_seconds, session.expires_at)
    db.add(RefreshToken(digest=digest(next_refresh), session_id=session.id))
    await db.commit()
    csrf = request.cookies[CSRF_COOKIE]
    return user, session, access, next_refresh, csrf


async def logout_session(request: Request, db: AsyncSession) -> None:
    _old, session, _user = await refresh_identity(request, db)
    session.revoked_at = now()
    await db.commit()


async def list_sessions(identity: Identity, db: AsyncSession) -> dict[str, Any]:
    rows = (await db.scalars(select(AuthSession).where(
        AuthSession.user_id == identity.user.id, AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now(),
    ).order_by(AuthSession.created_at.desc(), AuthSession.id).limit(100))).all()
    return {"items": [
        {"id": item.id, "created_at": item.created_at, "expires_at": item.expires_at,
         "current": item.id == identity.session.id} for item in rows
    ]}


async def revoke_session(session_id: UUID, identity: Identity, db: AsyncSession) -> None:
    result = await db.execute(update(AuthSession).where(
        AuthSession.id == str(session_id), AuthSession.user_id == identity.user.id,
        AuthSession.revoked_at.is_(None),
    ).values(revoked_at=now()).returning(AuthSession.id))
    if result.scalar_one_or_none() is None:
        raise HTTPException(404, "Session not found")
    await db.commit()
