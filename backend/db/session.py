from asyncio import Semaphore
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.common.config import Settings
from shared.common.db import make_engine


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    config: Settings = application.state.settings
    engine = make_engine(config.database_url.get_secret_value()) if config.database_enabled else None
    application.state.session_factory = (
        async_sessionmaker(engine, expire_on_commit=False) if engine else None
    )
    application.state.password_slots = Semaphore(2)
    application.state.upload_slots = Semaphore(2)
    try:
        yield
    finally:
        if engine:
            await engine.dispose()


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise HTTPException(503, "Database is not configured")
    try:
        async with factory() as session:
            yield session
    except (SQLAlchemyError, TimeoutError, OSError):
        # Session context rolls back/closes, including when failure occurs during cleanup.
        # Never return database exception text or the connection URL.
        raise HTTPException(503, "Database is unavailable; verify configuration and migrations") from None


DB = Annotated[AsyncSession, Depends(get_db)]
