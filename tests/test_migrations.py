import asyncio
from pathlib import Path
from uuid import uuid4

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


def test_stage3_upgrade_and_roundtrip_preserve_stage2_data(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path / 'stage3-migration.db'}"
    monkeypatch.setenv("DA_DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(ROOT / "alembic.ini"))
    user_id, notebook_id = str(uuid4()), str(uuid4())

    async def seed_or_check(seed=False):
        engine = make_engine(url)
        try:
            async with engine.begin() as db:
                if seed:
                    await db.execute(text(
                        "INSERT INTO users (id,username,display_name,password_hash,role,is_active,created_at) "
                        "VALUES (:id,'migration-user','Synthetic','not-a-real-password','user',true,1)"
                    ), {"id": user_id})
                    await db.execute(text(
                        "INSERT INTO notebooks (id,owner_id,title,description,created_at,updated_at) "
                        "VALUES (:id,:owner,'Preserved','Synthetic',1,1)"
                    ), {"id": notebook_id, "owner": user_id})
                assert (await db.execute(text("SELECT title FROM notebooks WHERE id=:id"),
                                         {"id": notebook_id})).scalar_one() == "Preserved"
        finally:
            await engine.dispose()
    try:
        command.upgrade(config, "0002_accounts_notebooks")
        asyncio.run(seed_or_check(True))
        command.upgrade(config, "head")
        asyncio.run(seed_or_check())
        command.check(config)
        command.downgrade(config, "0002_accounts_notebooks")
        asyncio.run(seed_or_check())
        command.upgrade(config, "head")
        asyncio.run(seed_or_check())
    finally:
        get_settings.cache_clear()
