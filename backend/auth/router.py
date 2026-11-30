from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from backend.auth import service
from backend.auth.schemas import AuthRead, LoginInput
from backend.core.dependencies import Current
from backend.core.security import (
    AUTH_PATH,
    CSRF_COOKIE,
    clear_cookies,
    digest,
    require_origin,
    set_cookies,
)
from backend.db.session import DB

router = APIRouter(prefix=AUTH_PATH, tags=["authentication"])


@router.post("/login", response_model=AuthRead)
async def login(body: LoginInput, request: Request, response: Response, db: DB) -> AuthRead:
    require_origin(request)
    user, session, access, refresh, csrf = await service.login_session(body, request, db)
    set_cookies(response, request.app.state.settings, access, refresh, csrf, session.expires_at)
    return service.auth_read(user, session, csrf)


@router.get("/me", response_model=AuthRead)
async def me(request: Request, identity: Current) -> AuthRead:
    csrf = request.cookies.get(CSRF_COOKIE, "")
    if digest(csrf) != identity.session.csrf_digest:
        raise HTTPException(401, "Session cookies are incomplete")
    return service.auth_read(identity.user, identity.session, csrf)


@router.post("/refresh", response_model=AuthRead)
async def refresh(request: Request, response: Response, db: DB) -> AuthRead:
    user, session, access, next_refresh, csrf = await service.rotate_session(request, db)
    set_cookies(response, request.app.state.settings, access, next_refresh, csrf, session.expires_at)
    return service.auth_read(user, session, csrf)


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: DB) -> None:
    await service.logout_session(request, db)
    clear_cookies(response, request.app.state.settings)


@router.get("/sessions")
async def sessions(identity: Current, db: DB) -> dict[str, Any]:
    return await service.list_sessions(identity, db)


@router.delete("/sessions/{session_id}", status_code=204)
async def revoke_session(session_id: UUID, request: Request, response: Response, identity: Current, db: DB) -> None:
    await service.revoke_session(session_id, identity, db)
    if str(session_id) == identity.session.id:
        clear_cookies(response, request.app.state.settings)
