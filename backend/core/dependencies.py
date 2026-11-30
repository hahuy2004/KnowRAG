"""Request authentication and role enforcement; never trust client-supplied roles."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select

from backend.core.security import ACCESS_COOKIE, digest, now, require_csrf
from backend.db.models import AuthSession, User
from backend.db.session import DB


@dataclass
class Identity:
    user: User
    session: AuthSession


async def current_identity(request: Request, db: DB) -> Identity:
    raw = request.cookies.get(ACCESS_COOKIE, "")
    if not raw or len(raw) > 128:
        raise HTTPException(401, "Authentication required")
    row = (await db.execute(
        select(AuthSession, User).join(User, User.id == AuthSession.user_id).where(
            AuthSession.access_digest == digest(raw),
            AuthSession.revoked_at.is_(None),
            AuthSession.access_expires_at > now(),
            AuthSession.expires_at > now(),
            User.is_active.is_(True),
        )
    )).first()
    if row is None:
        raise HTTPException(401, "Authentication required")
    identity = Identity(row[1], row[0])
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        require_csrf(request, identity.session.csrf_digest)
    return identity


Current = Annotated[Identity, Depends(current_identity)]


async def admin_identity(identity: Current) -> Identity:
    if identity.user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    return identity


Admin = Annotated[Identity, Depends(admin_identity)]
