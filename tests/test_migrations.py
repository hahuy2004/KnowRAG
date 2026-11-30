import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from shared.common.config import get_settings
from shared.common.db import make_engine

ROOT = Path(__file__).resolve().parents[1]


def test_migration_upgrade_downgrade_and_upgrade(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DA_DATABASE_URL", url)
    monkeypatch.setenv("DA_ENVIRONMENT", "test")
    get_settings.cache_clear()
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "infra/migrations"))

    async def snapshot():
        engine = make_engine(url)
        try:
            async with engine.connect() as connection:
                tables = await connection.run_sync(lambda conn: inspect(conn).get_table_names())
                rows = (
                    (await connection.execute(text("SELECT key FROM system_metadata"))).scalars().all()
                    if "system_metadata" in tables
                    else []
                )
            return tables, rows
        finally:
            await engine.dispose()

    try:
        command.upgrade(config, "0001_foundation")
        assert "users" not in asyncio.run(snapshot())[0]
        command.upgrade(config, "head")
        tables, rows = asyncio.run(snapshot())
        assert "system_metadata" in tables
        assert rows == ["foundation"]
        assert {"users", "notebooks", "auth_sessions", "refresh_tokens", "login_buckets"} <= set(tables)
        command.downgrade(config, "0001_foundation")
        assert "users" not in asyncio.run(snapshot())[0]
        assert asyncio.run(snapshot())[1] == ["foundation"]
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        assert "system_metadata" not in asyncio.run(snapshot())[0]
        command.upgrade(config, "head")
        assert asyncio.run(snapshot())[1] == ["foundation"]
    finally:
        get_settings.cache_clear()
