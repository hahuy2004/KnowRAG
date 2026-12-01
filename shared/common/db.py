from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, event, func
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SystemMetadata(Base):
    """Foundation metadata; business models are registered by backend.db.registry."""

    __tablename__ = "system_metadata"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False
    )


def make_engine(url: str, timeout_seconds: float = 5) -> AsyncEngine:
    parsed = make_url(url)
    options: dict[str, Any] = {"pool_pre_ping": True}
    if parsed.drivername == "postgresql+asyncpg":
        options.update(pool_timeout=timeout_seconds, connect_args={
            "timeout": timeout_seconds, "command_timeout": timeout_seconds,
        })
    elif parsed.drivername == "sqlite+aiosqlite":
        options["connect_args"] = {"timeout": timeout_seconds}
        if parsed.database not in {None, "", ":memory:"}:
            options["pool_timeout"] = timeout_seconds
    engine = create_async_engine(url, **options)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine.sync_engine, "connect")
        def foreign_keys(connection: Any, _record: Any) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine
