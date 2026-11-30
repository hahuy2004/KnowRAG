"""Explicit local maintenance commands; never create schema or credentials on API startup."""

import argparse
import asyncio
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.core.security import PASSWORD_HASHER, now
from backend.db.models import AuthSession, LoginBucket, RefreshToken, User, new_id
from backend.users.schemas import UserCreate
from shared.common.config import get_settings
from shared.common.db import SystemMetadata, make_engine


async def bootstrap_admin(body: UserCreate) -> str:
    settings = get_settings()
    if not settings.database_enabled:
        raise ValueError("Enable DA_DATABASE_ENABLED and run migrations first")
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            if await db.scalar(select(User.id).where(User.role == "admin")):
                raise ValueError("An administrator already exists; bootstrap is disabled")
            identifier = new_id()
            db.add(SystemMetadata(key="stage2_admin_bootstrap", value={"user_id": identifier}))
            db.add(User(
                id=identifier, username=body.username, display_name=body.display_name,
                password_hash=PASSWORD_HASHER.hash(body.password.get_secret_value()),
                role="admin", is_active=True, created_at=now(),
            ))
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                raise ValueError("Bootstrap already completed or username already exists") from None
            return identifier
    finally:
        await engine.dispose()


async def purge_expired_sessions() -> None:
    settings = get_settings()
    if not settings.database_enabled:
        raise ValueError("Database must be enabled")
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        async with async_sessionmaker(engine)() as db:
            timestamp = now()
            expired = select(AuthSession.id).where(AuthSession.expires_at <= timestamp)
            await db.execute(delete(RefreshToken).where(RefreshToken.session_id.in_(expired)))
            await db.execute(delete(AuthSession).where(AuthSession.expires_at <= timestamp))
            await db.execute(delete(LoginBucket).where(LoginBucket.expires_at <= timestamp))
            await db.commit()
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    bootstrap = commands.add_parser("bootstrap-admin")
    bootstrap.add_argument("--username", required=True)
    bootstrap.add_argument("--display-name", required=True)
    commands.add_parser("purge-expired-sessions")
    args = parser.parse_args()
    if args.command == "bootstrap-admin":
        password = getpass("Password (12-128 characters): ")
        if password != getpass("Confirm password: "):
            parser.exit(1, "Passwords do not match\n")
        try:
            body = UserCreate(username=args.username, display_name=args.display_name, password=password)
            asyncio.run(bootstrap_admin(body))
        except (ValueError, SQLAlchemyError):
            parser.exit(1, "Bootstrap refused. Check input, existing admin, migrations and configuration.\n")
        print("Administrator created. No password was printed or saved outside the password hash.")
    else:
        try:
            asyncio.run(purge_expired_sessions())
        except (ValueError, SQLAlchemyError):
            parser.exit(1, "Cleanup failed. Check database configuration and migrations.\n")
        print("Expired sessions, refresh digests and login counters purged.")


if __name__ == "__main__":
    main()
