from uuid import UUID

from fastapi import APIRouter, Query, Request

from backend.core.dependencies import Admin
from backend.db.models import User
from backend.db.session import DB
from backend.users import service
from backend.users.schemas import UserCreate, UserPage, UserRead, UserStatus

router = APIRouter(prefix="/api/v1/admin/users", tags=["account administration"])


@router.get("", response_model=UserPage)
async def list_users(
    admin: Admin, db: DB, page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> UserPage:
    return await service.list_users(db, page, page_size)


@router.post("", response_model=UserRead, status_code=201)
async def create_user(body: UserCreate, request: Request, admin: Admin, db: DB) -> User:
    return await service.create_user(body, db, request.app.state.password_slots)


@router.patch("/{user_id}", response_model=UserRead)
async def set_user_status(user_id: UUID, body: UserStatus, admin: Admin, db: DB) -> User:
    return await service.set_user_status(user_id, body, db)
